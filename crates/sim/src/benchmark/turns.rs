use super::{budget, Footprint, Limits};
use crate::{
    physics::{actuation_for_target, Plant},
    wrap_angle, PhysicsConfig,
};
use kart_core::{control::Target, Pose, WorldPoint};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use steering_functions_dubins_rs::{Control, PathType, State, SteeringPath};

const GOAL_POSITION_M: f64 = 0.05;
const GOAL_YAW_RAD: f64 = 8.0 * std::f64::consts::PI / 180.0;
const STOP_SPEED_MPS: f64 = 0.001;
const SAMPLE_M: f64 = 0.025;
const MAX_ROUTES_PER_CLASS: usize = 12;
const SPEED_SCALES: [f64; 4] = [1.0, 0.75, 0.50, 0.32];

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TurnSuite {
    pub(super) footprint: Option<Footprint>,
    turns: Vec<TurnCase>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct TurnCase {
    name: String,
    entry: Pose,
    rejoin: Pose,
    /// A convex, counterclockwise, obstacle-free boundary.
    boundary: Vec<WorldPoint>,
    #[serde(default)]
    required_clearance_m: f64,
}

struct Area {
    edges: Vec<(WorldPoint, WorldPoint)>,
}

impl Area {
    fn new(vertices: &[WorldPoint]) -> Result<Self, &'static str> {
        if !(3..=32).contains(&vertices.len())
            || vertices
                .iter()
                .flatten()
                .any(|v| !(-100.0..=100.0).contains(v))
        {
            return Err("boundary needs 3–32 finite vertices within ±100 m");
        }
        let mut edges = Vec::new();
        for (&a, &b) in vertices.iter().zip(vertices.iter().cycle().skip(1)) {
            let dx = b[0] - a[0];
            let dy = b[1] - a[1];
            let length = dx.hypot(dy);
            if length < 0.001 {
                return Err("boundary edges must be at least 1 mm long");
            }
            let inward = [-dy / length, dx / length];
            let signed = |p: &WorldPoint| (p[0] - a[0]) * inward[0] + (p[1] - a[1]) * inward[1];
            if vertices.iter().any(|p| signed(p) < -1e-8)
                || vertices.iter().all(|p| signed(p) <= 1e-8)
            {
                return Err("boundary must be a convex polygon in counterclockwise order");
            }
            edges.push((a, inward));
        }
        if vertices
            .iter()
            .enumerate()
            .any(|(i, point)| vertices[..i].contains(point))
        {
            return Err("boundary vertices must be distinct");
        }
        Ok(Self { edges })
    }

    fn clearance(&self, body: Footprint, pose: Pose) -> f64 {
        let (sin, cos) = pose.yaw.sin_cos();
        body.corners()
            .into_iter()
            .map(|[x, y]| {
                let point = [pose.x + x * cos - y * sin, pose.y + x * sin + y * cos];
                self.edges
                    .iter()
                    .map(|(a, n)| (point[0] - a[0]) * n[0] + (point[1] - a[1]) * n[1])
                    .fold(f64::INFINITY, f64::min)
            })
            .fold(f64::INFINITY, f64::min)
    }
}

#[derive(Clone, Copy, Serialize)]
struct Segment {
    signed_length_m: f64,
    curvature_inv_m: f64,
}

#[derive(Clone, Copy)]
struct Sample {
    s: f64,
    pose: Pose,
}

struct Leg {
    direction: f64,
    first_curvature: f64,
    last_curvature: f64,
    samples: Vec<Sample>,
}

impl Leg {
    fn end(&self) -> Sample {
        *self.samples.last().expect("leg has at least one sample")
    }

    fn point_at(&self, station: f64) -> Pose {
        let end = self.end();
        if station >= end.s {
            return advance_pose(
                end.pose,
                self.direction * (station - end.s),
                self.last_curvature,
            );
        }
        let next = self
            .samples
            .partition_point(|sample| sample.s <= station)
            .max(1);
        let a = self.samples[next - 1];
        let b = self.samples[next];
        let t = (station - a.s) / (b.s - a.s);
        Pose {
            x: a.pose.x + (b.pose.x - a.pose.x) * t,
            y: a.pose.y + (b.pose.y - a.pose.y) * t,
            yaw: a.pose.yaw + wrap_angle(b.pose.yaw - a.pose.yaw) * t,
        }
    }

