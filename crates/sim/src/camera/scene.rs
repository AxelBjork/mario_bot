//! Pinhole camera fixture, layout and projection.
use crate::{SimulationCourse, MAX_MAP_COORDINATE_M};
use kart_core::{
    square, vision, Camera, Course, DriveModel, FloorMap, Pixel, Point, Pose, Rig, Tag, WorldPoint,
};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

const WIDTH: u32 = 960;
const HEIGHT: u32 = 720;
const FLOOR_TAG_SIZE: f64 = 0.16;
/// Heading rotates counterclockwise from map +x. Tilt is measured down from
/// horizontal. Positive roll rotates the right axis toward image down.
#[derive(Clone, Copy, Deserialize, Serialize)]
pub struct View {
    pub x: f64,
    pub y: f64,
    pub height: f64,
    pub heading_deg: f64,
    pub tilt_deg: f64,
    #[serde(default)]
    pub roll_deg: f64,
}

#[derive(Clone, Copy, Default, Deserialize, Serialize)]
pub struct Faults {
    pub delay_ms: u32,
    pub hide: Option<TagGroup>,
    pub from_ms: u32,
    pub duration_ms: u32,
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum TagGroup {
    Floor,
    Kart,
}

impl Faults {
    fn hidden_at(self, at_ms: f64) -> Option<TagGroup> {
        let start = f64::from(self.from_ms);
        (start <= at_ms && at_ms < start + f64::from(self.duration_ms))
            .then_some(self.hide)
            .flatten()
    }
}

pub struct Scene {
    pub view: View,
    pub course: Course,
}

fn bounds(path: &[WorldPoint]) -> Result<(WorldPoint, WorldPoint), String> {
    if path.len() < 3 || path.iter().flatten().any(|value| !value.is_finite()) {
        return Err("The floor fixture needs a finite closed reference path".into());
    }
    let mut min = path[0];
    let mut max = path[0];
    for &[x, y] in path {
        min = [min[0].min(x), min[1].min(y)];
        max = [max[0].max(x), max[1].max(y)];
    }
    Ok((min, max))
}

fn tag_corners(center: Point, size: f64, right: Point, up: Point) -> [Point; 4] {
    square(size).map(|[x, y, _]| std::array::from_fn(|i| center[i] + x * right[i] + y * up[i]))
}

pub fn floor_layout(path: &[WorldPoint], lane_width: f64) -> Result<FloorMap, String> {
    let (min, max) = bounds(path)?;
    // Include the one-cell white border, its rotation, and a visible gap.
    let paper_radius = FLOOR_TAG_SIZE * 0.625 * std::f64::consts::SQRT_2;
    let outside = lane_width / 2.0 + paper_radius + 0.08;
    let mut tags = BTreeMap::new();
    for (row, y) in [min[1] - outside, max[1] + outside].into_iter().enumerate() {
        for (col, x) in [min[0] - outside, (min[0] + max[0]) / 2.0, max[0] + outside]
            .into_iter()
            .enumerate()
        {
            let id = (20 + row * 3 + col) as u16;
            let yaw = (row as f64 + col as f64 * 0.5) * 0.7;
            tags.insert(id, Pose { x, y, yaw });
        }
    }
    Ok(FloorMap {
        tag_size: FLOOR_TAG_SIZE,
        tags,
    })
}

impl Scene {
    /// The intersection of the four image edge rays with the flat course.
    pub fn ground_footprint(&self) -> Option<[WorldPoint; 4]> {
        let lens = &self.course.camera;
        let width = f64::from(lens.width);
        let height = f64::from(lens.height);
        let [right, down, forward] = self.view.axes();
        let mut footprint = [[0.0; 2]; 4];
        for (i, [u, v]) in [[0.0, 0.0], [width, 0.0], [width, height], [0.0, height]]
            .into_iter()
            .enumerate()
        {
            let x = (u - lens.cx) / lens.fx;
            let y = (v - lens.cy) / lens.fy;
            let ray: Point = std::array::from_fn(|i| right[i] * x + down[i] * y + forward[i]);
            if ray[2] >= 0.0 {
                return None;
            }
            let scale = -self.view.height / ray[2];
            footprint[i] = [self.view.x + scale * ray[0], self.view.y + scale * ray[1]];
        }
        Some(footprint)
    }

