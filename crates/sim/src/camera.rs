//! A pinhole camera fixture and a vision-only driver for the simulator plant.
use super::{
    actuation_for_motion, run_limits, CommandFrame, CourseProgress, Plant, PoseSeed, RunLimits,
    RunStatus, SimulationCourse, SimulationMetrics, SimulationResult, Target, DETECTION_PERIOD_MS,
    SIMULATED_RECOVERY_ENVELOPE_M,
};
use kart_core::{
    control::{PoseTracker, TrajectoryPlanner, POSE_DEADLINE_MS},
    square, vision, Camera, Course, DriveModel, FloorMap, Pixel, Point, Pose, Rig, Tag,
};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, VecDeque};

const WIDTH: u32 = 960;
const HEIGHT: u32 = 720;
const FLOOR_TAG_SIZE: f64 = 0.16;
const STOP: Target = Target {
    speed: 0.0,
    steering: 0.0,
};

/// Heading rotates counterclockwise from map +x. Tilt is measured down from
/// horizontal. The camera has no roll and uses a fixed synthetic lens.
#[derive(Clone, Copy, Deserialize, Serialize)]
pub struct View {
    pub x: f64,
    pub y: f64,
    pub height: f64,
    pub heading_deg: f64,
    pub tilt_deg: f64,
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

fn bounds(path: &[Pixel]) -> Result<(Pixel, Pixel), String> {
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

pub fn floor_layout(path: &[Pixel], lane_width: f64) -> Result<FloorMap, String> {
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
    pub fn ground_footprint(&self) -> Option<[Pixel; 4]> {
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
        anchor_path: &[Pixel],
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
        });
        if ![view.x, view.y, view.height, view.heading_deg, view.tilt_deg]
            .into_iter()
            .all(f64::is_finite)
            || [view.x, view.y]
                .iter()
                .any(|value| value.abs() > super::MAX_MAP_COORDINATE_M)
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
    fn axes(self) -> [Point; 3] {
        let (sin, cos) = self.heading_deg.to_radians().sin_cos();
        let (down, forward) = self.tilt_deg.to_radians().sin_cos();
        [
            [sin, -cos, 0.0],
            [-down * cos, -down * sin, -forward],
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
        let mut pixels = [[0.0; 2]; 4];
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
            .flatten()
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

#[derive(Serialize)]
pub struct TrackingStop {
    pub requested_at_ms: f64,
    pub distance_m: f64,
    pub settled: bool,
}

pub struct Trial {
    pub scene: Scene,
    pub faults: Faults,
    course: SimulationCourse,
    initial: PoseSeed,
    limits: RunLimits,
    plant: Plant,
    planner: TrajectoryPlanner,
    progress: CourseProgress,
    visual: PoseTracker,
    pending: VecDeque<(f64, PoseSeed)>,
    commands: Vec<CommandFrame>,
    status: Option<RunStatus>,
    cross_track: f64,
    min_clearance: Option<f64>,
    stop: Option<(f64, f64)>,
    stalled_ticks: usize,
    follow_ticks: usize,
}

impl Trial {
    pub fn new(
        course: SimulationCourse,
        start: Pose,
        scene: Scene,
        faults: Faults,
        score_clearance: bool,
    ) -> Result<Self, String> {
        if faults.delay_ms > 1_000 {
            return Err("Simulated observation delay must be at most 1000 ms".into());
        }
        let initial = PoseSeed {
            at_ms: 0.0,
            pose: start,
        };
        let limits = run_limits(&course, initial, 1)?;
        let physics = limits.physics;
        let mut trial = Self {
            plant: Plant::new(physics, start),
            planner: TrajectoryPlanner::default()
                .with_command_delay_s(physics.simulation.command_delay_s)
                .with_simulated_recovery(SIMULATED_RECOVERY_ENVELOPE_M)
                .with_recovery_distances(crate::physics::recovery_distances(physics)),
            progress: CourseProgress::new(limits.initial_station, limits.perimeter),
            commands: Vec::with_capacity(limits.expected_ticks),
            cross_track: limits.initial_error,
            min_clearance: score_clearance.then_some(f64::INFINITY),
            course,
            initial,
            limits,
            scene,
            faults,
            visual: PoseTracker::default(),
            pending: VecDeque::new(),
            status: None,
            stop: None,
            stalled_ticks: 0,
            follow_ticks: 0,
        };
        trial.score_footprint(start);
        Ok(trial)
    }

    pub fn frame(&self) -> CameraFrame {
        self.scene.frame(self.plant.pose(), self.now(), self.faults)
    }

    pub fn advance(&mut self, detection: Option<Pose>) -> Result<bool, String> {
        if self.status.is_some() {
            return Ok(true);
        }
        let at_ms = self.now();
        if let Some(pose) = detection {
            self.pending.push_back((
                at_ms + f64::from(self.faults.delay_ms),
                PoseSeed { at_ms, pose },
            ));
        }
        let steps = (DETECTION_PERIOD_MS / self.limits.step_ms).round() as usize;
        for _ in 0..steps {
            self.tick()?;
            if self.status.is_some() {
                return Ok(true);
            }
        }
        Ok(false)
    }

    fn now(&self) -> f64 {
        self.commands.len() as f64 * self.limits.step_ms
    }

    fn score_footprint(&mut self, pose: Pose) {
        let Some(min_clearance) = &mut self.min_clearance else {
            return;
        };
        let (sin, cos) = pose.yaw.sin_cos();
        let length = self.course.rig.wheelbase + 0.175;
        let width = self.course.rig.kart_width;
        // Every point in the rectangular footprint is within half a grid cell
        // of a sample. Subtract that distance for a lower bound on clearance.
        let grid = 8;
        let dx = length / f64::from(grid);
        let dy = width / f64::from(grid);
        let unsampled_m = dx.hypot(dy) / 2.0;
        for i in 0..=grid {
            for j in 0..=grid {
                let x = -0.09 + f64::from(i) * dx;
                let y = -width / 2.0 + f64::from(j) * dy;
                let error = super::project_to_path(
                    Pose {
                        x: pose.x + x * cos - y * sin,
                        y: pose.y + x * sin + y * cos,
                        yaw: pose.yaw,
                    },
                    &self.course.path,
                    None,
                )
                .1;
                *min_clearance =
                    min_clearance.min(self.course.lane_width / 2.0 - error - unsampled_m);
            }
        }
    }

    fn tick(&mut self) -> Result<(), String> {
        let now = self.now();
        let physics = self.limits.physics;
        let mut accepted = None;
        while let Some(&(available, measurement)) = self.pending.front() {
            if available > now {
                break;
            }
            self.pending.pop_front();
            if self.stop.is_none()
                && self
                    .visual
                    .observe(measurement.pose, measurement.at_ms, now, self.course.rig)
            {
                accepted = Some(measurement);
            }
        }
        let latest_at = self.visual.captured_ms().unwrap_or(0.0);
        if now - latest_at >= POSE_DEADLINE_MS && self.stop.is_none() {
            self.stop = Some((now, self.plant.distance_m));
        }
        let estimated_pose = self
            .stop
            .is_none()
            .then(|| self.visual.estimate(now))
            .flatten();
        let command = estimated_pose.map_or(STOP, |pose| {
            self.planner.command_with_observed_motion(
                self.course.track(),
                pose,
                Some(self.visual.speed_mps()),
                self.visual.observed_motion_mps(now),
                now,
            )
        });
        let recovery_active = self.planner.recovering();
        let actual_pose = self.plant.pose();
        if let Some(station_m) = self.planner.take_rejoined_station() {
            self.progress.rejoin(
                actual_pose,
                &self.course.path,
                self.course.lane_width,
                station_m,
            );
        }
        let actuation =
            actuation_for_motion(physics, command, self.visual.speed_mps(), recovery_active);
        self.commands.push(CommandFrame {
            at_ms: now,
            actual_pose,
            course_progress_m: self.progress.distance_m,
            estimated_pose,
            detection_pose: accepted.map(|measurement| measurement.pose),
            detection_captured_ms: accepted.map(|measurement| measurement.at_ms),
            command,
            requested_pwm: actuation.pwm,
            cross_track_error_m: self.cross_track,
            recovery_active,
            plant: self.plant.sample(),
        });
        let previous_distance = self.plant.distance_m;
        self.plant.advance(actuation);
        let pose = self.plant.pose();
        let next = self.plant.sample();
        if ![
            pose.x,
            pose.y,
            pose.yaw,
            next.actual_speed_mps,
            self.plant.distance_m,
        ]
        .into_iter()
        .all(f64::is_finite)
        {
            return Err("Synthetic trial physics diverged".into());
        }
        let travelled = self.plant.distance_m - previous_distance;
        self.cross_track = self.progress.advance(
            pose,
            &self.course.path,
            travelled,
            next.actual_speed_mps,
            recovery_active,
        );
        self.score_footprint(pose);

        self.follow_ticks += usize::from(!recovery_active);
        self.stalled_ticks = if travelled < 1e-8 {
            self.stalled_ticks + 1
        } else {
            0
        };
        if let Some((at_ms, _)) = self.stop {
            let applied = self.now() - at_ms
                >= physics.simulation.command_delay_s * 1000.0 + self.limits.step_ms;
            if (applied && next.actual_speed_mps.abs() <= 0.004)
                || self.commands.len() >= self.limits.tick_budget
            {
                self.status = Some(RunStatus::TrackingLost);
            }
        } else if self.progress.distance_m >= self.limits.target_distance {
            self.status = Some(RunStatus::Completed);
        } else if self.stalled_ticks >= self.limits.stall_ticks {
            self.status = Some(RunStatus::Stalled);
        } else if self.follow_ticks >= self.limits.follow_tick_budget
            || self.commands.len() >= self.limits.tick_budget
        {
            self.status = Some(RunStatus::TimeLimit);
        }
        Ok(())
    }

    pub fn finish(self) -> Result<TrialResult, String> {
        let elapsed_ms = self.now();
        let status = self
            .status
            .ok_or("Synthetic camera trial is still running")?;
        let plant = self.plant.sample();
        let (sum, max) = self
            .commands
            .iter()
            .fold((0.0_f64, 0.0_f64), |(sum, max), frame| {
                (
                    sum + frame.cross_track_error_m.powi(2),
                    max.max(frame.cross_track_error_m),
                )
            });
        let count = self.commands.len();
        let result = SimulationResult {
            status,
            initial_detection: self.initial,
            noise_seed: 0,
            elapsed_ms,
            final_pose: self.plant.pose(),
            final_state: plant,
            physics: self.limits.physics,
            step_ms: self.limits.step_ms,
            detection_period_ms: DETECTION_PERIOD_MS,
            position_noise_std_m: 0.0,
            yaw_noise_std_rad: 0.0,
            disturbances: Vec::new(),
            metrics: SimulationMetrics {
                distance_m: self.plant.distance_m,
                requested_laps: 1,
                completed_laps: self.progress.distance_m / self.limits.perimeter,
                cross_track_rmse_m: (sum / count as f64).sqrt(),
                cross_track_max_m: max,
                command_count: count,
                recoveries_completed: self.progress.recoveries_completed,
            },
            commands: self.commands,
        };
        Ok(TrialResult {
            result,
            min_clearance_m: self.min_clearance,
            tracking_stop: self.stop.map(|(requested_at_ms, distance)| TrackingStop {
                requested_at_ms,
                distance_m: self.plant.distance_m - distance,
                settled: plant.actual_speed_mps.abs() <= 0.004,
            }),
        })
    }
}

#[derive(Serialize)]
pub struct TrialResult {
    pub result: SimulationResult,
    pub min_clearance_m: Option<f64>,
    pub tracking_stop: Option<TrackingStop>,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tracking_deadline_latches_neutral_after_a_blackout() {
        let course: SimulationCourse =
            serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap();
        let start: PoseSeed =
            serde_json::from_str(include_str!("../../../examples/demo-pose.json")).unwrap();
        let scene = Scene::new(&course, &course.path, None).unwrap();
        let mut trial = Trial::new(course, start.pose, scene, Faults::default(), false).unwrap();
        while trial.status.is_none() {
            let pose = (!(2000.0..2300.0).contains(&trial.now())).then(|| trial.plant.pose());
            trial.advance(pose).unwrap();
        }
        let stopped = trial.finish().unwrap();
        let stop = stopped.tracking_stop.unwrap();
        assert!(stop.settled);
        assert_eq!(stop.requested_at_ms, 2160.0);
        assert!(stopped.result.elapsed_ms > 2300.0);
        assert!(stopped
            .result
            .commands
            .iter()
            .filter(|frame| frame.at_ms >= stop.requested_at_ms)
            .all(|frame| frame.command.speed == 0.0));
    }
}
