use kart_core::{
    control::{Target, TrajectoryPlanner},
    DriveModel, Pixel, Pose, Track,
};
use serde::{Deserialize, Serialize};
use std::f64::consts::PI;

#[cfg(not(target_arch = "wasm32"))]
mod benchmark;
#[cfg(not(target_arch = "wasm32"))]
pub use benchmark::{benchmark, TurnSuite};
pub mod camera;
mod physics;
mod report;
mod track_study;
use physics::{actuation_for_motion, Plant};
pub use physics::{
    DriveConfig, NeutralMode, PhysicsConfig, PlantSample, SteeringConfig, TimingConfig,
    VehicleConfig,
};
pub use report::render_svg;
pub use track_study::track_study;

const DETECTION_PERIOD_MS: f64 = 100.0;
const POSITION_NOISE_M: f64 = 0.005;
const YAW_NOISE_RAD: f64 = PI / 180.0;
const STALL_DURATION_S: f64 = 5.0;
const MAX_TICKS: usize = 30_000;
const MAX_TICK_SEGMENTS: usize = 2_000_000;
const MAX_PHYSICS_STEPS: usize = 600_000;
const SIMULATED_RECOVERY_ENVELOPE_M: f64 = 1.25;
// Preserve millimetre-scale geometry even near the coordinate limit.
const MAX_MAP_COORDINATE_M: f64 = 1e12;

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct SimulationCourse {
    /// Vehicle dimensions and planner settings.
    pub rig: DriveModel,
    pub path: Vec<Pixel>,
    /// Optional control points for the browser's smooth track editor.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub anchors: Option<Vec<Pixel>>,
    pub lane_width: f64,
    /// Optional physics overrides. Omission retains legacy rig geometry.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub physics: Option<PhysicsConfig>,
}

#[derive(Clone, Copy, Debug, Default, Deserialize)]
pub struct PlannerLimits {
    pub speed_mps: Option<f64>,
    pub corner_accel_g: Option<f64>,
}

#[derive(Serialize)]
pub struct PlannerLimitOptions {
    speed_mps: LimitRange,
    corner_accel_g: LimitRange,
}

#[derive(Serialize)]
struct LimitRange {
    default: f64,
    min: f64,
    max: f64,
}

impl LimitRange {
    fn new(default: f64, min: f64, max: f64) -> Self {
        Self {
            default,
            min: min.min(default),
            max: max.max(default),
        }
    }

    fn validate(&self, value: f64, label: &str, unit: &str) -> Result<(), String> {
        if (self.min..=self.max).contains(&value) {
            Ok(())
        } else {
            Err(format!(
                "{label} must be between {} and {} {unit}",
                self.min, self.max
            ))
        }
    }
}

impl PlannerLimitOptions {
    pub fn new(rig: DriveModel, physics: PhysicsConfig) -> Self {
        let max_speed = ((physics.steady_speed_mps() * 100.0).round() / 100.0).max(0.15);
        Self {
            speed_mps: LimitRange::new(rig.speed, 0.15, max_speed),
            corner_accel_g: LimitRange::new(
                rig.corner_accel_mps2 / physics.vehicle.gravity,
                0.015,
                0.600,
            ),
        }
    }
}

impl PlannerLimits {
    pub fn apply(self, course: &mut SimulationCourse) -> Result<(), String> {
        if self.speed_mps.is_none() && self.corner_accel_g.is_none() {
            return Ok(());
        }
        let physics = course.physics_config()?;
        let mut rig = course.rig;
        let options = PlannerLimitOptions::new(rig, physics);
        if let Some(speed) = self.speed_mps {
            options.speed_mps.validate(speed, "Speed limit", "m/s")?;
            rig.speed = speed;
        }
        if let Some(accel) = self.corner_accel_g {
            options
                .corner_accel_g
                .validate(accel, "Cornering limit", "g")?;
            rig.corner_accel_mps2 = accel * physics.vehicle.gravity;
        }
        course.rig = rig;
        Ok(())
    }
}

