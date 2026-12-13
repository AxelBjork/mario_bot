use super::fit;
use kart_core::{square, vision, Camera, FloorMap, Pose, Scan, Tag};
use levenberg_marquardt::{LeastSquaresProblem, LevenbergMarquardt};
use nalgebra::{storage::Owned, DMatrix, DVector, Dyn, Isometry3, U1};
use std::collections::{BTreeMap, BTreeSet};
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
                    || tag
                        .corners
                        .iter()
                        .flat_map(|p| &p.0)
                        .any(|x| !x.is_finite())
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
    let (poses, cameras) = initialize(&scan, origin)?;
    solve(&scan, origin, poses, cameras)
}

type InitialGeometry = (BTreeMap<u16, Pose>, Vec<Isometry3<f64>>);

/// Grow the connected component of the origin from overlapping camera views.
fn initialize(scan: &Scan, origin: u16) -> Result<InitialGeometry, String> {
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
    let cameras = cameras
        .into_iter()
        .collect::<Option<Vec<_>>>()
        .ok_or("Missing camera estimate")?;
    Ok((poses, cameras))
}

fn solve(
    scan: &Scan,
    origin: u16,
    poses: BTreeMap<u16, Pose>,
    cameras: Vec<Isometry3<f64>>,
) -> Result<FloorMap, String> {
    let size = scan.tag_size;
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
        initial.extend(vision::extrinsic(camera));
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
    let (result, report) = LevenbergMarquardt::new()
        .with_patience(30)
        .minimize(problem);
    if !report.termination.was_successful() {
        return Err(format!(
            "Map solve did not converge ({:?}). Check scan overlap and calibration.",
            report.termination
        ));
    }
    let errors = result
        .errors(&result.params, false)
        .ok_or("Map solve lost camera geometry")?;
    let rms = (2. * errors.norm_squared() / errors.len() as f64).sqrt();
    if !rms.is_finite() || rms > 3. {
        return Err(format!(
            "Map error is {rms:.2} pixels. Check tag size, calibration and scan overlap."
        ));
    }
    Ok(FloorMap {
        tag_size: size,
        tags: poses
            .into_keys()
            .map(|id| (id, result.tag_pose(id, &result.params)))
            .collect(),
    })
}