    fn project(&self, pose: Pose, previous: f64) -> f64 {
        let start = self
            .samples
            .partition_point(|sample| sample.s < previous - 0.08)
            .saturating_sub(1);
        let end = self
            .samples
            .partition_point(|sample| sample.s <= previous + 0.25)
            .saturating_add(1)
            .min(self.samples.len());
        let mut best = previous;
        let mut error = f64::INFINITY;
        for pair in self.samples[start..end].windows(2) {
            let (a, b) = (pair[0], pair[1]);
            let (dx, dy) = (b.pose.x - a.pose.x, b.pose.y - a.pose.y);
            let t = (((pose.x - a.pose.x) * dx + (pose.y - a.pose.y) * dy) / (dx * dx + dy * dy))
                .clamp(0.0, 1.0);
            let distance = (pose.x - a.pose.x - t * dx).hypot(pose.y - a.pose.y - t * dy);
            if distance < error {
                error = distance;
                best = a.s + (b.s - a.s) * t;
            }
        }
        best.max(previous)
    }
}

struct Route {
    segments: Vec<Segment>,
    legs: Vec<Leg>,
    distance_m: f64,
    min_clearance_m: f64,
}

impl Route {
    fn new(case: &TurnCase, area: &Area, body: Footprint, controls: &[Control]) -> Option<Self> {
        let segments: Vec<_> = controls
            .iter()
            .filter(|c| c.delta_s.abs() > 1e-7)
            .map(|c| Segment {
                signed_length_m: c.delta_s,
                curvature_inv_m: c.kappa,
            })
            .collect();
        let distance_m = segments
            .iter()
            .map(|s| s.signed_length_m.abs())
            .sum::<f64>();
        if !(0.001..=20.0).contains(&distance_m)
            || segments.iter().any(|s| !s.curvature_inv_m.is_finite())
        {
            return None;
        }
        let mut legs: Vec<Leg> = Vec::new();
        let mut pose = case.entry;
        let mut clearance = area.clearance(body, pose);
        for segment in &segments {
            let sign = segment.signed_length_m.signum();
            let curvature = segment.curvature_inv_m;
            if legs.last().is_none_or(|leg| leg.direction != sign) {
                legs.push(Leg {
                    direction: sign,
                    first_curvature: curvature,
                    last_curvature: curvature,
                    samples: vec![Sample { s: 0.0, pose }],
                });
            }
            let leg = legs.last_mut().expect("leg just selected");
            let start = leg.end();
            leg.last_curvature = curvature;
            let length = segment.signed_length_m.abs();
            let count = (length / SAMPLE_M).ceil() as usize;
            let mut last_clearance = area.clearance(body, pose);
            // Any point swept between samples moves at most this far from its
            // closest endpoint, including rotation of the footprint corners.
            let margin =
                length / (2.0 * count as f64) * (1.0 + body.corner_radius() * curvature.abs());
            for i in 1..=count {
                let offset = length * i as f64 / count as f64;
                pose = advance_pose(start.pose, offset * sign, curvature);
                let here = area.clearance(body, pose);
                clearance = clearance.min(here.min(last_clearance) - margin);
                if clearance < case.required_clearance_m {
                    return None;
                }
                last_clearance = here;
                leg.samples.push(Sample {
                    s: start.s + offset,
                    pose,
                });
            }
        }
        // Check the library's candidates against the same arc convention used
        // for plant evaluation, including reflection and reverse curvature.
        if position_error(pose, case.rejoin) > 1e-5 || yaw_error(pose, case.rejoin) > 1e-5 {
            return None;
        }
        Some(Self {
            segments,
            legs,
            distance_m,
            min_clearance_m: clearance,
        })
    }

    fn uses_reverse(&self) -> bool {
        self.legs.iter().any(|leg| leg.direction < 0.0)
    }
}

fn advance_pose(pose: Pose, signed_distance: f64, curvature: f64) -> Pose {
    let turn = signed_distance * curvature;
    let half_turn = turn / 2.0;
    let chord = if half_turn.abs() < 1e-8 {
        signed_distance
    } else {
        signed_distance * half_turn.sin() / half_turn
    };
    let (sin, cos) = (pose.yaw + half_turn).sin_cos();
    Pose {
        x: pose.x + chord * cos,
        y: pose.y + chord * sin,
        yaw: wrap_angle(pose.yaw + turn),
    }
}

