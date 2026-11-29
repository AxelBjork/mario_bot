use kart_core::{
    buwizz::Feedback,
    control::{Target, Tracker, TrajectoryPlanner},
    Course, Pose,
};
use serde::{Deserialize, Serialize};
use std::{f64::consts::PI, fmt::Write as _};

const STEP_MS: f64 = 20.0;
const DETECTION_PERIOD_MS: f64 = 100.0;
const POSITION_NOISE_M: f64 = 0.005;
const YAW_NOISE_RAD: f64 = PI / 180.0;
const STEERING_RATE_RAD_S: f64 = 2.0;
const STALL_TICKS: usize = 250;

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
    pub step_ms: f64,
    pub detection_period_ms: f64,
    pub position_noise_std_m: f64,
    pub yaw_noise_std_rad: f64,
    pub disturbances: Vec<AppliedDisturbance>,
    pub metrics: SimulationMetrics,
    pub commands: Vec<CommandFrame>,
}

pub fn simulate(
    course: &Course,
    initial: PoseSeed,
    options: SimulationOptions,
) -> Result<SimulationResult, String> {
    course.validate().map_err(str::to_owned)?;
    if !initial.at_ms.is_finite() || initial.at_ms < 0.0 {
        return Err("Seed detection time must be finite and non-negative".into());
    }
    if ![initial.pose.x, initial.pose.y, initial.pose.yaw]
        .into_iter()
        .all(f64::is_finite)
    {
        return Err("Seed pose must contain finite coordinates and heading".into());
    }
    if !(1..=20).contains(&options.laps) {
        return Err("Choose between 1 and 20 laps".into());
    }

    let perimeter = path_length(&course.path);
    if !perimeter.is_finite() || perimeter <= 0.0 {
        return Err("Course path has no measurable length".into());
    }
    let target_distance = perimeter * f64::from(options.laps);
    let nominal_speed = course.rig.speed;
    let step_s = STEP_MS / 1000.0;
    let expected_ticks = (target_distance / nominal_speed / step_s).ceil() as usize;
    let max_ticks = expected_ticks.saturating_mul(2).max(STALL_TICKS + 1);
    let detector_step = (DETECTION_PERIOD_MS / STEP_MS).round() as usize;

    let mut cart = CartModel::new(initial.pose);
    let mut tracker = Tracker::default();
    let mut planner = TrajectoryPlanner::default();
    tracker.update(cart.feedback(course), initial.at_ms, 0, &course.rig);
    tracker.observe(initial.pose, initial.at_ms);
    let mut rng = NormalRng::new(options.seed);
    let mut commands = Vec::with_capacity(expected_ticks.min(100_000));
    let mut disturbances = Vec::with_capacity(2);
    let mut next_disturbance = 0;
    let disturbance_schedule = [
        (target_distance / 3.0, 0.035, 0.06),
        (target_distance * 2.0 / 3.0, -0.035, -0.06),
    ];
    let mut status = RunStatus::TimeLimit;
    let mut stalled_ticks = 0;
    let mut last_path_position = path_position(initial.pose, &course.path);
    let mut course_progress_m = 0.0;

    for tick in 0..max_ticks {
        if course_progress_m >= target_distance {
            status = RunStatus::Completed;
            break;
        }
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
            .map(|pose| planner.command(course, pose, tracker.velocity_mps(), at_ms))
            .unwrap_or(Target {
                speed: 0.0,
                steering: 0.0,
            });
        let cross_track_error_m = distance_to_path(cart.pose, &course.path);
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

        let path_position = path_position(cart.pose, &course.path);
        let mut progress_delta = path_position - last_path_position;
        if progress_delta > perimeter * 0.5 {
            progress_delta -= perimeter;
        } else if progress_delta < -perimeter * 0.5 {
            progress_delta += perimeter;
        }
        course_progress_m += progress_delta;
        last_path_position = path_position;

        let next_at_ms = at_ms + STEP_MS;
        tracker.update(cart.feedback(course), next_at_ms, 0, &course.rig);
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

pub fn render_svg(course: &Course, result: &SimulationResult) -> String {
    let map = SvgMap::new(course, result, 36.0, 78.0, 630.0, 550.0);
    let mut svg = String::new();
    writeln!(
        svg,
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="680" viewBox="0 0 1120 680" role="img" aria-labelledby="title desc">"#
    )
    .unwrap();
    writeln!(svg, "<title id=\"title\">Mario Bot cart simulation</title>").unwrap();
    writeln!(
        svg,
        "<desc id=\"desc\">Closed-loop cart path, pose detections, and driving commands.</desc>"
    )
    .unwrap();
    writeln!(
        svg,
        "<rect width=\"100%\" height=\"100%\" fill=\"#f7f9fc\"/>"
    )
    .unwrap();
    writeln!(
        svg,
        "<text x=\"36\" y=\"38\" class=\"title\">Cart loop simulation</text>"
    )
    .unwrap();
    writeln!(svg, "<text x=\"36\" y=\"59\" class=\"subtitle\">Status: {:?} · {:.2} / {} laps · {:.3} m RMS cross-track</text>", result.status, result.metrics.completed_laps, result.metrics.requested_laps, result.metrics.cross_track_rmse_m).unwrap();
    writeln!(svg, "<style>text{{font:13px system-ui,sans-serif;fill:#344054}}.title{{font-size:22px;font-weight:650;fill:#101828}}.subtitle{{font-size:13px;fill:#667085}}.axis{{stroke:#98a2b3;stroke-width:1}}.grid{{stroke:#e4e7ec;stroke-width:1}}.legend{{font-size:12px}}</style>").unwrap();

    // Track map and closed-loop trails.
    let track_d = map.closed_path(&course.path);
    writeln!(svg, "<rect x=\"36\" y=\"78\" width=\"630\" height=\"550\" rx=\"8\" fill=\"#fff\" stroke=\"#d0d5dd\"/>").unwrap();
    writeln!(svg, "<path d=\"{track_d}\" fill=\"none\" stroke=\"#e4e7ec\" stroke-width=\"{:.1}\" stroke-linejoin=\"round\"/>", (course.lane_width * map.scale).max(2.0)).unwrap();
    writeln!(svg, "<path d=\"{track_d}\" fill=\"none\" stroke=\"#98a2b3\" stroke-width=\"1.5\" stroke-dasharray=\"5 5\" stroke-linejoin=\"round\"/>").unwrap();
    let actual = map.polyline(result.commands.iter().map(|frame| frame.actual_pose));
    writeln!(svg, "<polyline points=\"{actual}\" fill=\"none\" stroke=\"#175cd3\" stroke-width=\"2.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>").unwrap();
    let estimated = map.polyline(
        result
            .commands
            .iter()
            .filter_map(|frame| frame.estimated_pose),
    );
    writeln!(svg, "<polyline points=\"{estimated}\" fill=\"none\" stroke=\"#f79009\" stroke-width=\"1.6\" stroke-dasharray=\"5 4\" stroke-linejoin=\"round\"/>").unwrap();
    for frame in result
        .commands
        .iter()
        .filter(|frame| frame.detection_pose.is_some())
    {
        let pose = frame.detection_pose.unwrap();
        let (x, y) = map.point(pose.x, pose.y);
        writeln!(svg, "<circle cx=\"{x:.1}\" cy=\"{y:.1}\" r=\"3.3\" fill=\"#12b76a\" stroke=\"white\" stroke-width=\"1\"/>").unwrap();
    }
    for disturbance in &result.disturbances {
        let (x, y) = map.point(disturbance.actual_pose.x, disturbance.actual_pose.y);
        writeln!(
            svg,
            "<path d=\"M {:.1} {:.1} l 8 8 m 0 -8 l -8 8\" stroke=\"#d92d20\" stroke-width=\"2\"/>",
            x - 4.0,
            y - 4.0
        )
        .unwrap();
    }
    if let Some(first) = result.commands.first() {
        let (x, y) = map.point(first.actual_pose.x, first.actual_pose.y);
        writeln!(svg, "<circle cx=\"{x:.1}\" cy=\"{y:.1}\" r=\"6\" fill=\"#175cd3\" stroke=\"white\" stroke-width=\"2\"/>").unwrap();
    }
    let legend_y = 652.0;
    for (color, label, dash, x) in [
        ("#98a2b3", "track", "5 5", 48.0),
        ("#175cd3", "actual", "", 170.0),
        ("#f79009", "estimate", "5 4", 270.0),
        ("#12b76a", "detections", "", 375.0),
        ("#d92d20", "disturbance", "", 490.0),
    ] {
        if label == "detections" {
            writeln!(
                svg,
                "<circle cx=\"{x:.1}\" cy=\"{legend_y:.1}\" r=\"3.3\" fill=\"{color}\"/>"
            )
            .unwrap();
        } else if label == "disturbance" {
            writeln!(svg, "<path d=\"M {:.1} {:.1} l 8 8 m 0 -8 l -8 8\" stroke=\"{color}\" stroke-width=\"2\"/>", x - 4.0, legend_y - 4.0).unwrap();
        } else {
            writeln!(svg, "<line x1=\"{x:.1}\" y1=\"{legend_y:.1}\" x2=\"{:.1}\" y2=\"{legend_y:.1}\" stroke=\"{color}\" stroke-width=\"2.5\" stroke-dasharray=\"{dash}\"/>", x + 24.0).unwrap();
        }
        writeln!(
            svg,
            "<text x=\"{:.1}\" y=\"{:.1}\" class=\"legend\">{label}</text>",
            x + 30.0,
            legend_y + 4.0
        )
        .unwrap();
    }

    // Command channels over simulation time.
    writeln!(svg, "<rect x=\"690\" y=\"78\" width=\"394\" height=\"550\" rx=\"8\" fill=\"#fff\" stroke=\"#d0d5dd\"/>").unwrap();
    writeln!(svg, "<text x=\"714\" y=\"108\" class=\"title\" style=\"font-size:16px\">Driving commands</text>").unwrap();
    render_chart(
        &mut svg,
        result,
        714.0,
        132.0,
        346.0,
        190.0,
        false,
        course.rig.speed,
        course.rig.max_steer,
    );
    render_chart(
        &mut svg,
        result,
        714.0,
        380.0,
        346.0,
        190.0,
        true,
        course.rig.speed,
        course.rig.max_steer,
    );
    writeln!(svg, "<text x=\"714\" y=\"602\" class=\"subtitle\">Green: detections · red: disturbances · orange dashed: estimated pose.</text>").unwrap();
    writeln!(svg, "</svg>").unwrap();
    svg
}

fn render_chart(
    svg: &mut String,
    result: &SimulationResult,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
    steering: bool,
    max_speed: f64,
    max_steer: f64,
) {
    let (label, color) = if steering {
        ("Steering (rad)", "#7f56d9")
    } else {
        ("Speed (m/s)", "#175cd3")
    };
    writeln!(
        svg,
        "<text x=\"{x:.1}\" y=\"{:.1}\" class=\"legend\">{label}</text>",
        y + 15.0
    )
    .unwrap();
    let left = x + 42.0;
    let top = y + 24.0;
    let plot_w = width - 52.0;
    let plot_h = height - 55.0;
    for fraction in 0..=4 {
        let grid_y = top + plot_h * fraction as f64 / 4.0;
        writeln!(svg, "<line x1=\"{left:.1}\" y1=\"{grid_y:.1}\" x2=\"{:.1}\" y2=\"{grid_y:.1}\" class=\"grid\"/>", left + plot_w).unwrap();
    }
    writeln!(
        svg,
        "<line x1=\"{left:.1}\" y1=\"{top:.1}\" x2=\"{left:.1}\" y2=\"{:.1}\" class=\"axis\"/>",
        top + plot_h
    )
    .unwrap();
    writeln!(
        svg,
        "<line x1=\"{left:.1}\" y1=\"{:.1}\" x2=\"{:.1}\" y2=\"{:.1}\" class=\"axis\"/>",
        top + plot_h,
        left + plot_w,
        top + plot_h
    )
    .unwrap();
    let start = result.commands.first().map_or(0.0, |frame| frame.at_ms);
    let end = result
        .commands
        .last()
        .map_or(start + 1.0, |frame| frame.at_ms);
    let time_span = (end - start).max(1.0);
    let mut points = String::new();
    for frame in &result.commands {
        let px = left + (frame.at_ms - start) / time_span * plot_w;
        let value = if steering {
            frame.command.steering
        } else {
            frame.command.speed
        };
        let range = if steering { max_steer } else { max_speed };
        let py = if steering {
            top + (1.0 - (value / range).clamp(-1.0, 1.0) * 0.5 - 0.5) * plot_h
        } else {
            top + (1.0 - (value / range).clamp(-1.0, 1.0) * 0.5 - 0.5) * plot_h
        };
        write!(points, "{px:.1},{py:.1} ").unwrap();
    }
    writeln!(svg, "<polyline points=\"{points}\" fill=\"none\" stroke=\"{color}\" stroke-width=\"2\" stroke-linejoin=\"round\"/>").unwrap();
    writeln!(
        svg,
        "<text x=\"{left:.1}\" y=\"{:.1}\" class=\"subtitle\">0 s</text>",
        top + plot_h + 20.0
    )
    .unwrap();
    writeln!(
        svg,
        "<text x=\"{:.1}\" y=\"{:.1}\" text-anchor=\"end\" class=\"subtitle\">{:.1} s</text>",
        left + plot_w,
        top + plot_h + 20.0,
        time_span / 1000.0
    )
    .unwrap();
    if steering {
        writeln!(svg, "<text x=\"{:.1}\" y=\"{:.1}\" class=\"subtitle\">+{max_steer:.2}</text><text x=\"{:.1}\" y=\"{:.1}\" class=\"subtitle\">−{max_steer:.2}</text>", x, top + 5.0, x, top + plot_h).unwrap();
    } else {
        writeln!(svg, "<text x=\"{x:.1}\" y=\"{:.1}\" class=\"subtitle\">+{max_speed:.2}</text><text x=\"{x:.1}\" y=\"{:.1}\" class=\"subtitle\">−{max_speed:.2}</text>", top + 5.0, top + plot_h).unwrap();
    }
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

    fn step(&mut self, command: Target, dt_s: f64, rig: &kart_core::Rig) {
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

    fn feedback(&self, course: &Course) -> Feedback {
        let drive = (self.odometer_m / course.rig.metres_per_tick).round() as i32;
        let steering = (self.steering_rad / course.rig.steering_rad_per_tick).round() as i32;
        Feedback {
            drive,
            steering,
            drive_type: 1,
            steer_type: 1,
            healthy: true,
            volts: 9.0,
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

fn path_length(path: &[[f64; 2]]) -> f64 {
    (0..path.len())
        .map(|i| {
            let a = path[i];
            let b = path[(i + 1) % path.len()];
            (b[0] - a[0]).hypot(b[1] - a[1])
        })
        .sum()
}

fn path_position(pose: Pose, path: &[[f64; 2]]) -> f64 {
    let mut best_error = f64::INFINITY;
    let mut best_position = 0.0;
    let mut offset = 0.0;
    for i in 0..path.len() {
        let a = path[i];
        let b = path[(i + 1) % path.len()];
        let dx = b[0] - a[0];
        let dy = b[1] - a[1];
        let length = dx.hypot(dy);
        let t = (((pose.x - a[0]) * dx + (pose.y - a[1]) * dy) / (length * length)).clamp(0.0, 1.0);
        let error = (pose.x - a[0] - t * dx).hypot(pose.y - a[1] - t * dy);
        if error < best_error {
            best_error = error;
            best_position = offset + t * length;
        }
        offset += length;
    }
    best_position
}

fn distance_to_path(pose: Pose, path: &[[f64; 2]]) -> f64 {
    path.iter()
        .enumerate()
        .map(|(i, a)| {
            let b = path[(i + 1) % path.len()];
            let dx = b[0] - a[0];
            let dy = b[1] - a[1];
            let length_squared = dx * dx + dy * dy;
            let t =
                (((pose.x - a[0]) * dx + (pose.y - a[1]) * dy) / length_squared).clamp(0.0, 1.0);
            (pose.x - a[0] - t * dx).hypot(pose.y - a[1] - t * dy)
        })
        .fold(f64::INFINITY, f64::min)
}

struct SvgMap {
    min_x: f64,
    min_y: f64,
    scale: f64,
    x: f64,
    y: f64,
    height: f64,
}

impl SvgMap {
    fn new(
        course: &Course,
        result: &SimulationResult,
        x: f64,
        y: f64,
        width: f64,
        height: f64,
    ) -> Self {
        let pad = course.lane_width * 0.5 + 0.08;
        let mut min_x = course
            .path
            .iter()
            .map(|p| p[0])
            .fold(f64::INFINITY, f64::min)
            - pad;
        let mut max_x = course
            .path
            .iter()
            .map(|p| p[0])
            .fold(f64::NEG_INFINITY, f64::max)
            + pad;
        let mut min_y = course
            .path
            .iter()
            .map(|p| p[1])
            .fold(f64::INFINITY, f64::min)
            - pad;
        let mut max_y = course
            .path
            .iter()
            .map(|p| p[1])
            .fold(f64::NEG_INFINITY, f64::max)
            + pad;
        for frame in &result.commands {
            min_x = min_x.min(frame.actual_pose.x);
            max_x = max_x.max(frame.actual_pose.x);
            min_y = min_y.min(frame.actual_pose.y);
            max_y = max_y.max(frame.actual_pose.y);
        }
        let scale = (width / (max_x - min_x)).min(height / (max_y - min_y));
        let extent_x = (max_x - min_x) * scale;
        let extent_y = (max_y - min_y) * scale;
        Self {
            min_x,
            min_y,
            scale,
            x: x + (width - extent_x) * 0.5,
            y: y + (height - extent_y) * 0.5,
            height: max_y - min_y,
        }
    }

    fn point(&self, x: f64, y: f64) -> (f64, f64) {
        (
            self.x + (x - self.min_x) * self.scale,
            self.y + (self.height - (y - self.min_y)) * self.scale,
        )
    }

    fn polyline(&self, poses: impl Iterator<Item = Pose>) -> String {
        let mut points = String::new();
        for pose in poses {
            let (x, y) = self.point(pose.x, pose.y);
            write!(points, "{x:.1},{y:.1} ").unwrap();
        }
        points
    }

    fn closed_path(&self, path: &[[f64; 2]]) -> String {
        let mut d = String::new();
        for (i, point) in path.iter().enumerate() {
            let (x, y) = self.point(point[0], point[1]);
            if i == 0 {
                write!(d, "M {x:.1} {y:.1}").unwrap();
            } else {
                write!(d, " L {x:.1} {y:.1}").unwrap();
            }
        }
        d.push_str(" Z");
        d
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::TAU;

    fn course() -> Course {
        let path: Vec<[f64; 2]> = (0..32)
            .map(|i| {
                let angle = TAU * i as f64 / 32.0;
                [0.7 * angle.cos(), 0.45 * angle.sin()]
            })
            .collect();
        serde_json::from_value(serde_json::json!({
            "camera": {"width":640,"height":480,"fx":500.0,"fy":500.0,"cx":320.0,"cy":240.0,"distortion":[0.0,0.0,0.0,0.0,0.0]},
            "floor": {"tag_size":0.045,"tags":{"1":{"x":0.0,"y":0.0,"yaw":0.0}}},
            "rig": {"markers":{"100":[[-0.03,0.03,0.06],[0.03,0.03,0.06],[0.03,-0.03,0.06],[-0.03,-0.03,0.06]]},"wheelbase":0.16,"kart_width":0.14,"metres_per_tick":0.0005,"steering_rad_per_tick":0.001,"speed_ref_per_mps":1.0,"speed":0.15,"max_steer":0.55,"lookahead":0.20,"max_blind_distance":0.20},
            "path":path,
            "lane_width":0.42
        }))
        .unwrap()
    }

    fn initial_pose() -> PoseSeed {
        PoseSeed {
            at_ms: 0.0,
            pose: Pose {
                x: 0.7,
                y: 0.0,
                yaw: PI / 2.0,
            },
        }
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
            frame.command.speed >= 0.0
                && frame.command.speed <= course.rig.speed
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
                .find(|frame| frame.at_ms >= disturbance.at_ms && frame.detection_pose.is_some())
                .expect("periodic detection follows each injected disturbance");
            let estimated = corrected.estimated_pose.unwrap();
            let error = (estimated.x - corrected.actual_pose.x)
                .hypot(estimated.y - corrected.actual_pose.y);
            assert!(error < 0.025, "post-detection position error was {error}");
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
