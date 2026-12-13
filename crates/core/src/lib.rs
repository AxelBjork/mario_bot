//! Geometry is in metres and radians. The kart frame is centred on the rear axle,
//! with x forwards, y left and z up. Image coordinates are unmirrored source pixels.
pub mod buwizz;
pub mod control;
mod planner;
mod track;
pub use track::{closed_segments, TrackSegment};
pub mod vision;
use nalgebra::{Isometry3, Translation3, UnitQuaternion, Vector3};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

/// Planar coordinates in metres.
pub type WorldPoint = [f64; 2];

/// Unmirrored image coordinates. Keep the C++ double[2] layout and JSON arrays.
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize)]
#[repr(transparent)]
#[serde(transparent)]
pub struct Pixel(pub [f64; 2]);
impl std::ops::Deref for Pixel {
    type Target = [f64; 2];
    fn deref(&self) -> &Self::Target {
        &self.0
    }
}

pub type Point = [f64; 3];
#[derive(Clone, Copy, Default, Debug, PartialEq, Serialize, Deserialize)]
pub struct Pose {
    pub x: f64,
    pub y: f64,
    pub yaw: f64,
}
impl Pose {
    pub fn iso(self) -> Isometry3<f64> {
        Isometry3::from_parts(
            Translation3::new(self.x, self.y, 0.),
            UnitQuaternion::from_axis_angle(&Vector3::z_axis(), self.yaw),
        )
    }
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Camera {
    pub width: u32,
    pub height: u32,
    pub fx: f64,
    pub fy: f64,
    pub cx: f64,
    pub cy: f64,
    pub distortion: [f64; 5],
}
impl Camera {
    pub fn valid(&self) -> bool {
        self.width > 0
            && self.height > 0
            && self.fx > 0.
            && self.fy > 0.
            && self.params().iter().all(|x| x.is_finite())
    }
    pub fn params(&self) -> [f64; 9] {
        let [k1, k2, p1, p2, k3] = self.distortion;
        [self.fx, self.fy, self.cx, self.cy, k1, k2, p1, p2, k3]
    }
    pub fn project(&self, p: Point) -> Option<Pixel> {
        if p[2] <= 1e-6 {
            return None;
        }
        let x = p[0] / p[2];
        let y = p[1] / p[2];
        let r2 = x * x + y * y;
        let [k1, k2, p1, p2, k3] = self.distortion;
        let scale = 1. + r2 * (k1 + r2 * (k2 + r2 * k3));
        Some(Pixel([
            self.fx * (x * scale + 2. * p1 * x * y + p2 * (r2 + 2. * x * x)) + self.cx,
            self.fy * (y * scale + p1 * (r2 + 2. * y * y) + 2. * p2 * x * y) + self.cy,
        ]))
    }
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Tag {
    pub id: u16,
    pub corners: [Pixel; 4],
}
pub fn square(size: f64) -> [Point; 4] {
    let h = size / 2.;
    [[-h, h, 0.], [h, h, 0.], [h, -h, 0.], [-h, -h, 0.]]
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Scan {
    pub camera: Camera,
    pub tag_size: f64,
    pub views: Vec<Vec<Tag>>,
}
#[derive(Clone, Debug, Serialize, Deserialize, Default)]
pub struct FloorMap {
    pub tag_size: f64,
    pub tags: BTreeMap<u16, Pose>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Rig {
    /// Survey corners in decoded clockwise order, in the rear-axle frame.
    pub markers: BTreeMap<u16, [Point; 4]>,
    #[serde(flatten)]
    pub drive: DriveModel,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct DriveModel {
    pub wheelbase: f64,
    pub kart_width: f64,
    pub speed: f64,
    #[serde(default = "DriveModel::default_corner_accel_mps2")]
    pub corner_accel_mps2: f64,
    pub max_steer: f64,
    pub lookahead: f64,
}
impl DriveModel {
    pub(crate) const fn default_corner_accel_mps2() -> f64 {
        0.22
    }

    pub fn valid(&self) -> bool {
        [
            self.wheelbase,
            self.kart_width,
            self.speed,
            self.corner_accel_mps2,
            self.lookahead,
            self.max_steer,
        ]
        .into_iter()
        .all(|x| x.is_finite() && x > 0.)
            && self.max_steer < 1.5
    }
}
impl Rig {
    pub fn valid(&self) -> bool {
        self.drive.valid()
            && !self.markers.is_empty()
            && self
                .markers
                .values()
                .flatten()
                .flatten()
                .all(|x| x.is_finite())
    }
}

#[derive(Clone, Copy)]
pub struct Track<'a> {
    pub path: &'a [WorldPoint],
    pub lane_width: f64,
    pub drive: &'a DriveModel,
}

impl Track<'_> {
    /// Validate the closed path and return its length in metres.
    pub fn perimeter(&self) -> Result<f64, &'static str> {
        if !(3..=4096).contains(&self.path.len())
            || self.path.iter().flatten().any(|x| !x.is_finite())
            || !self.lane_width.is_finite()
            || self.lane_width <= self.drive.kart_width
        {
            return Err("A closed path needs 3–4096 finite points and a lane wider than the kart");
        }
        let mut perimeter = 0.;
        for (a, b) in self.path.iter().zip(self.path.iter().cycle().skip(1)) {
            let length = (a[0] - b[0]).hypot(a[1] - b[1]);
            if !length.is_finite() || length < 0.001 {
                return Err("Each path segment must be finite and at least 1 mm long");
            }
            perimeter += length;
        }
        if !perimeter.is_finite() {
            return Err("Path perimeter is too large");
        }
        Ok(perimeter)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Course {
    pub camera: Camera,
    pub floor: FloorMap,
    pub rig: Rig,
    pub path: Vec<WorldPoint>,
    pub lane_width: f64,
}
impl Course {
    pub fn track(&self) -> Track<'_> {
        Track {
            path: &self.path,
            lane_width: self.lane_width,
            drive: &self.rig.drive,
        }
    }

    pub fn validate(&self) -> Result<(), &'static str> {
        if !self.camera.valid() || !self.rig.valid() {
            return Err("Invalid camera or kart calibration");
        }
        if self.floor.tags.is_empty()
            || !self.floor.tag_size.is_finite()
            || self.floor.tag_size <= 0.
            || self
                .floor
                .tags
                .keys()
                .any(|id| self.rig.markers.contains_key(id))
        {
            return Err("Use distinct floor and kart tag IDs");
        }
        self.track().perimeter().map(|_| ())
    }
}
