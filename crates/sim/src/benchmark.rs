//! Offline chassis and corner comparison with a common simulated plant.
mod turns;

use crate::{
    physics::{Actuation, Plant, PwmDuty, SteeringFraction},
    simulate, NeutralMode, PhysicsConfig, PlantSample, PoseSeed, SimulationCourse,
    SimulationOptions,
};
use kart_core::Pose;
use serde::Serialize;
use serde_json::{json, Value};

pub use turns::TurnSuite;

pub fn benchmark(
    physics: PhysicsConfig,
    course: &SimulationCourse,
    start: PoseSeed,
    suite: TurnSuite,
) -> Result<Value, String> {
    physics.validate()?;
    let body = suite.footprint.unwrap_or(Footprint {
        width_m: course.rig.kart_width,
        rear_overhang_m: 0.09,
        front_extent_m: physics.vehicle.wheelbase_m + 0.085,
    });
    body.validate()?;
    let vehicle = physics.vehicle;
    if body.width_m < vehicle.front_track_m.max(vehicle.rear_track_m)
        || body.front_extent_m < vehicle.wheelbase_m + vehicle.front_wheel_radius_m
        || body.rear_overhang_m < vehicle.rear_wheel_radius_m
    {
        return Err("The footprint must cover both axles and the rolling radii".into());
    }
    let turns = turns::compare(&suite, physics, body)?;

    let mut baseline = course.clone();
    baseline.physics = Some(physics);
    baseline.rig.wheelbase = physics.vehicle.wheelbase_m;
    baseline.rig.max_steer = physics.steering.max_angle_rad;
    baseline.rig.kart_width = body.width_m;
    let planner_lap = match simulate(&baseline, start, SimulationOptions { laps: 1, seed: 1 }) {
        Ok(lap) => {
            let mut limits = Limits::default();
            for frame in &lap.commands {
                limits.observe(physics, frame.plant);
            }
            limits.observe(physics, lap.final_state);
            json!({
                "status": lap.status,
                "elapsed_s": lap.elapsed_ms / 1000.0,
                "planner_speed_mps": baseline.rig.speed,
                "planner_corner_accel_mps2": baseline.rig.corner_accel_mps2,
                "metrics": lap.metrics,
                "limits": limits,
            })
        }
        Err(error) => json!({ "status": "unavailable", "reason": error }),
    };

    let radius = physics.minimum_radius_m();
    let sweeps = body.corners().map(|[x, y]| x.hypot(y - radius));
    let forward_coast = straight(physics, 1.0, NeutralMode::Coast);
    let forward_brake = straight(physics, 1.0, NeutralMode::ActiveBrake);
    let forward = match physics.drive.neutral_mode {
        NeutralMode::Coast => &forward_coast,
        NeutralMode::ActiveBrake => &forward_brake,
    };
    Ok(json!({
        "physics": physics,
        "footprint": body,
        "evidence": "simulation",
        "plant": {
            "no_load_speed_mps": physics.no_load_speed_mps(),
            "rear_traction_limit_n": physics.vehicle.rear_traction_limit_n(),
            "minimum_rear_axle_radius_m": radius,
            "full_lock_outer_swept_diameter_m": 2.0 * sweeps.into_iter().fold(0.0, f64::max),
            "full_lock_inner_swept_diameter_m": 2.0 * (radius - body.width_m / 2.0).max(0.0),
            "full_pwm_forward": forward,
            "full_pwm_reverse": straight(physics, -1.0, physics.drive.neutral_mode),
            "full_pwm_forward_then_coast": forward_coast,
            "full_pwm_forward_then_brake": forward_brake,
            "curved_braking": curved_braking(physics),
            "steering_left": steering_step(physics, 1.0),
            "steering_right": steering_step(physics, -1.0),
            "full_lock_forward_left": full_lock(physics, 1.0),
            "full_lock_forward_right": full_lock(physics, -1.0),
        },
        "planner_lap": planner_lap,
        "turns": turns,
        "assumptions": [
            "The plant uses constant supply voltage, static rear traction, and kinematic lateral motion.",
            "Turn results rank a finite set of paths and speed schedules. The normal lap planner is a separate baseline.",
        ],
    }))
}

#[derive(Clone, Copy, Serialize, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Footprint {
    width_m: f64,
    rear_overhang_m: f64,
    front_extent_m: f64,
}