impl SimulationCourse {
    fn track(&self) -> Track<'_> {
        Track {
            path: &self.path,
            lane_width: self.lane_width,
            drive: &self.rig,
        }
    }

    fn physics_config(&self) -> Result<PhysicsConfig, String> {
        if let Some(config) = self.physics {
            if (self.rig.wheelbase - config.vehicle.wheelbase_m).abs() > 1e-6
                || (self.rig.max_steer - config.steering.max_angle_rad).abs() > 1e-6
            {
                return Err(
                    "Explicit physics wheelbase and steering limit must agree with the rig".into(),
                );
            }
            return Ok(config);
        }

        // Older course files specified geometry only in the controller rig.
        let mut config = PhysicsConfig::default();
        let geometry_scale = self.rig.wheelbase / config.vehicle.wheelbase_m;
        config.vehicle.wheelbase_m = self.rig.wheelbase;
        config.vehicle.cg_to_front_m *= geometry_scale;
        config.vehicle.cg_to_rear_m *= geometry_scale;
        config.steering.max_angle_rad = self.rig.max_steer;
        config.steering.mechanical_stop_rad =
            config.steering.mechanical_stop_rad.max(self.rig.max_steer);
        Ok(config)
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct PoseSeed {
    pub at_ms: f64,
    pub pose: Pose,
}

/// Keep the initial pose in the start segment's coordinate frame after an edit.
pub fn remap_start(original: &[Pixel], edited: &[Pixel], mut seed: PoseSeed) -> PoseSeed {
    let ([a, b, ..], [c, d, ..]) = (original, edited) else {
        return seed;
    };
    if a == c && b == d {
        return seed;
    }
    let heading = |from: &Pixel, to: &Pixel| (to[1] - from[1]).atan2(to[0] - from[0]);
    let delta = heading(c, d) - heading(a, b);
    let (sin, cos) = delta.sin_cos();
    let x = seed.pose.x - a[0];
    let y = seed.pose.y - a[1];
    seed.pose.x = c[0] + cos * x - sin * y;
    seed.pose.y = c[1] + sin * x + cos * y;
    seed.pose.yaw += delta;
    seed
}

#[derive(Clone, Copy, Debug)]
pub struct SimulationOptions {
    pub laps: u32,
    pub seed: u64,
}

impl Default for SimulationOptions {
    fn default() -> Self {
        Self { laps: 3, seed: 1 }
    }
}

#[derive(Clone, Copy, Debug, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum RunStatus {
    Completed,
    Stalled,
    TimeLimit,
    TrackingLost,
}

#[derive(Clone, Debug, Serialize)]
pub struct CommandFrame {
    pub at_ms: f64,
    pub actual_pose: Pose,
    pub course_progress_m: f64,
    pub estimated_pose: Option<Pose>,
    pub detection_pose: Option<Pose>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detection_captured_ms: Option<f64>,
    pub command: Target,
    pub requested_pwm: f64,
    pub cross_track_error_m: f64,
    pub recovery_active: bool,
    #[serde(flatten)]
    pub plant: PlantSample,
}

#[derive(Clone, Debug, Serialize)]
pub struct AppliedDisturbance {
    pub at_ms: f64,
    pub lateral_m: f64,
    pub yaw_rad: f64,
    pub actual_pose: Pose,
}

#[derive(Clone, Debug, Serialize)]
pub struct SimulationMetrics {
    pub distance_m: f64,
    pub requested_laps: u32,
    pub completed_laps: f64,
    pub cross_track_rmse_m: f64,
    pub cross_track_max_m: f64,
    pub command_count: usize,
    pub recoveries_completed: usize,
}

#[derive(Clone, Debug, Serialize)]
pub struct SimulationResult {
    pub status: RunStatus,
    pub initial_detection: PoseSeed,
    pub noise_seed: u64,
    pub elapsed_ms: f64,
    pub final_pose: Pose,
    pub final_state: PlantSample,
    pub physics: PhysicsConfig,
    pub step_ms: f64,
    pub detection_period_ms: f64,
    pub position_noise_std_m: f64,
    pub yaw_noise_std_rad: f64,
    pub disturbances: Vec<AppliedDisturbance>,
    pub metrics: SimulationMetrics,
    pub commands: Vec<CommandFrame>,
}

struct RunLimits {
    physics: PhysicsConfig,
    perimeter: f64,
    initial_station: f64,
    initial_error: f64,
    target_distance: f64,
    step_ms: f64,
    expected_ticks: usize,
    tick_budget: usize,
    stall_ticks: usize,
    follow_tick_budget: usize,
}

