use crate::{
    progress::project_to_path, PhysicsConfig, PoseSeed, SimulationCourse, MAX_MAP_COORDINATE_M,
};
use std::f64::consts::PI;

const STALL_DURATION_S: f64 = 5.0;
const MAX_TICKS: usize = 30_000;
const MAX_TICK_SEGMENTS: usize = 2_000_000;
const MAX_PHYSICS_STEPS: usize = 600_000;
pub(super) struct RunLimits {
    pub(super) segments: Vec<kart_core::TrackSegment>,
    pub(super) physics: PhysicsConfig,
    pub(super) perimeter: f64,
    pub(super) initial_station: f64,
    pub(super) initial_error: f64,
    pub(super) target_distance: f64,
    pub(super) step_ms: f64,
    pub(super) expected_ticks: usize,
    pub(super) tick_budget: usize,
    pub(super) stall_ticks: usize,
    pub(super) follow_tick_budget: usize,
}

pub(super) fn run_limits(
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
    let segments: Vec<_> = kart_core::closed_segments(&course.path).collect();
    let (initial_position, initial_error) = project_to_path(initial.pose, &segments, None);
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
    let follow_tick_budget = budget_ticks
        .max(expected_ticks)
        .saturating_mul(3)
        .max(stall_ticks)
        .min(tick_budget);
    Ok(RunLimits {
        segments,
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