fn position_error(a: Pose, b: Pose) -> f64 {
    (a.x - b.x).hypot(a.y - b.y)
}
fn yaw_error(a: Pose, b: Pose) -> f64 {
    wrap_angle(a.yaw - b.yaw).abs()
}

pub(super) fn compare(
    suite: &TurnSuite,
    physics: PhysicsConfig,
    body: Footprint,
) -> Result<Vec<Value>, String> {
    if !(1..=32).contains(&suite.turns.len()) {
        return Err("Provide 1–32 benchmark turns".into());
    }
    suite
        .turns
        .iter()
        .map(|case| {
            compare_turn(case, physics, body)
                .map_err(|error| format!("Turn {:?}: {error}", case.name))
        })
        .collect()
}

fn compare_turn(
    case: &TurnCase,
    physics: PhysicsConfig,
    body: Footprint,
) -> Result<Value, &'static str> {
    let area = Area::new(&case.boundary)?;
    for pose in [case.entry, case.rejoin] {
        if !(-100.0..=100.0).contains(&pose.x)
            || !(-100.0..=100.0).contains(&pose.y)
            || !pose.yaw.is_finite()
        {
            return Err("entry and rejoin must be finite poses within ±100 m");
        }
    }
    if !(0.0..=2.0).contains(&case.required_clearance_m) {
        return Err("required clearance must be between 0 and 2 m");
    }
    let start = state(case.entry);
    let goal = state(case.rejoin);
    let mut forward = Vec::new();
    let mut reverse = Vec::new();
    let mut counts = [0, 0];
    for radius_scale in [1.0, 1.08, 1.20, 1.40, 1.65, 2.0] {
        let curvature = 1.0 / (physics.minimum_radius_m() * radius_scale);
        for path_type in [PathType::Dubins, PathType::Rs] {
            let generator = SteeringPath::new(path_type, curvature, SAMPLE_M);
            for controls in generator.compute_all_control_sequences(&start, &goal) {
                let uses_reverse = controls.iter().any(|segment| segment.delta_s < -1e-7);
                // Dubins covers all-forward paths at each radius.
                if matches!(path_type, PathType::Rs) && !uses_reverse {
                    continue;
                }
                counts[usize::from(uses_reverse)] += 1;
                if let Some(route) = Route::new(case, &area, body, &controls) {
                    let routes = if route.uses_reverse() {
                        &mut reverse
                    } else {
                        &mut forward
                    };
                    if !routes.iter().any(|old: &Route| same_route(old, &route)) {
                        routes.push(route);
                    }
                }
            }
        }
    }
    let forward = evaluate(forward, counts[0], case, &area, body, physics);
    let reverse = evaluate(reverse, counts[1], case, &area, body, physics);
    let fastest = match (&forward.best, &reverse.best) {
        (Some(a), Some(b)) => Some(if a.elapsed_s <= b.elapsed_s {
            "forward_only"
        } else {
            "with_reverse"
        }),
        (Some(_), None) => Some("forward_only"),
        (None, Some(_)) => Some("with_reverse"),
        (None, None) => None,
    };
    Ok(json!({
        "turn": case,
        "position_tolerance_m": GOAL_POSITION_M,
        "heading_tolerance_deg": GOAL_YAW_RAD.to_degrees(),
        "stationary_speed_tolerance_mps": STOP_SPEED_MPS,
        "forward_only": forward,
        "with_reverse": reverse,
        "fastest": fastest,
    }))
}

fn state(pose: Pose) -> State {
    State {
        x: pose.x,
        y: pose.y,
        theta: wrap_angle(pose.yaw),
        ..State::default()
    }
}

fn same_route(a: &Route, b: &Route) -> bool {
    a.segments.len() == b.segments.len()
        && a.segments.iter().zip(&b.segments).all(|(a, b)| {
            (a.signed_length_m - b.signed_length_m).abs() < 1e-6
                && (a.curvature_inv_m - b.curvature_inv_m).abs() < 1e-6
        })
}

#[derive(Serialize)]
struct Comparison {
    generated_routes: usize,
    geometry_feasible_routes: usize,
    simulated_trials: usize,
    completed_trials: usize,
    clearance_failures: usize,
    stop_pose_misses: usize,
    timeouts: usize,
    best: Option<Trial>,
}