    pub fn new(
        course: &SimulationCourse,
        anchor_path: &[WorldPoint],
        view: Option<View>,
    ) -> Result<Self, String> {
        let (min, max) = bounds(anchor_path)?;
        let center = [(min[0] + max[0]) / 2.0, (min[1] + max[1]) / 2.0];
        let frame_padding = course.lane_width + 0.51;
        let height = ((max[0] - min[0] + frame_padding) * 0.94)
            .max((max[1] - min[1] + frame_padding) * 1.20)
            .max(2.4);
        let tilt_deg: f64 = 67.0;
        let view = view.unwrap_or(View {
            x: center[0],
            y: center[1] - height / tilt_deg.to_radians().tan(),
            height,
            heading_deg: 90.0,
            tilt_deg,
            roll_deg: 0.,
        });
        if ![
            view.x,
            view.y,
            view.height,
            view.heading_deg,
            view.tilt_deg,
            view.roll_deg,
        ]
        .into_iter()
        .all(f64::is_finite)
            || [view.x, view.y]
                .iter()
                .any(|value| value.abs() > MAX_MAP_COORDINATE_M)
            || !(0.20..=100.0).contains(&view.height)
            || !(5.0..=90.0).contains(&view.tilt_deg)
        {
            return Err("Use a camera height of 0.20–100 m and a downward tilt of 5–90°".into());
        }

        let DriveModel {
            wheelbase,
            kart_width,
            ..
        } = course.rig;
        let markers = BTreeMap::from([
            (
                30,
                tag_corners([-0.015, 0.0, 0.14], 0.145, [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
            ),
            (
                31,
                tag_corners(
                    [wheelbase * 0.80, 0.0, 0.205],
                    0.15,
                    [1.0, 0.0, 0.0],
                    [0.0, 1.0, 0.0],
                ),
            ),
            (
                32,
                tag_corners(
                    [wheelbase / 2.0, kart_width / 2.0, 0.10],
                    0.10,
                    [-1.0, 0.0, 0.0],
                    [0.0, 0.0, 1.0],
                ),
            ),
            (
                33,
                tag_corners(
                    [wheelbase / 2.0, -kart_width / 2.0, 0.10],
                    0.10,
                    [1.0, 0.0, 0.0],
                    [0.0, 0.0, 1.0],
                ),
            ),
        ]);
        let course = Course {
            camera: Camera {
                width: WIDTH,
                height: HEIGHT,
                fx: 780.0,
                fy: 780.0,
                cx: f64::from(WIDTH) / 2.0,
                cy: f64::from(HEIGHT) / 2.0,
                distortion: [0.0; 5],
            },
            floor: floor_layout(anchor_path, course.lane_width)?,
            rig: Rig {
                markers,
                drive: course.rig,
            },
            path: course.path.clone(),
            lane_width: course.lane_width,
        };
        course.validate()?;
        Ok(Self { view, course })
    }

    /// Virtual roof rack clears the driver's helmet on the V5 visual model.
    pub fn mount_roof_tags(&mut self) {
        for id in [30, 31] {
            if let Some(corners) = self.course.rig.markers.get_mut(&id) {
                for point in corners {
                    point[2] = 0.32;
                }
            }
        }
    }

    pub fn frame(&self, pose: Pose, at_ms: f64, faults: Faults) -> CameraFrame {
        let lens = &self.course.camera;
        let pose_transform = pose.iso();
        let mut projected = Vec::new();
        let hidden = faults.hidden_at(at_ms);
        if !matches!(hidden, Some(TagGroup::Floor)) {
            for (&id, tag_pose) in &self.course.floor.tags {
                let transform = tag_pose.iso();
                let corners =
                    square(FLOOR_TAG_SIZE).map(|point| vision::transform(&transform, point));
                if let Some(tag) = self.view.project(lens, id, corners) {
                    projected.push(tag);
                }
            }
        }
        if !matches!(hidden, Some(TagGroup::Kart)) {
            for (&id, corners) in &self.course.rig.markers {
                let corners = corners.map(|point| vision::transform(&pose_transform, point));
                if let Some(tag) = self.view.project(lens, id, corners) {
                    projected.push(tag);
                }
            }
        }
        projected.sort_by(|(depth_a, _), (depth_b, _)| depth_b.total_cmp(depth_a));
        CameraFrame {
            at_ms,
            width: lens.width,
            height: lens.height,
            tags: projected.into_iter().map(|(_, tag)| tag).collect(),
        }
    }
}

#[derive(Serialize)]
pub struct CameraFrame {
    pub at_ms: f64,
    pub width: u32,
    pub height: u32,
    /// Projected black marker boundaries before visibility filtering or rasterization.
    pub tags: Vec<Tag>,
}

fn dot(a: Point, b: Point) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}

fn difference(a: Point, b: Point) -> Point {
    std::array::from_fn(|i| a[i] - b[i])
}

impl View {
    pub fn axes(self) -> [Point; 3] {
        let (sin, cos) = self.heading_deg.to_radians().sin_cos();
        let (down, forward) = self.tilt_deg.to_radians().sin_cos();
        let right = [sin, -cos, 0.0];
        let vertical = [-down * cos, -down * sin, -forward];
        let (s, c) = self.roll_deg.to_radians().sin_cos();
        [
            std::array::from_fn(|i| c * right[i] + s * vertical[i]),
            std::array::from_fn(|i| c * vertical[i] - s * right[i]),
            [forward * cos, forward * sin, -down],
        ]
    }

    fn project(self, lens: &Camera, id: u16, corners: [Point; 4]) -> Option<(f64, Tag)> {
        let origin = [self.x, self.y, self.height];
        let right = difference(corners[1], corners[0]);
        let up = difference(corners[0], corners[3]);
        let normal = [
            right[1] * up[2] - right[2] * up[1],
            right[2] * up[0] - right[0] * up[2],
            right[0] * up[1] - right[1] * up[0],
        ];
        if dot(normal, difference(origin, corners[0])) <= 0.0 {
            return None;
        }
        let axes = self.axes();
        let mut pixels = [Pixel::default(); 4];
        let mut depth = 0.0;
        for (i, point) in corners.into_iter().enumerate() {
            let relative = difference(point, origin);
            let camera = axes.map(|axis| dot(relative, axis));
            if camera[2] < 0.03 {
                return None;
            }
            depth += camera[2] / 4.0;
            pixels[i] = lens.project(camera)?;
        }
        for (axis, limit) in [f64::from(lens.width), f64::from(lens.height)]
            .into_iter()
            .enumerate()
        {
            if pixels.iter().all(|p| p[axis] < 0.0) || pixels.iter().all(|p| p[axis] >= limit) {
                return None;
            }
        }
        if pixels
            .iter()
            .flat_map(|p| &p.0)
            .any(|coordinate| coordinate.abs() >= 1e6)
        {
            return None;
        }
        Some((
            depth,
            Tag {
                id,
                corners: pixels,
            },
        ))
    }
}
