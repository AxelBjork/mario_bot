use kart_core::{
    vision::{self, Extrinsic},
    *,
};
use levenberg_marquardt::{LeastSquaresProblem, LevenbergMarquardt};
use nalgebra::{storage::Owned, DMatrix, DVector, Dyn, Isometry3, U1};
use opencv::{
    calib3d,
    core::{self, Mat, Point2f, Point3f, Size, Vector},
    prelude::*,
};
use serde::Deserialize;
use std::collections::{BTreeMap, BTreeSet};

extern "C" {
    fn fit_pose(
        camera: *const f64,
        objects: *const f64,
        pixels: *const f64,
        count: i32,
        output: *mut f64,
    ) -> i32;
    fn marker_image(id: i32, output: *mut u8) -> i32;
}
pub fn fit(camera: &Camera, points: &[Point], pixels: &[Pixel]) -> Option<Extrinsic> {
    let mut out = [0.; 6];
    if points.len() != pixels.len() || points.len() < 4 {
        return None;
    }
    let ok = unsafe {
        fit_pose(
            camera.params().as_ptr(),
            points.as_ptr().cast(),
            pixels.as_ptr().cast(),
            points.len() as i32,
            out.as_mut_ptr(),
        )
    };
    (ok == 1).then_some(out)
}
pub fn marker(id: u16) -> Option<Vec<u8>> {
    if id >= 587 {
        return None;
    }
    let mut pixels = vec![255; 96 * 96];
    if unsafe { marker_image(id.into(), pixels.as_mut_ptr()) } != 1 {
        return None;
    }
    // Portable, uncompressed 24-bit BMP in bottom-up row order.
    let mut out = vec![0; 54];
    out[0..2].copy_from_slice(b"BM");
    out[2..6].copy_from_slice(&(54u32 + 96 * 96 * 3).to_le_bytes());
    out[10] = 54;
    out[14] = 40;
    out[18] = 96;
    out[22] = 96;
    out[26] = 1;
    out[28] = 24;
    for row in pixels.chunks_exact(96).rev() {
        for &pixel in row {
            out.extend([pixel; 3]);
        }
    }
    Some(out)
}

#[derive(Deserialize)]
pub struct Calibration {
    width: u32,
    height: u32,
    tag_size: f64,
    pitch: f64,
    views: Vec<Vec<Tag>>,
}
pub fn calibrate(c: Calibration) -> Result<Camera, String> {
    if !(1..=8192).contains(&c.width)
        || !(1..=8192).contains(&c.height)
        || !c.tag_size.is_finite()
        || c.tag_size <= 0.
        || !c.pitch.is_finite()
        || c.pitch <= c.tag_size
        || !(8..=100).contains(&c.views.len())
    {
        return Err("Use 8–100 views, valid image dimensions and the measured calibration board size and pitch".into());
    }
    let mut object = Vector::<Mat>::new();
    let mut image = Vector::<Mat>::new();
    for view in c.views {
        let mut xyz = Vector::<Point3f>::new();
        let mut uv = Vector::<Point2f>::new();
        for tag in view.into_iter().filter(|t| t.id < 12) {
            for (p, q) in square(c.tag_size).into_iter().zip(tag.corners) {
                xyz.push(Point3f::new(
                    (p[0] + f64::from(tag.id % 4) * c.pitch) as f32,
                    (p[1] - f64::from(tag.id / 4) * c.pitch) as f32,
                    0.,
                ));
                uv.push(Point2f::new(q[0] as f32, q[1] as f32));
            }
        }
        if xyz.len() >= 16 {
            object.push(
                Mat::from_slice(xyz.as_slice())
                    .map_err(cv_error)?
                    .clone_pointee(),
            );
            image.push(
                Mat::from_slice(uv.as_slice())
                    .map_err(cv_error)?
                    .clone_pointee(),
            );
        }
    }
    if object.len() < 8 {
        return Err("Capture eight distinct views with at least four board tags each".into());
    }
    let mut matrix = Mat::default();
    let mut dist = Mat::default();
    let mut rvecs = Vector::<Mat>::new();
    let mut tvecs = Vector::<Mat>::new();
    let rms = calib3d::calibrate_camera(
        &object,
        &image,
        Size::new(c.width as i32, c.height as i32),
        &mut matrix,
        &mut dist,
        &mut rvecs,
        &mut tvecs,
        0,
        core::TermCriteria::default().map_err(cv_error)?,
    )
    .map_err(cv_error)?;
    if !(rms <= 2.) {
        return Err(format!(
            "Calibration error is {rms:.2} pixels. Capture sharper views over the full frame."
        ));
    }
    let values = matrix.data_typed::<f64>().map_err(cv_error)?;
    let d = dist.data_typed::<f64>().map_err(cv_error)?;
    let camera = Camera {
        width: c.width,
        height: c.height,
        fx: values[0],
        fy: values[4],
        cx: values[2],
        cy: values[5],
        distortion: d[..5].try_into().unwrap(),
    };
    if !camera.valid() {
        return Err("Calibration produced invalid intrinsics".into());
    }
    Ok(camera)
}
fn cv_error(error: opencv::Error) -> String {
    error.to_string()
}