fn run_limits(
    course: &SimulationCourse,
    initial: PoseSeed,
    laps: u32,
) -> Result<RunLimits, String> {
    if !course.rig.valid() {
        return Err("Invalid kart dimensions or planner limits".into());
    }
    let physics = course.physics_config()?;
    physics.validate()?;
    let track = course.track();
    let perimeter = track.perimeter()?;
    if !(0.0..=1e12).contains(&initial.at_ms) {
        return Err("Seed detection time must be between 0 and 10¹² ms".into());
    }
    if !initial.pose.yaw.is_finite() {
        return Err("Seed heading must be finite".into());
    }
    if [initial.pose.x, initial.pose.y, course.lane_width]
        .into_iter()
        .chain(course.path.iter().flatten().copied())
        .any(|value| !(-MAX_MAP_COORDINATE_M..=MAX_MAP_COORDINATE_M).contains(&value))
    {
        return Err(
            "Course coordinates, seed position and lane width must be finite and within ±10¹² m"
                .into(),
        );
    }
    if !(1..=20).contains(&laps) {
        return Err("Choose between 1 and 20 laps".into());
    }
    let (initial_position, initial_error) = project_to_path(initial.pose, &course.path, None);
    let initial_position = initial_position.expect("validated path");
    let target_distance = perimeter * f64::from(laps);
    let timing = physics.simulation;
    let step_ms = timing.control_dt_s * 1000.0;
    let nominal_speed = course.rig.speed.min(physics.no_load_speed_mps() * 0.95);
    let step_distance = nominal_speed * timing.control_dt_s;
    let max_step_turn = step_distance / physics.minimum_radius_m();
    if step_distance > perimeter / 4.0 || max_step_turn > PI / 2.0 {
        return Err(
            "Kart speed or turn radius is too extreme for the configured control step".into(),
        );
    }
    let physics_steps = (timing.control_dt_s / timing.physics_dt_s).round() as usize;
    let tick_budget = MAX_TICKS
        .min(MAX_TICK_SEGMENTS / course.path.len())
        .min(MAX_PHYSICS_STEPS / physics_steps);
    let expected_ticks = (target_distance / step_distance).ceil();
    if expected_ticks > tick_budget as f64 {
        return Err(format!(
            "Course exceeds the simulation budget of {tick_budget} ticks at nominal speed"
        ));
    }
    let expected_ticks = expected_ticks as usize;
    let corner_speed = (course.rig.corner_accel_mps2 * physics.minimum_radius_m())
        .sqrt()
        .min(nominal_speed);
    let budget_ticks = (target_distance / (corner_speed * timing.control_dt_s)).ceil() as usize;
    let stall_ticks = (STALL_DURATION_S / timing.control_dt_s).round() as usize;
    let follow_tick_budget = (budget_ticks.max(expected_ticks) * 3)
        .max(stall_ticks)
        .min(tick_budget);
    Ok(RunLimits {
        physics,
        perimeter,
        initial_station: initial_position,
        initial_error,
        target_distance,
        step_ms,
        expected_ticks,
        tick_budget,
        stall_ticks,
        follow_tick_budget,
    })
}

