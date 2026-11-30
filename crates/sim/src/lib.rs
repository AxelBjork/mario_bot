use kart_core::{
    control::{Odometry, Target, Tracker, TrajectoryPlanner},
    DriveModel, Pixel, Pose, Track,
};
use serde::{Deserialize, Serialize};
use std::f64::consts::PI;

mod report;
pub use report::render_svg;

const STEP_MS: f64 = 20.0;
const DETECTION_PERIOD_MS: f64 = 100.0;
const POSITION_NOISE_M: f64 = 0.005;
const YAW_NOISE_RAD: f64 = PI / 180.0;
const STEERING_RATE_RAD_S: f64 = 2.0;
const STALL_TICKS: usize = 250;
const MAX_TICKS: usize = 30_000;
const MAX_TICK_SEGMENTS: usize = 2_000_000;
// Preserve millimetre-scale geometry even near the coordinate limit.
const MAX_MAP_COORDINATE_M: f64 = 1e12;

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct SimulationCourse {
    /// Physical dimensions and simulated encoder scales.
    pub rig: DriveModel,
    pub path: Vec<Pixel>,
    pub lane_width: f64,
}

impl SimulationCourse {
    fn track(&self) -> Track<'_> {
        Track {
            path: &self.path,
            lane_width: self.lane_width,
            drive: &self.rig,
        }
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct PoseSeed {
    pub at_ms: f64,
    pub pose: Pose,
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
}

#[derive(Clone, Debug, Serialize)]
pub struct CommandFrame {
    pub at_ms: f64,
    pub actual_pose: Pose,
    pub course_progress_m: f64,
    pub estimated_pose: Option<Pose>,
    pub detection_pose: Option<Pose>,
    pub command: Target,
    pub cross_track_error_m: f64,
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
}

#[derive(Clone, Debug, Serialize)]
pub struct SimulationResult {
    pub status: RunStatus,
    pub initial_detection: PoseSeed,
    pub noise_seed: u64,
    pub elapsed_ms: f64,
    pub final_pose: Pose,
    pub step_ms: f64,
    pub detection_period_ms: f64,
    pub position_noise_std_m: f64,
    pub yaw_noise_std_rad: f64,
    pub disturbances: Vec<AppliedDisturbance>,
    pub metrics: SimulationMetrics,
    pub commands: Vec<CommandFrame>,
}

pub fn simulate(
    course: &SimulationCourse,
    initial: PoseSeed,
    options: SimulationOptions,
) -> Result<SimulationResult, String> {
    if !course.rig.valid() {
        return Err("Invalid kart dimensions, limits or encoder scales".into());
    }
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
    if !(1..=20).contains(&options.laps) {
        return Err("Choose between 1 and 20 laps".into());
    }
    let (initial_position, initial_error) = project_to_path(initial.pose, &course.path);
    let target_distance = perimeter * f64::from(options.laps);
    let nominal_speed = course.rig.speed;
    let step_s = STEP_MS / 1000.0;
    let step_distance = nominal_speed * step_s;
    let max_step_turn = step_distance * course.rig.max_steer.tan() / course.rig.wheelbase;
    if step_distance > perimeter / 4.0 || max_step_turn > PI / 2.0 {
        return Err("Kart speed or turn radius is too extreme for a 20 ms simulation step".into());
    }
    let tick_budget = MAX_TICKS.min(MAX_TICK_SEGMENTS / course.path.len());
    let expected_ticks = (target_distance / step_distance).ceil();
    if expected_ticks > tick_budget as f64 {
        return Err(format!(
            "Course exceeds the simulation budget of {tick_budget} ticks at nominal speed"
        ));
    }
    let expected_ticks = expected_ticks as usize;
    let max_ticks = (expected_ticks * 2).max(STALL_TICKS).min(tick_budget);
    if step_distance * max_ticks as f64 / course.rig.metres_per_tick.abs() > f64::from(i32::MAX)
        || course.rig.max_steer / course.rig.steering_rad_per_tick.abs() > f64::from(i32::MAX)
    {
        return Err("Encoder scales exceed the simulated counter range".into());
    }
    let detector_step = (DETECTION_PERIOD_MS / STEP_MS).round() as usize;

    let mut cart = CartModel::new(initial.pose);
    let mut tracker = Tracker::default();
    let mut planner = TrajectoryPlanner::default();
    tracker.update(cart.odometry(&course.rig), initial.at_ms, &course.rig);
    tracker.observe(initial.pose, initial.at_ms);
    let mut rng = NormalRng::new(options.seed);
    let mut commands = Vec::with_capacity(expected_ticks);
    let mut disturbances = Vec::with_capacity(2);
    let mut next_disturbance = 0;
    let disturbance_schedule = [
        (target_distance / 3.0, 0.035, 0.06),
        (target_distance * 2.0 / 3.0, -0.035, -0.06),
    ];
    let mut status = RunStatus::TimeLimit;
    let mut stalled_ticks = 0;
    let mut last_path_position = initial_position;
    let mut cross_track_error_m = initial_error;
    let mut course_progress_m = 0.0;

    for tick in 0..max_ticks {
        let at_ms = initial.at_ms + tick as f64 * STEP_MS;
        let detection_pose = if tick > 0 && tick % detector_step == 0 {
            let pose = noisy_pose(cart.pose, &mut rng);
            tracker.observe(pose, at_ms);
            Some(pose)
        } else if tick == 0 {
            Some(initial.pose)
        } else {
            None
        };

        let estimated_pose = tracker.estimate(at_ms, &course.rig);
        let command = estimated_pose
            .map(|pose| planner.command(track, pose, tracker.velocity_mps(), at_ms))
            .unwrap_or(Target {
                speed: 0.0,
                steering: 0.0,
            });
        commands.push(CommandFrame {
            at_ms,
            actual_pose: cart.pose,
            course_progress_m,
            estimated_pose,
            detection_pose,
            command,
            cross_track_error_m,
        });

        let previous_distance = cart.distance_m;
        cart.step(command, step_s, &course.rig);
        while next_disturbance < disturbance_schedule.len()
            && cart.distance_m >= disturbance_schedule[next_disturbance].0
        {
            let (_, lateral_m, yaw_rad) = disturbance_schedule[next_disturbance];
            cart.apply_disturbance(lateral_m, yaw_rad);
            disturbances.push(AppliedDisturbance {
                at_ms: at_ms + STEP_MS,
                lateral_m,
                yaw_rad,
                actual_pose: cart.pose,
            });
            next_disturbance += 1;
        }

        let (position, error) = project_to_path(cart.pose, &course.path);
        cross_track_error_m = error;
        let mut progress_delta = position - last_path_position;
        if progress_delta > perimeter * 0.5 {
            progress_delta -= perimeter;
        } else if progress_delta < -perimeter * 0.5 {
            progress_delta += perimeter;
        }
        course_progress_m += progress_delta;
        last_path_position = position;
        if course_progress_m >= target_distance {
            status = RunStatus::Completed;
            break;
        }

        let next_at_ms = at_ms + STEP_MS;
        tracker.update(cart.odometry(&course.rig), next_at_ms, &course.rig);
        if cart.distance_m - previous_distance < 1e-8 {
            stalled_ticks += 1;
            if stalled_ticks >= STALL_TICKS {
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
        elapsed_ms: commands.len() as f64 * STEP_MS,
        final_pose: cart.pose,
        step_ms: STEP_MS,
        detection_period_ms: DETECTION_PERIOD_MS,
        position_noise_std_m: POSITION_NOISE_M,
        yaw_noise_std_rad: YAW_NOISE_RAD,
        disturbances,
        metrics: SimulationMetrics {
            distance_m,
            requested_laps: options.laps,
            completed_laps: course_progress_m / perimeter,
            cross_track_rmse_m,
            cross_track_max_m: max_error,
            command_count: commands.len(),
        },
        commands,
    })
}

#[derive(Clone, Copy)]
struct CartModel {
    pose: Pose,
    steering_rad: f64,
    distance_m: f64,
    odometer_m: f64,
}

impl CartModel {
    fn new(pose: Pose) -> Self {
        Self {
            pose,
            steering_rad: 0.0,
            distance_m: 0.0,
            odometer_m: 0.0,
        }
    }

    fn step(&mut self, command: Target, dt_s: f64, rig: &DriveModel) {
        let target_steer = command.steering.clamp(-rig.max_steer, rig.max_steer);
        let max_delta = STEERING_RATE_RAD_S * dt_s;
        self.steering_rad += (target_steer - self.steering_rad).clamp(-max_delta, max_delta);
        let speed = command.speed.clamp(-rig.speed, rig.speed);
        let ds = speed * dt_s;
        let yaw_delta = ds * self.steering_rad.tan() / rig.wheelbase;
        let middle_yaw = self.pose.yaw + yaw_delta * 0.5;
        self.pose.x += ds * middle_yaw.cos();
        self.pose.y += ds * middle_yaw.sin();
        self.pose.yaw = wrap_angle(self.pose.yaw + yaw_delta);
        self.distance_m += ds.abs();
        self.odometer_m += ds;
    }

    fn apply_disturbance(&mut self, lateral_m: f64, yaw_rad: f64) {
        self.pose.x -= self.pose.yaw.sin() * lateral_m;
        self.pose.y += self.pose.yaw.cos() * lateral_m;
        self.pose.yaw = wrap_angle(self.pose.yaw + yaw_rad);
    }

    fn odometry(&self, rig: &DriveModel) -> Odometry {
        Odometry {
            drive_ticks: (self.odometer_m / rig.metres_per_tick).round() as i32,
            steering_ticks: (self.steering_rad / rig.steering_rad_per_tick).round() as i32,
            healthy: true,
        }
    }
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

fn project_to_path(pose: Pose, path: &[Pixel]) -> (f64, f64) {
    let mut best_error = f64::INFINITY;
    let mut best_position = 0.0;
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
        if error < best_error {
            best_error = error;
            best_position = offset + t * length;
        }
        offset += length;
    }
    (best_position, best_error)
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
    fn simulation_completes_laps_with_bounded_commands_and_detections() {
        let course = course();
        let result = simulate(&course, initial_pose(), SimulationOptions::default()).unwrap();
        assert!(matches!(result.status, RunStatus::Completed));
        assert_eq!(result.metrics.requested_laps, 3);
        assert!(result.metrics.completed_laps >= 3.0);
        assert_eq!(result.disturbances.len(), 2);
        assert!(result.commands.iter().all(|frame| {
            frame.command.speed.abs() <= course.rig.speed
                && frame.command.steering.abs() <= course.rig.max_steer
        }));
        assert!(result
            .commands
            .iter()
            .any(|frame| frame.detection_pose.is_some()));
    }

    #[test]
    fn detections_correct_the_estimate_after_disturbances() {
        let course = course();
        let result = simulate(
            &course,
            initial_pose(),
            SimulationOptions { laps: 1, seed: 1 },
        )
        .unwrap();
        for disturbance in &result.disturbances {
            let corrected = result
                .commands
                .iter()
                .filter(|frame| frame.at_ms >= disturbance.at_ms && frame.detection_pose.is_some())
                // The filter blends successive observations over time.
                .nth(4)
                .expect("five detections within 500 ms of each disturbance");
            let estimated = corrected.estimated_pose.unwrap();
            let error = (estimated.x - corrected.actual_pose.x)
                .hypot(estimated.y - corrected.actual_pose.y);
            assert!(
                error < 0.025,
                "position error after five detections was {error}"
            );
        }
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
    fn steering_actuator_obeys_its_rate_limit() {
        let course = course();
        let mut cart = CartModel::new(Pose::default());
        cart.step(
            Target {
                speed: 0.0,
                steering: course.rig.max_steer,
            },
            STEP_MS / 1000.0,
            &course.rig,
        );
        let expected = STEERING_RATE_RAD_S * STEP_MS / 1000.0;
        assert!((cart.steering_rad - expected).abs() < 1e-12);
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
        assert!(svg.contains("disturbance"));
        assert!(svg.contains("Driving commands"));
        assert!(svg.ends_with("</svg>\n"));
    }
}