struct Bundle<'a> {
    camera: &'a Camera,
    size: f64,
    origin: u16,
    offsets: BTreeMap<u16, usize>,
    views: &'a [Vec<Tag>],
    camera_offset: usize,
    params: DVector<f64>,
}
impl Bundle<'_> {
    fn tag_pose(&self, id: u16, p: &DVector<f64>) -> Pose {
        if id == self.origin {
            return Pose::default();
        }
        let i = self.offsets[&id];
        Pose {
            x: p[i],
            y: p[i + 1],
            yaw: p[i + 2],
        }
    }
    fn errors(&self, p: &DVector<f64>, robust: bool) -> Option<DVector<f64>> {
        let mut errors = Vec::new();
        for (i, view) in self.views.iter().enumerate() {
            let at = self.camera_offset + i * 6;
            let camera = vision::iso(p.as_slice()[at..at + 6].try_into().unwrap());
            for tag in view {
                let t = camera * self.tag_pose(tag.id, p).iso();
                for (corner, pixel) in square(self.size).into_iter().zip(tag.corners) {
                    let projected = self.camera.project(vision::transform(&t, corner))?;
                    let delta = [projected[0] - pixel[0], projected[1] - pixel[1]];
                    let norm = delta[0].hypot(delta[1]);
                    // Huber penalty on each two-component reprojection residual.
                    let weight = if robust && norm > 3. {
                        (6. * norm - 9.).sqrt() / norm
                    } else {
                        1.
                    };
                    errors.extend(delta.map(|v| v * weight));
                }
            }
        }
        Some(DVector::from_vec(errors))
    }
}
impl LeastSquaresProblem<f64, Dyn, Dyn> for Bundle<'_> {
    type ParameterStorage = Owned<f64, Dyn, U1>;
    type ResidualStorage = Owned<f64, Dyn, U1>;
    type JacobianStorage = Owned<f64, Dyn, Dyn>;
    fn params(&self) -> DVector<f64> {
        self.params.clone()
    }
    fn set_params(&mut self, p: &DVector<f64>) {
        self.params.copy_from(p)
    }
    fn residuals(&self) -> Option<DVector<f64>> {
        self.errors(&self.params, true)
    }
    fn jacobian(&self) -> Option<DMatrix<f64>> {
        let base = self.residuals()?;
        let mut matrix = DMatrix::zeros(base.len(), self.params.len());
        let mut p = self.params.clone();
        for i in 0..p.len() {
            let step = 1e-6 * (1. + p[i].abs());
            p[i] += step;
            matrix.set_column(i, &((self.errors(&p, true)? - &base) / step));
            p[i] = self.params[i];
        }
        Some(matrix)
    }
}