pub fn simulate(
    course: &SimulationCourse,
    initial: PoseSeed,
    options: SimulationOptions,
) -> Result<SimulationResult, String> {
    let RunLimits {
        physics,
        perimeter,
        initial_station,
        initial_error,
        target_distance,
        step_ms,
        expected_ticks,
        tick_budget,
        stall_ticks,
        follow_tick_budget,
    } = run_limits(course, initial, options.laps)?;
    let track = course.track();
    let timing = physics.simulation;
    let detector_step = (DETECTION_PERIOD_MS / step_ms).round() as usize;

    let mut cart = Plant::new(physics, initial.pose);
    let mut planner = TrajectoryPlanner::default()
        .with_command_delay_s(timing.command_delay_s)
        .with_simulated_recovery(SIMULATED_RECOVERY_ENVELOPE_M)
        .with_recovery_distances(crate::physics::recovery_distances(physics));
    let mut rng = NormalRng::new(options.seed);
    let mut commands = Vec::with_capacity(expected_ticks);
    let mut status = RunStatus::TimeLimit;
    let mut stalled_ticks = 0;
    let mut progress = CourseProgress::new(initial_station, perimeter);
    let mut cross_track_error_m = initial_error;
    let mut follow_ticks = 0;

    for tick in 0..tick_budget {
        let at_ms = initial.at_ms + tick as f64 * step_ms;
        let actual_pose = cart.pose();
        let plant = cart.sample();
        let detection_pose = if tick == 0 {
            Some(initial.pose)
        } else {
            (tick % detector_step == 0).then(|| noisy_pose(actual_pose, &mut rng))
        };
        // The fast preview uses full plant feedback. Noisy samples are
        // diagnostics. The synthetic camera trial exercises pose estimation.
        let command = planner.command(track, actual_pose, Some(plant.actual_speed_mps), at_ms);
        let recovery_active = planner.recovering();
        if let Some(station_m) = planner.take_rejoined_station() {
            progress.rejoin(actual_pose, &course.path, course.lane_width, station_m);
        }
        let actuation =
            actuation_for_motion(physics, command, plant.actual_speed_mps, recovery_active);
        commands.push(CommandFrame {
            at_ms,
            actual_pose,
            course_progress_m: progress.distance_m,
            estimated_pose: Some(actual_pose),
            detection_pose,
            detection_captured_ms: None,
            command,
            requested_pwm: actuation.pwm,
            cross_track_error_m,
            recovery_active,
            plant,
        });

        let previous_distance = cart.distance_m;
        cart.advance(actuation);
        let next = cart.sample();
        let pose = cart.pose();
        if ![
            pose.x,
            pose.y,
            pose.yaw,
            cart.distance_m,
            next.actual_speed_mps,
        ]
        .iter()
        .all(|value| value.is_finite())
        {
            return Err("Physics diverged. Check the vehicle and drive parameters.".into());
        }
        let travelled = cart.distance_m - previous_distance;
        cross_track_error_m = progress.advance(
            pose,
            &course.path,
            travelled,
            next.actual_speed_mps,
            recovery_active,
        );
        if progress.distance_m >= target_distance {
            status = RunStatus::Completed;
            break;
        }

        // A low-speed recovery uses the same bounded integration budget as the
        // lap but contributes neither ordinary follow time nor lap progress
        // until its rejoin has been verified.
        if !recovery_active {
            follow_ticks += 1;
            if follow_ticks >= follow_tick_budget {
                break;
            }
        }

        if travelled < 1e-8 {
            stalled_ticks += 1;
            if stalled_ticks >= stall_ticks {
                status = RunStatus::Stalled;
                break;
            }
        } else {
            stalled_ticks = 0;
        }
    }

    let distance_m = cart.distance_m;
    let (sum_squared_error, max_error) = commands.iter().fold((0.0_f64, 0.0_f64), |acc, frame| {
        (
            acc.0 + frame.cross_track_error_m.powi(2),
            acc.1.max(frame.cross_track_error_m),
        )
    });
    let cross_track_rmse_m = if commands.is_empty() {
        0.0
    } else {
        (sum_squared_error / commands.len() as f64).sqrt()
    };

    Ok(SimulationResult {
        status,
        initial_detection: initial,
        noise_seed: options.seed,
        elapsed_ms: commands.len() as f64 * step_ms,
        final_pose: cart.pose(),
        final_state: cart.sample(),
        physics,
        step_ms,
        detection_period_ms: DETECTION_PERIOD_MS,
        position_noise_std_m: POSITION_NOISE_M,
        yaw_noise_std_rad: YAW_NOISE_RAD,
        disturbances: Vec::new(),
        metrics: SimulationMetrics {
            distance_m,
            requested_laps: options.laps,
            completed_laps: progress.distance_m / perimeter,
            cross_track_rmse_m,
            cross_track_max_m: max_error,
            command_count: commands.len(),
            recoveries_completed: progress.recoveries_completed,
        },
        commands,
    })
}

struct NormalRng {
    state: u64,
    spare: Option<f64>,
}

impl NormalRng {
    fn new(seed: u64) -> Self {
        Self {
            state: seed,
            spare: None,
        }
    }

    fn uniform(&mut self) -> f64 {
        let mut z = self.state.wrapping_add(0x9e3779b97f4a7c15);
        self.state = z;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^= z >> 31;
        ((z >> 11) as f64 + 0.5) / ((1_u64 << 53) as f64)
    }

    fn normal(&mut self) -> f64 {
        if let Some(value) = self.spare.take() {
            return value;
        }
        let radius = (-2.0 * self.uniform().ln()).sqrt();
        let angle = 2.0 * PI * self.uniform();
        self.spare = Some(radius * angle.sin());
        radius * angle.cos()
    }
}