impl Footprint {
    fn validate(self) -> Result<(), String> {
        if [self.width_m, self.front_extent_m]
            .into_iter()
            .all(|v| (0.01..=5.0).contains(&v))
            && (0.0..=5.0).contains(&self.rear_overhang_m)
        {
            Ok(())
        } else {
            Err(
                "Use positive footprint width and front extent, and a nonnegative rear overhang"
                    .into(),
            )
        }
    }

    fn corners(self) -> [[f64; 2]; 4] {
        let h = self.width_m / 2.0;
        let r = -self.rear_overhang_m;
        let f = self.front_extent_m;
        [[r, -h], [r, h], [f, -h], [f, h]]
    }

    fn corner_radius(self) -> f64 {
        self.front_extent_m
            .max(self.rear_overhang_m)
            .hypot(self.width_m / 2.0)
    }
}

#[derive(Clone, Copy, Default, Serialize)]
struct Limits {
    peak_speed_mps: f64,
    peak_current_a_per_motor: f64,
    peak_lateral_g: f64,
    peak_pwm: f64,
    peak_steering_rad: f64,
    pwm_limit_ticks: usize,
    steering_limit_ticks: usize,
    current_limit_ticks: usize,
    rear_traction_limit_ticks: usize,
}

impl Limits {
    fn observe(&mut self, physics: PhysicsConfig, sample: PlantSample) {
        let speed = sample.actual_speed_mps.abs();
        let pwm = sample.left_pwm.abs().max(sample.right_pwm.abs());
        let steer = sample.actual_steering_rad.abs();
        let current = sample
            .left_current_a
            .abs()
            .max(sample.right_current_a.abs());
        let drive_force = (sample.left_torque_nm + sample.right_torque_nm).abs()
            / physics.vehicle.rear_wheel_radius_m;
        self.peak_speed_mps = self.peak_speed_mps.max(speed);
        self.peak_current_a_per_motor = self.peak_current_a_per_motor.max(current);
        self.peak_lateral_g = self.peak_lateral_g.max(sample.lateral_accel_g.abs());
        self.peak_pwm = self.peak_pwm.max(pwm);
        self.peak_steering_rad = self.peak_steering_rad.max(steer);
        self.pwm_limit_ticks += usize::from(pwm >= 0.99 * physics.drive.max_pwm);
        self.steering_limit_ticks += usize::from(steer >= 0.99 * physics.steering.max_angle_rad);
        self.current_limit_ticks += usize::from(current >= 0.99 * physics.drive.current_limit_a);
        self.rear_traction_limit_ticks +=
            usize::from(drive_force >= 0.99 * physics.vehicle.rear_traction_limit_n());
    }
}

fn budget(physics: PhysicsConfig, seconds: f64) -> usize {
    let timing = physics.simulation;
    let substeps = (timing.control_dt_s / timing.physics_dt_s).round() as usize;
    ((seconds / timing.control_dt_s).ceil() as usize).min(100_000 / substeps)
}

fn straight(physics: PhysicsConfig, direction: f64, neutral_mode: NeutralMode) -> Value {
    let mut plant = Plant::new(physics, Pose::default());
    let mut limits = Limits::default();
    let dt = physics.simulation.control_dt_s;
    let drive_ticks = budget(physics, 8.0);
    let mut speeds = Vec::with_capacity(drive_ticks);
    let mut time_to_1m = None;
    for tick in 1..=drive_ticks {
        plant.advance(Actuation {
            pwm: PwmDuty::new(direction * physics.drive.max_pwm),
            steering: SteeringFraction::new(0.0),
            neutral_mode,
        });
        let sample = plant.sample();
        speeds.push(sample.actual_speed_mps.abs());
        limits.observe(physics, sample);
        if plant.distance_m >= 1.0 && time_to_1m.is_none() {
            time_to_1m = Some(tick as f64 * dt);
        }
    }
    let speed = plant.sample().actual_speed_mps.abs();
    let distance = plant.distance_m;
    let mut stop_time = None;
    for tick in 1..=budget(physics, 10.0) {
        plant.advance(Actuation {
            pwm: PwmDuty::new(0.0),
            steering: SteeringFraction::new(0.0),
            neutral_mode,
        });
        if plant.sample().actual_speed_mps.abs() <= 0.001
            && tick as f64 * dt >= physics.simulation.command_delay_s
        {
            stop_time = Some(tick as f64 * dt);
            break;
        }
    }
    let near_steady = speeds
        .get(drive_ticks.saturating_sub((1.0 / dt).ceil() as usize))
        .is_some_and(|earlier| speed > 0.0 && (speed - earlier).abs() <= 0.01 * speed);
    let time_to_90 = if near_steady {
        speeds
            .iter()
            .position(|v| *v >= 0.90 * speed)
            .map(|i| (i + 1) as f64 * dt)
    } else {
        None
    };
    json!({
        "drive_duration_s": drive_ticks as f64 * dt,
        "speed_at_release_mps": speed,
        "steady_speed_mps": near_steady.then_some(speed),
        "time_to_90_percent_of_steady_speed_s": time_to_90,
        "time_to_1m_s": time_to_1m,
        "stop_mode": neutral_mode,
        "stop_time_from_command_s": stop_time,
        "stop_distance_m": stop_time.map(|_| plant.distance_m - distance),
        "limits_during_drive": limits,
    })
}