enum TrialFailure {
    Clearance,
    StopPose,
    Timeout,
}

fn evaluate(
    mut routes: Vec<Route>,
    generated: usize,
    case: &TurnCase,
    area: &Area,
    body: Footprint,
    physics: PhysicsConfig,
) -> Comparison {
    let shift_distance = physics.no_load_speed_mps()
        * (physics.simulation.command_delay_s + physics.steering.time_constant_s)
        * 2.0;
    let cost = |route: &Route| route.distance_m + shift_distance * (route.legs.len() - 1) as f64;
    routes.sort_by(|a, b| cost(a).total_cmp(&cost(b)));
    let mut result = Comparison {
        generated_routes: generated,
        geometry_feasible_routes: routes.len(),
        simulated_trials: 0,
        completed_trials: 0,
        clearance_failures: 0,
        stop_pose_misses: 0,
        timeouts: 0,
        best: None,
    };
    for route in routes.iter().take(MAX_ROUTES_PER_CLASS) {
        for scale in SPEED_SCALES {
            result.simulated_trials += 1;
            match rollout(route, case, area, body, physics, scale) {
                Ok(trial) => {
                    result.completed_trials += 1;
                    if result.best.as_ref().is_none_or(|best| {
                        trial.elapsed_s < best.elapsed_s
                            || (trial.elapsed_s == best.elapsed_s
                                && trial.min_footprint_clearance_m > best.min_footprint_clearance_m)
                    }) {
                        result.best = Some(trial);
                    }
                }
                Err(TrialFailure::Clearance) => result.clearance_failures += 1,
                Err(TrialFailure::StopPose) => result.stop_pose_misses += 1,
                Err(TrialFailure::Timeout) => result.timeouts += 1,
            }
        }
    }
    result
}

#[derive(Serialize)]
struct Trace {
    t_s: f64,
    pose: Pose,
    actual_speed_mps: f64,
    actual_steering_rad: f64,
    next_target_speed_mps: f64,
    next_target_steering_rad: f64,
}

#[derive(Serialize)]
struct Trial {
    elapsed_s: f64,
    distance_m: f64,
    geometric_length_m: f64,
    geometric_clearance_m: f64,
    min_footprint_clearance_m: f64,
    direction_changes: usize,
    speed_scale: f64,
    endpoint_position_error_m: f64,
    endpoint_heading_error_deg: f64,
    reverse_transition_speeds_mps: Vec<f64>,
    segments: Vec<Segment>,
    limits: Limits,
    trace: Vec<Trace>,
}

#[derive(Clone, Copy)]
enum Phase {
    Presteer,
    Driving,
    Braking,
}