fn noisy_pose(pose: Pose, rng: &mut NormalRng) -> Pose {
    Pose {
        x: pose.x + rng.normal() * POSITION_NOISE_M,
        y: pose.y + rng.normal() * POSITION_NOISE_M,
        yaw: wrap_angle(pose.yaw + rng.normal() * YAW_NOISE_RAD),
    }
}

fn wrap_angle(angle: f64) -> f64 {
    (angle + PI).rem_euclid(2.0 * PI) - PI
}

struct CourseProgress {
    station_m: f64,
    perimeter_m: f64,
    distance_m: f64,
    recovery_distance_m: f64,
    recoveries_completed: usize,
}

impl CourseProgress {
    fn new(station_m: f64, perimeter_m: f64) -> Self {
        Self {
            station_m,
            perimeter_m,
            distance_m: 0.0,
            recovery_distance_m: 0.0,
            recoveries_completed: 0,
        }
    }

    fn advance(
        &mut self,
        pose: Pose,
        path: &[Pixel],
        travelled_m: f64,
        speed_mps: f64,
        recovering: bool,
    ) -> f64 {
        if recovering {
            self.recovery_distance_m += travelled_m;
            return project_to_path(pose, path, None).1;
        }

        // Nearby track branches can offer competing projections. Use only a
        // station within reach of the kart's physical advance this step.
        let (station, error) = project_to_path(
            pose,
            path,
            Some((self.station_m, self.perimeter_m, travelled_m * 3.0)),
        );
        if let Some(station) = station {
            let delta = wrapped_distance(station - self.station_m, self.perimeter_m);
            if delta <= 0.0 || speed_mps > 0.0 {
                self.distance_m += delta;
            }
            self.station_m = station;
        }
        error
    }

    fn rejoin(&mut self, pose: Pose, path: &[Pixel], lane_width: f64, verified_station_m: f64) {
        let verified_station = verified_station_m.rem_euclid(self.perimeter_m);
        if let (Some(station), _) = project_to_path(
            pose,
            path,
            Some((verified_station, self.perimeter_m, lane_width)),
        ) {
            // The planner has confirmed a local rejoin. Count only a reachable
            // signed change in station instead of any detour arcs taken off lane.
            let delta = wrapped_distance(station - self.station_m, self.perimeter_m);
            let reachable_span = self.recovery_distance_m.min(self.perimeter_m / 4.0);
            if delta.abs() <= reachable_span {
                self.distance_m += delta;
            }
            self.station_m = station;
            self.recoveries_completed += 1;
        }
        self.recovery_distance_m = 0.0;
    }
}

fn wrapped_distance(delta: f64, perimeter: f64) -> f64 {
    if delta > perimeter * 0.5 {
        delta - perimeter
    } else if delta < -perimeter * 0.5 {
        delta + perimeter
    } else {
        delta
    }
}