fn curved_braking(physics: PhysicsConfig) -> Value {
    let dt = physics.simulation.control_dt_s;
    let steering = 0.5;
    let mut entry = Plant::new(physics, Pose::default());
    for _ in 0..budget(physics, 8.0) {
        entry.advance(Actuation {
            pwm: PwmDuty::new(physics.drive.max_pwm),
            steering: SteeringFraction::new(steering),
            neutral_mode: NeutralMode::Coast,
        });
    }
    let entry_sample = entry.sample();
    let target_speed_mps = entry_sample.actual_speed_mps * 0.5;
    let trial = |pwm, neutral_mode| {
        let mut plant = entry.clone();
        let mut time_to_target_s = None;
        let mut peak_deceleration_g: f64 = 0.0;
        let mut peak_motor_current_a: f64 = 0.0;
        for tick in 1..=budget(physics, 10.0) {
            plant.advance(Actuation {
                pwm: PwmDuty::new(pwm),
                steering: SteeringFraction::new(steering),
                neutral_mode,
            });
            let sample = plant.sample();
            peak_deceleration_g = peak_deceleration_g.max(-sample.longitudinal_accel_g);
            peak_motor_current_a = peak_motor_current_a
                .max(sample.left_current_a.abs())
                .max(sample.right_current_a.abs());
            if sample.actual_speed_mps <= target_speed_mps {
                time_to_target_s = Some(tick as f64 * dt);
                break;
            }
        }
        json!({
            "requested_pwm": pwm,
            "time_to_target_s": time_to_target_s,
            "distance_to_target_m": time_to_target_s.map(|_| plant.distance_m - entry.distance_m),
            "peak_deceleration_g": peak_deceleration_g,
            "peak_motor_current_a": peak_motor_current_a,
        })
    };
    json!({
        "entry_speed_mps": entry_sample.actual_speed_mps,
        "entry_lateral_g": entry_sample.lateral_accel_g,
        "target_speed_mps": target_speed_mps,
        "steering_fraction": steering,
        "coast": trial(0.0, NeutralMode::Coast),
        "active_brake": trial(0.0, NeutralMode::ActiveBrake),
        "opposing_pwm": trial(-physics.drive.max_pwm, NeutralMode::Coast),
    })
}

fn steering_step(physics: PhysicsConfig, direction: f64) -> Value {
    let mut plant = Plant::new(physics, Pose::default());
    let dt = physics.simulation.control_dt_s;
    let mut time_to_90 = None;
    let mut time_to_98 = None;
    let target = direction * physics.steering.max_angle_rad;
    for tick in 1..=budget(physics, 5.0) {
        plant.advance(Actuation {
            pwm: PwmDuty::new(0.0),
            steering: SteeringFraction::new(direction),
            neutral_mode: physics.drive.neutral_mode,
        });
        let fraction = plant.sample().actual_steering_rad / target;
        if fraction >= 0.90 && time_to_90.is_none() {
            time_to_90 = Some(tick as f64 * dt);
        }
        if fraction >= 0.98 {
            time_to_98 = Some(tick as f64 * dt);
            break;
        }
    }
    json!({
        "target_deg": target.to_degrees(),
        "last_angle_deg": plant.sample().actual_steering_rad.to_degrees(),
        "time_to_90_percent_s": time_to_90,
        "time_to_98_percent_s": time_to_98,
    })
}