pub fn map(scan: Scan) -> Result<FloorMap, String> {
    if !scan.camera.valid()
        || !scan.tag_size.is_finite()
        || scan.tag_size <= 0.
        || !(2..=48).contains(&scan.views.len())
    {
        return Err(
            "Provide a calibrated camera, measured floor-tag size and 2–48 scan views".into(),
        );
    }
    let mut ids = BTreeSet::new();
    for view in &scan.views {
        let mut frame = BTreeSet::new();
        if view.len() < 2
            || view.iter().any(|tag| {
                tag.id >= 587
                    || !frame.insert(tag.id)
                    || tag.corners.iter().flatten().any(|x| !x.is_finite())
            })
        {
            return Err(
                "Each scan view needs at least two distinct floor tags with finite corners".into(),
            );
        }
        ids.extend(frame);
    }
    if ids.len() > 64 {
        return Err("Use at most 64 floor tags per scan".into());
    }
    let origin = scan.views[0][0].id;
    let size = scan.tag_size;
    let mut poses = BTreeMap::from([(origin, Pose::default())]);
    let mut cameras = vec![None; scan.views.len()];
    while cameras.iter().any(Option::is_none) {
        let mut candidates = (0..scan.views.len())
            .filter(|&i| cameras[i].is_none())
            .map(|i| {
                (
                    scan.views[i]
                        .iter()
                        .filter(|t| poses.contains_key(&t.id))
                        .count(),
                    i,
                )
            })
            .filter(|(overlap, _)| *overlap > 0)
            .collect::<Vec<_>>();
        candidates.sort_unstable_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
        let mut progress = false;
        for (_, i) in candidates {
            let mut xyz = Vec::new();
            let mut uv = Vec::new();
            for tag in &scan.views[i] {
                if let Some(p) = poses.get(&tag.id) {
                    xyz.extend(square(size).map(|q| vision::transform(&p.iso(), q)));
                    uv.extend(tag.corners)
                }
            }
            let Some(camera) = fit(&scan.camera, &xyz, &uv).map(vision::iso) else {
                continue;
            };
            if camera.inverse().translation.vector.z <= 0. {
                continue;
            }
            let before = poses.len();
            for tag in &scan.views[i] {
                if poses.contains_key(&tag.id) {
                    continue;
                }
                let Some(relative) =
                    fit(&scan.camera, &square(size), &tag.corners).map(vision::iso)
                else {
                    continue;
                };
                let world = camera.inverse() * relative;
                let xyz = world.translation.vector;
                let (roll, pitch, yaw) = world.rotation.euler_angles();
                if roll.abs() < 0.5 && pitch.abs() < 0.5 && xyz.z.abs() < size {
                    poses.insert(
                        tag.id,
                        Pose {
                            x: xyz.x,
                            y: xyz.y,
                            yaw,
                        },
                    );
                }
            }
            if scan.views[i].iter().all(|tag| poses.contains_key(&tag.id)) {
                cameras[i] = Some(camera);
                progress = true;
            }
            progress |= poses.len() > before;
        }
        if !progress {
            return Err("Some views lack usable overlap. Rescan the gap with sharper, nearer views and several shared tags.".into());
        }
    }
    let mut offsets = BTreeMap::new();
    let mut initial = Vec::new();
    for (&id, p) in &poses {
        if id != origin {
            offsets.insert(id, initial.len());
            initial.extend([p.x, p.y, p.yaw]);
        }
    }
    let camera_offset = initial.len();
    for camera in cameras {
        initial.extend(vision::extrinsic(
            camera.unwrap_or_else(Isometry3::identity),
        ));
    }
    let problem = Bundle {
        camera: &scan.camera,
        size,
        origin,
        offsets,
        views: &scan.views,
        camera_offset,
        params: DVector::from_vec(initial),
    };
    let (result, _) = LevenbergMarquardt::new()
        .with_patience(30)
        .minimize(problem);
    let errors = result
        .errors(&result.params, false)
        .ok_or("Map solve lost camera geometry")?;
    let rms = (2. * errors.norm_squared() / errors.len() as f64).sqrt();
    if !(rms <= 3.) {
        return Err(format!(
            "Map error is {rms:.2} pixels. Check tag size, calibration and scan overlap."
        ));
    }
    Ok(FloorMap {
        tag_size: size,
        tags: ids
            .into_iter()
            .map(|id| (id, result.tag_pose(id, &result.params)))
            .collect(),
    })
}