fn project_to_path(
    pose: Pose,
    path: &[Pixel],
    reachable: Option<(f64, f64, f64)>,
) -> (Option<f64>, f64) {
    let mut best_error = f64::INFINITY;
    let mut reachable_error = f64::INFINITY;
    let mut reachable_position = None;
    let mut offset = 0.0;
    for i in 0..path.len() {
        let a = path[i];
        let b = path[(i + 1) % path.len()];
        let dx = b[0] - a[0];
        let dy = b[1] - a[1];
        let length = dx.hypot(dy);
        let t = (((pose.x - a[0]) * (dx / length) + (pose.y - a[1]) * (dy / length)) / length)
            .clamp(0.0, 1.0);
        let error = (pose.x - a[0] - t * dx).hypot(pose.y - a[1] - t * dy);
        let position = offset + t * length;
        best_error = best_error.min(error);
        if error < reachable_error
            && reachable.is_none_or(|(last, perimeter, span)| {
                wrapped_distance(position - last, perimeter).abs() <= span
            })
        {
            reachable_error = error;
            reachable_position = Some(position);
        }
        offset += length;
    }
    (reachable_position, best_error)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn course() -> SimulationCourse {
        serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap()
    }

    fn initial_pose() -> PoseSeed {
        serde_json::from_str(include_str!("../../../examples/demo-pose.json")).unwrap()
    }

    #[test]
    fn planner_limits_include_custom_defaults_and_use_configured_gravity() {
        let mut course = course();
        course.rig.speed = 1.70;
        course.rig.corner_accel_mps2 = 5.20;
        course.physics.as_mut().unwrap().vehicle.gravity = 8.0;

        assert!(PlannerLimits {
            speed_mps: Some(1.58),
            corner_accel_g: Some(0.66),
        }
        .apply(&mut course)
        .is_err());
        assert_eq!(course.rig.speed, 1.70);
        assert_eq!(course.rig.corner_accel_mps2, 5.20);

        PlannerLimits {
            speed_mps: Some(1.70),
            corner_accel_g: Some(0.60),
        }
        .apply(&mut course)
        .unwrap();
        assert_eq!(course.rig.speed, 1.70);
        assert_eq!(course.rig.corner_accel_mps2, 4.80);
        assert_eq!(course.physics.unwrap().vehicle.gravity, 8.0);
    }

    #[test]
    fn simulation_completes_laps_with_bounded_commands_and_detections() {
        let course = course();
        let result = simulate(&course, initial_pose(), SimulationOptions::default()).unwrap();
        assert!(matches!(result.status, RunStatus::Completed));
        assert_eq!(result.metrics.requested_laps, 3);
        assert!(result.metrics.completed_laps >= 3.0);
        assert!(result.disturbances.is_empty());
        assert!(result.commands.iter().all(|frame| {
            (0.0..=course.rig.speed).contains(&frame.command.speed)
                && frame.command.steering.abs() <= course.rig.max_steer
        }));
        assert!(result
            .commands
            .iter()
            .any(|frame| frame.detection_pose.is_some()));
    }

    #[test]
    fn compact_demo_uses_guarded_steering_without_changing_cad_defaults() {
        let course = course();
        let physics = course.physics_config().unwrap();
        assert_eq!(physics.steering.max_angle_rad, 25f64.to_radians());
        assert!((physics.minimum_radius_m() - 0.532).abs() < 0.001);
        assert_eq!(
            physics.steering.mechanical_stop_rad,
            PhysicsConfig::default().steering.mechanical_stop_rad
        );
        assert_eq!(physics.drive.max_pwm, 0.75);
        assert_eq!(course.rig.speed, 1.50);
        assert_eq!(course.rig.corner_accel_mps2, 2.943);
        assert!(course
            .path
            .iter()
            .all(|[x, y]| x.abs() <= 1.68 && y.abs() <= 0.84));
        let result = simulate(
            &course,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .expect("valid compact demo");
        assert!(matches!(result.status, RunStatus::Completed));
        assert_eq!(result.metrics.recoveries_completed, 0);
        assert!(result
            .commands
            .iter()
            .all(|frame| frame.command.speed >= 0.0 && !frame.recovery_active));

        let mut full_pace = course;
        PlannerLimits {
            speed_mps: Some(1.58),
            corner_accel_g: Some(0.60),
        }
        .apply(&mut full_pace)
        .unwrap();
        let fast = simulate(
            &full_pace,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .expect("valid full-pace compact demo");
        assert!(matches!(fast.status, RunStatus::Completed));
        assert_eq!(fast.metrics.recoveries_completed, 0);
        assert!(fast
            .commands
            .iter()
            .any(|frame| frame.plant.lateral_acceleration_warning));
    }

    #[test]
    fn recovery_credits_only_a_reachable_station_at_verified_rejoin() {
        let path = [[-1.0, 0.0], [1.0, 0.0], [1.0, 1.0], [-1.0, 1.0]];
        let mut progress = CourseProgress::new(1.8, 6.0);
        let rejoined = Pose {
            x: 1.0,
            y: 0.2,
            yaw: PI * 0.5,
        };
        progress.advance(rejoined, &path, 0.5, 0.18, true);
        assert_eq!(progress.distance_m, 0.0);
        progress.rejoin(rejoined, &path, 0.42, 2.2);
        assert!((progress.distance_m - 0.4).abs() < 1e-12);
        assert_eq!(progress.recoveries_completed, 1);

        let distant = Pose {
            x: -0.5,
            y: 1.0,
            yaw: PI,
        };
        progress.advance(distant, &path, 0.2, 0.18, true);
        progress.rejoin(distant, &path, 0.42, 4.5);
        assert!((progress.distance_m - 0.4).abs() < 1e-12);
    }

    #[test]
    fn trace_keeps_pose_continuous_across_detection_frames() {
        let course = course();
        let result = simulate(
            &course,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .unwrap();
        assert!(result.disturbances.is_empty());
        for pair in result.commands.windows(2) {
            let [a, b] = pair else { unreachable!() };
            let distance =
                (b.actual_pose.x - a.actual_pose.x).hypot(b.actual_pose.y - a.actual_pose.y);
            // The true pose advances at the physical speed, including on detection ticks.
            let speed_bound = a
                .plant
                .actual_speed_mps
                .abs()
                .max(b.plant.actual_speed_mps.abs());
            assert!(
                distance <= (speed_bound + 0.005) * 0.020,
                "{distance} m between frames"
            );
        }
    }

    #[test]
    fn reverse_recovery_requests_forward_drive_before_the_plant_stops() {
        // Keep the misaligned start tied to its known recovery course.
        let mut recovery_course = course();
        let radius = 0.62;
        recovery_course.lane_width = 0.52;
        recovery_course.anchors = None;
        recovery_course.path = vec![[0.0, -radius], [0.41, -radius]];
        for side in [1.0, -1.0] {
            for step in 0..=16 {
                let angle = -PI / 2.0 + f64::from(step) * PI / 16.0;
                let round = |value: f64| (value * 1e6).round() / 1e6;
                recovery_course.path.push([
                    round(side * (0.82 + radius * angle.cos())),
                    round(side * radius * angle.sin()),
                ]);
            }
            recovery_course.path.extend([
                [0.41 * side, radius * side],
                [0.0, radius * side],
                [-0.41 * side, radius * side],
            ]);
        }
        recovery_course
            .path
            .truncate(recovery_course.path.len() - 2);
        let initial = PoseSeed {
            at_ms: 0.0,
            pose: Pose {
                x: 0.80,
                y: -0.62,
                yaw: -0.55,
            },
        };
        let result = simulate(
            &recovery_course,
            initial,
            SimulationOptions { laps: 1, seed: 1 },
        )
        .expect("valid recovery scenario");
        assert!(matches!(result.status, RunStatus::Completed));
        let reverse = result
            .commands
            .iter()
            .position(|frame| frame.command.speed < 0.0)
            .expect("recoverable start needs reverse");
        let forward = result.commands[reverse..]
            .iter()
            .position(|frame| frame.command.speed > 0.0)
            .map(|index| reverse + index)
            .expect("recovery eventually resumes forward drive");
        assert!(result.commands[reverse..forward]
            .iter()
            .all(|frame| frame.requested_pwm < 0.0));
        assert!(result.commands[forward].requested_pwm > 0.0);
        assert!(result.commands[forward].plant.actual_speed_mps < -0.02);
        assert!(result.commands[forward..]
            .iter()
            .all(|frame| frame.command.speed >= 0.0));
    }

    #[test]
    fn sharp_rectangle_completes_in_both_directions_via_bounded_three_point_turns() {
        for side in [1.0, -1.0] {
            let mut course = course();
            course.lane_width = 0.42;
            course.path = vec![
                [0.0, 0.0],
                [0.65, 0.0],
                [1.3, 0.0],
                [1.3, 1.3 * side],
                [0.0, 1.3 * side],
                [-1.3, 1.3 * side],
                [-1.3, 0.0],
                [-0.65, 0.0],
            ];
            let result = simulate(
                &course,
                PoseSeed {
                    at_ms: 0.0,
                    pose: Pose::default(),
                },
                SimulationOptions { laps: 1, seed: 1 },
            )
            .expect("valid sharp rectangle");
            let allowance = (course.lane_width - course.rig.kart_width) * 0.5;
            assert!(matches!(result.status, RunStatus::Completed));
            assert!((1.0..1.02).contains(&result.metrics.completed_laps));
            assert_eq!(result.metrics.recoveries_completed, 4);
            assert!(result.metrics.cross_track_max_m > allowance);
            assert!(result.final_pose.x.hypot(result.final_pose.y) < 0.04);

            let mut previous_direction = 1.0;
            let mut gear_changes = 0;
            let mut reverse_legs_m = Vec::new();
            let mut current_reverse_m = 0.0;
            for (index, frame) in result.commands.iter().enumerate() {
                let speed = frame.command.speed;
                if speed != 0.0 && speed.signum() != previous_direction {
                    assert!(frame.recovery_active);
                    assert!(result.commands[index - 1].requested_pwm * previous_direction > 0.0);
                    assert!(frame.requested_pwm * speed > 0.0);
                    assert!(frame.plant.actual_speed_mps * previous_direction > 0.0);
                    gear_changes += 1;
                    previous_direction = speed.signum();
                    if previous_direction > 0.0 {
                        reverse_legs_m.push(current_reverse_m);
                        current_reverse_m = 0.0;
                    }
                }
                if previous_direction < 0.0 {
                    current_reverse_m +=
                        (-frame.plant.actual_speed_mps).max(0.0) * result.step_ms / 1000.0;
                }
            }
            assert_eq!(gear_changes, 8);
            assert_eq!(reverse_legs_m.len(), 4);
            assert!(
                reverse_legs_m.iter().all(|distance| *distance >= 0.24),
                "reverse leg distances were {reverse_legs_m:?}"
            );
        }
    }

    #[test]
    fn physics_overrides_require_shared_geometry_and_keep_legacy_defaults() {
        let json = include_str!("../../../examples/demo-course.json");
        let mut legacy: serde_json::Value = serde_json::from_str(json).unwrap();
        legacy.as_object_mut().unwrap().remove("physics");
        legacy["rig"]
            .as_object_mut()
            .unwrap()
            .remove("corner_accel_mps2");
        legacy["rig"]["wheelbase"] = serde_json::json!(0.16);
        legacy["rig"]["max_steer"] = serde_json::json!(0.55);
        let course: SimulationCourse = serde_json::from_value(legacy).unwrap();
        assert_eq!(course.rig.corner_accel_mps2, 0.22);
        assert!(course.physics.is_none());
        let inherited = course.physics_config().unwrap();
        assert_eq!(inherited.vehicle.wheelbase_m, 0.16);
        assert_eq!(inherited.steering.max_angle_rad, 0.55);
        inherited.validate().unwrap();

        let mut contradictory: SimulationCourse = serde_json::from_str(json).unwrap();
        contradictory
            .physics
            .as_mut()
            .unwrap()
            .steering
            .max_angle_rad = 0.37;
        let error = simulate(
            &contradictory,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .unwrap_err();
        assert!(error.contains("agree with the rig"));
    }

    #[test]
    fn cart_outside_track_fails_safe_and_stops() {
        let course = course();
        let seed = PoseSeed {
            at_ms: 0.0,
            pose: Pose {
                x: 10.0,
                y: 10.0,
                yaw: 0.0,
            },
        };
        let result = simulate(&course, seed, SimulationOptions { laps: 1, seed: 1 }).unwrap();
        assert!(matches!(result.status, RunStatus::Stalled));
        assert!(result
            .commands
            .iter()
            .all(|frame| frame.command.speed == 0.0));
    }

    #[test]
    fn seeded_run_is_reproducible() {
        let course = course();
        let options = SimulationOptions { laps: 1, seed: 42 };
        let first =
            serde_json::to_vec(&simulate(&course, initial_pose(), options).unwrap()).unwrap();
        let second =
            serde_json::to_vec(&simulate(&course, initial_pose(), options).unwrap()).unwrap();
        assert_eq!(first, second);
    }

    #[test]
    fn invalid_seed_pose_is_rejected() {
        let mut seed = initial_pose();
        seed.pose.x = f64::NAN;
        assert!(simulate(&course(), seed, SimulationOptions::default()).is_err());
    }

    #[test]
    fn rejects_runs_that_exceed_the_tick_budget_at_nominal_speed() {
        let mut course = course();
        course.rig.speed = 0.001;
        let error = simulate(&course, initial_pose(), SimulationOptions::default()).unwrap_err();
        assert!(error.contains("simulation budget"));
    }

    #[test]
    fn svg_contains_map_trails_and_command_charts() {
        let course = course();
        let result = simulate(
            &course,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .unwrap();
        let svg = render_svg(&course, &result);
        assert!(svg.starts_with("<svg "));
        assert!(svg.contains("actual"));
        assert!(svg.contains("Applied"));
        assert!(svg.contains("Driving commands"));
        assert!(svg.ends_with("</svg>\n"));
    }
}
