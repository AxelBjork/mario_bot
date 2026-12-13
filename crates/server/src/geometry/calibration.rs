use kart_core::{square, Camera, Pixel, Tag};
use nalgebra::{DMatrix, DVector};
use opencv::{
    calib3d,
    core::{self, Mat, Point2f, Point3f, Size, Vector},
    prelude::*,
};
use serde::Deserialize;
use std::collections::BTreeSet;
#[derive(Deserialize)]
pub struct Calibration {
    width: u32,
    height: u32,
    tag_size: f64,
    pitch: f64,
    views: Vec<Vec<Tag>>,
}
// Fit a homography in board pitches centred on the board. The denominator
// 1 + gx + hy measures perspective independently of crop and magnification.
// Comparing projected board corners also works when different IDs are visible.
struct BoardView {
    corners: [[f64; 2]; 4],
    tilt: [f64; 2],
}
impl BoardView {
    fn fit(xyz: &[Point3f], uv: &[Point2f]) -> Result<Self, String> {
        let mut a = DMatrix::zeros(xyz.len() * 2, 8);
        let mut b = DVector::zeros(xyz.len() * 2);
        for (i, (p, q)) in xyz.iter().zip(uv).enumerate() {
            let x = f64::from(p.x) - 1.5;
            let y = f64::from(p.y) + 1.;
            for (axis, value) in [q.x, q.y].into_iter().enumerate() {
                let row = 2 * i + axis;
                b[row] = f64::from(value);
                a[(row, 3 * axis)] = x;
                a[(row, 3 * axis + 1)] = y;
                a[(row, 3 * axis + 2)] = 1.;
                a[(row, 6)] = -b[row] * x;
                a[(row, 7)] = -b[row] * y;
            }
        }
        let m = a.svd(true, true).solve(&b, 1e-9).map_err(str::to_owned)?;
        let corners = [[-1.5, -1.], [1.5, -1.], [1.5, 1.], [-1.5, 1.]].map(|[x, y]| {
            let w = 1. + m[6] * x + m[7] * y;
            [
                (m[0] * x + m[1] * y + m[2]) / w,
                (m[3] * x + m[4] * y + m[5]) / w,
            ]
        });
        if !corners.iter().flatten().all(|v| v.is_finite()) {
            return Err("Invalid board projection".into());
        }
        Ok(Self {
            corners,
            tilt: [m[6], m[7]],
        })
    }

    fn same_frame(&self, other: &Self) -> bool {
        self.corners
            .iter()
            .zip(other.corners)
            .all(|(a, b)| (a[0] - b[0]).hypot(a[1] - b[1]) < 3.)
    }
}

pub fn calibrate(c: Calibration) -> Result<Camera, String> {
    if !(1..=8192).contains(&c.width)
        || !(1..=8192).contains(&c.height)
        || !c.tag_size.is_finite()
        || c.tag_size <= 0.
        || !c.pitch.is_finite()
        || c.pitch <= c.tag_size
        || (c.tag_size / c.pitch) as f32 <= f32::EPSILON
        || !(8..=100).contains(&c.views.len())
    {
        return Err("Use 8–100 views, valid image dimensions and the measured calibration board size and pitch".into());
    }
    // Fit intrinsics in pitch units. Only the ratio matters for a planar
    // board and normalized values avoid overflowing OpenCV's float inputs.
    let corners = square(c.tag_size / c.pitch);
    let mut object = Vector::<Mat>::new();
    let mut image = Vector::<Mat>::new();
    let mut views = Vec::<BoardView>::new();
    for view in c.views {
        let mut ids = BTreeSet::new();
        let mut xyz = Vector::<Point3f>::new();
        let mut uv = Vector::<Point2f>::new();
        for tag in view.into_iter().filter(|t| t.id < 12) {
            if !ids.insert(tag.id)
                || tag.corners.iter().any(|&Pixel([u, v])| {
                    !(0.0..f64::from(c.width)).contains(&u)
                        || !(0.0..f64::from(c.height)).contains(&v)
                })
            {
                return Err("Use distinct board IDs and corners inside the image".into());
            }
            for (p, q) in corners.into_iter().zip(tag.corners) {
                xyz.push(Point3f::new(
                    (p[0] + f64::from(tag.id % 4)) as f32,
                    (p[1] - f64::from(tag.id / 4)) as f32,
                    0.,
                ));
                uv.push(Point2f::new(q[0] as f32, q[1] as f32));
            }
        }
        if xyz.len() >= 16 {
            let board = BoardView::fit(xyz.as_slice(), uv.as_slice())?;
            if views.iter().any(|v| v.same_frame(&board)) {
                continue;
            }
            views.push(board);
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
    // Translations of a fronto-parallel board alone cannot establish focal length.
    if !views.iter().any(|a| {
        views
            .iter()
            .any(|b| (a.tilt[0] - b.tilt[0]).hypot(a.tilt[1] - b.tilt[1]) >= 0.01)
    }) {
        return Err("Vary the board tilt between calibration views".into());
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
    if !rms.is_finite() || rms > 2. {
        return Err(format!(
            "Calibration error is {rms:.2} pixels. Capture sharper views over the full frame."
        ));
    }
    let values = matrix.data_typed::<f64>().map_err(cv_error)?;
    let d = dist.data_typed::<f64>().map_err(cv_error)?;
    let values = values
        .first_chunk::<9>()
        .ok_or("Missing intrinsic matrix")?;
    let distortion = *d
        .first_chunk::<5>()
        .ok_or("Missing distortion coefficients")?;
    let camera = Camera {
        width: c.width,
        height: c.height,
        fx: values[0],
        fy: values[4],
        cx: values[2],
        cy: values[5],
        distortion,
    };
    if !camera.valid() {
        return Err("Calibration produced invalid intrinsics".into());
    }
    Ok(camera)
}
fn cv_error(error: opencv::Error) -> String {
    error.to_string()
}