fn rollout(
    route: &Route,
    case: &TurnCase,
    area: &Area,
    body: Footprint,
    physics: PhysicsConfig,
    scale: f64,
) -> Result<Trial, TrialFailure> {
    let mut plant = Plant::new(physics, case.entry);
    let timing = physics.simulation;
    let dt = timing.control_dt_s;
    let delay = timing.command_delay_s;
    let wheelbase = physics.vehicle.wheelbase_m;
    let max_steer = physics.steering.max_angle_rad;
    let max_speed = physics.no_load_speed_mps() * scale;
    let max_accel = (physics.vehicle.rolling_force_n() + physics.vehicle.rear_traction_limit_n())
        / physics.vehicle.mass_kg;
    let stop_decel =
        (physics.vehicle.rolling_force_n() / physics.vehicle.mass_kg).clamp(0.10, 0.50);
    let motion_margin = dt / 2.0 * (1.0 + body.corner_radius() / physics.minimum_radius_m());
    let mut last_clearance = area.clearance(body, case.entry);
    let mut min_clearance = last_clearance;
    let mut leg_index = 0;
    let mut station = 0.0;
    let mut phase = Phase::Presteer;
    let mut brake_steer = 0.0;
    let mut brake_since = 0.0;
    let mut transition_speeds = Vec::new();
    let mut trace = Vec::new();
    let mut limits = Limits::default();
    let trace_stride = (0.04 / dt).ceil() as usize;
    let tick_budget = budget(physics, 30.0);
    for tick in 0..=tick_budget {
        let now = tick as f64 * dt;
        let pose = plant.pose();
        let sample = plant.sample();
        let speed = sample.actual_speed_mps;
        let leg = &route.legs[leg_index];
        let end = leg.end();
        let mut target = Target {
            speed: 0.0,
            steering: Default::default(),
        };
        match phase {
            Phase::Presteer => {
                target.steering.0 = (wheelbase * leg.first_curvature).atan();
                if (sample.actual_steering_rad - target.steering.0).abs() <= 0.025 {
                    phase = Phase::Driving;
                }
            }
            Phase::Driving => {
                station = leg.project(pose, station);
                let remaining = end.s - station;
                if remaining <= 0.018 {
                    brake_since = now;
                    brake_steer = sample.actual_steering_rad;
                    target.steering.0 = brake_steer;
                    phase = Phase::Braking;
                } else {
                    let predicted = advance_pose(
                        pose,
                        speed * delay * 0.65,
                        sample.actual_steering_rad.tan() / wheelbase,
                    );
                    let aim = leg.point_at(station + 0.055 + speed.abs() * 0.20);
                    let (dx, dy) = (aim.x - predicted.x, aim.y - predicted.y);
                    let lateral = -dx * predicted.yaw.sin() + dy * predicted.yaw.cos();
                    let curvature = 2.0 * lateral / (dx * dx + dy * dy).max(1e-6);
                    target.steering.0 = (wheelbase * curvature).atan().clamp(-max_steer, max_steer);
                    let braking_room = (remaining - 0.015 - speed.abs() * (delay + 0.05)).max(0.0);
                    let approach = (2.0 * stop_decel * braking_room).sqrt().max(0.045);
                    target.speed = leg.direction * max_speed.min(approach);
                }
            }
            Phase::Braking => {
                target.steering.0 = brake_steer;
                if now - brake_since >= delay && speed.abs() <= STOP_SPEED_MPS {
                    let goal = if leg_index + 1 == route.legs.len() {
                        case.rejoin
                    } else {
                        end.pose
                    };
                    if position_error(pose, goal) > GOAL_POSITION_M
                        || yaw_error(pose, goal) > GOAL_YAW_RAD
                    {
                        return Err(TrialFailure::StopPose);
                    }
                    if leg_index + 1 == route.legs.len() {
                        trace.push(trace_point(
                            now,
                            pose,
                            speed,
                            sample.actual_steering_rad,
                            target,
                        ));
                        return Ok(Trial {
                            elapsed_s: now,
                            distance_m: plant.distance_m,
                            geometric_length_m: route.distance_m,
                            geometric_clearance_m: route.min_clearance_m,
                            min_footprint_clearance_m: min_clearance,
                            direction_changes: leg_index,
                            speed_scale: scale,
                            endpoint_position_error_m: position_error(pose, goal),
                            endpoint_heading_error_deg: yaw_error(pose, goal).to_degrees(),
                            reverse_transition_speeds_mps: transition_speeds,
                            segments: route.segments.clone(),
                            limits,
                            trace,
                        });
                    }
                    transition_speeds.push(speed);
                    leg_index += 1;
                    station = 0.0;
                    phase = Phase::Presteer;
                }
            }
        }
        if tick % trace_stride == 0 {
            trace.push(trace_point(
                now,
                pose,
                speed,
                sample.actual_steering_rad,
                target,
            ));
        }
        if tick == tick_budget {
            break;
        }
        plant.advance(actuation_for_target(physics, target, speed));
        let after = plant.sample();
        limits.observe(physics, after);
        let clearance = area.clearance(body, plant.pose());
        min_clearance = min_clearance
            .min(clearance.min(last_clearance) - motion_margin * (speed.abs() + max_accel * dt));
        if min_clearance < case.required_clearance_m || !clearance.is_finite() {
            return Err(TrialFailure::Clearance);
        }
        last_clearance = clearance;
    }
    Err(TrialFailure::Timeout)
}

fn trace_point(
    t_s: f64,
    pose: Pose,
    actual_speed_mps: f64,
    actual_steering_rad: f64,
    target: Target,
) -> Trace {
    Trace {
        t_s,
        pose,
        actual_speed_mps,
        actual_steering_rad,
        next_target_speed_mps: target.speed,
        next_target_steering_rad: target.steering.0,
    }
}