fn full_lock(physics: PhysicsConfig, direction: f64) -> Value {
    let mut plant = Plant::new(physics, Pose::default());
    let dt = physics.simulation.control_dt_s;
    let neutral_mode = physics.drive.neutral_mode;
    let mut steering_ready_s = None;
    for tick in 1..=budget(physics, 5.0) {
        plant.advance(Actuation {
            pwm: PwmDuty::new(0.0),
            steering: SteeringFraction::new(direction),
            neutral_mode,
        });
        if plant.sample().actual_steering_rad * direction >= 0.98 * physics.steering.max_angle_rad {
            steering_ready_s = Some(tick as f64 * dt);
            break;
        }
    }

    let mut limits = Limits::default();
    let mut previous_yaw = plant.pose().yaw;
    let mut turned_rad = 0.0;
    let mut full_circle_s = None;
    let mut drive_duration_s = 0.0;
    // Keep the command open loop, including profiles that cannot reach 98%
    // of their nominal angle under the configured backlash.
    for tick in 1..=budget(physics, 25.0) {
        plant.advance(Actuation {
            pwm: PwmDuty::new(physics.drive.max_pwm),
            steering: SteeringFraction::new(direction),
            neutral_mode,
        });
        let yaw = plant.pose().yaw;
        turned_rad += direction * crate::wrap_angle(yaw - previous_yaw);
        previous_yaw = yaw;
        limits.observe(physics, plant.sample());
        drive_duration_s = tick as f64 * dt;
        if turned_rad >= std::f64::consts::TAU {
            full_circle_s = Some(drive_duration_s);
            break;
        }
    }
    json!({
        "stationary_presteer_to_98_percent_s": steering_ready_s,
        "drive_duration_s": drive_duration_s,
        "full_circle_time_from_drive_command_s": full_circle_s,
        "travelled_distance_m": plant.distance_m,
        "heading_travel_deg": turned_rad.to_degrees(),
        "limits_during_drive": limits,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn benchmark_distinguishes_forward_and_reversing_turns() {
        let course =
            serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap();
        let pose = serde_json::from_str(include_str!("../../../examples/demo-pose.json")).unwrap();
        let suite =
            serde_json::from_str(include_str!("../../../examples/benchmark-turns.json")).unwrap();
        let physics = PhysicsConfig::default();
        let report = benchmark(physics, &course, pose, suite).unwrap();
        let plant = &report["plant"];
        assert_eq!(
            plant["full_pwm_forward"]["limits_during_drive"]["peak_pwm"],
            physics.drive.max_pwm
        );
        assert!(
            plant["full_pwm_forward_then_coast"]["stop_distance_m"]
                .as_f64()
                .unwrap()
                > plant["full_pwm_forward_then_brake"]["stop_distance_m"]
                    .as_f64()
                    .unwrap()
        );
        assert!(
            plant["full_lock_forward_left"]["full_circle_time_from_drive_command_s"].is_number()
        );
        let braking = &plant["curved_braking"];
        assert!(braking["entry_lateral_g"].as_f64().unwrap() > 0.0);
        for mode in ["coast", "active_brake", "opposing_pwm"] {
            let trial = &braking[mode];
            assert!(
                trial["time_to_target_s"].as_f64().unwrap() > physics.simulation.command_delay_s
            );
            assert!(trial["distance_to_target_m"].as_f64().unwrap() > 0.0);
        }
        let roomy = &report["turns"][0];
        assert_eq!(roomy["fastest"], "forward_only");
        assert!(roomy["with_reverse"]["best"]["elapsed_s"].is_number());
        let tight = &report["turns"][1];
        assert_eq!(tight["fastest"], "with_reverse");
        assert!(tight["forward_only"]["best"].is_null());
        let maneuver = &tight["with_reverse"]["best"];
        assert!(maneuver["min_footprint_clearance_m"].as_f64().unwrap() >= 0.01);
        let shifts = maneuver["reverse_transition_speeds_mps"]
            .as_array()
            .unwrap();
        assert!(!shifts.is_empty());
        assert!(shifts.iter().all(|v| v.as_f64().unwrap().abs() <= 0.001));
        assert!(
            maneuver["trace"].as_array().unwrap().last().unwrap()["actual_speed_mps"]
                .as_f64()
                .unwrap()
                .abs()
                <= 0.001
        );
    }
}
