//! Repeatable prototype comparisons using the same plant and controls.
use crate::{
    physics::{Actuation, Plant, PwmDuty, SteeringFraction},
    simulate, NeutralMode, PhysicsConfig, PoseSeed, SimulationCourse, SimulationOptions,
};
use kart_core::Pose;
use serde_json::{json, Value};
use std::f64::consts::PI;

type Input = fn(f64) -> (f64, f64);

pub fn track_study(
    candidate: PhysicsConfig,
    course: &SimulationCourse,
    start: PoseSeed,
) -> Result<Value, String> {
    let baseline = PhysicsConfig::default();
    let mut compensated = candidate;
    compensated.drive.electronic_differential = true;
    let cases: [(&str, f64, Input); 6] = [
        ("steering_step", 4.0, |t| {
            (
                0.0,
                if t < 0.5 {
                    0.0
                } else if t < 1.8 {
                    15.0
                } else if t < 3.0 {
                    -15.0
                } else {
                    0.0
                },
            )
        }),
        ("acceleration_and_reversal", 5.0, |t| {
            (
                if t < 2.0 {
                    0.16
                } else if t < 2.6 {
                    0.0
                } else {
                    -0.16
                },
                0.0,
            )
        }),
        ("constant_radius", 6.0, |_| (0.19, 30.0)),
        ("slalom", 7.0, |t| (0.18, 19.0 * (2.0 * PI * t / 2.4).sin())),
        ("hairpin", 5.5, |t| {
            (0.18, if (0.7..4.2).contains(&t) { 30.0 } else { 0.0 })
        }),
        ("figure_eight", 12.0, |t| {
            (0.19, if t < 6.0 { 24.0 } else { -24.0 })
        }),
    ];
    let mut runs = Vec::new();
    for (name, config) in [
        ("bench_reference_shared", baseline),
        ("candidate_shared", candidate),
        ("candidate_open_loop", compensated),
    ] {
        config.validate()?;
        let results: Vec<_> = cases
            .iter()
            .map(|(name, duration, input)| maneuver(name, *duration, *input, config))
            .collect();
        let mut track = course.clone();
        track.physics = Some(config);
        track.rig.wheelbase = config.vehicle.wheelbase_m;
        track.rig.max_steer = config.steering.max_angle_rad;
        track.rig.kart_width = config
            .vehicle
            .front_track_m
            .max(config.vehicle.rear_track_m)
            + 0.060;
        let lap = simulate(&track, start, SimulationOptions { laps: 1, seed: 1 })?;
        let tracking = json!({
            "status":lap.status,"elapsed_s":lap.elapsed_ms/1000.0,"metrics":lap.metrics,
            "peak_current_a_per_motor":lap.commands.iter().map(|p|p.plant.left_current_a.abs()
                .max(p.plant.right_current_a.abs())).fold(0.0_f64,f64::max),
            "peak_lateral_g":lap.commands.iter().map(|p|p.plant.lateral_accel_g.abs()).fold(0.0_f64,f64::max),
            "plant_near_full_lock_fraction":lap.commands.iter().filter(|p|
                p.plant.actual_steering_rad.abs()>0.97*config.steering.max_angle_rad).count() as f64
                / lap.commands.len().max(1) as f64,
            "trace":lap.commands.iter().step_by(4).map(|p|json!({
                "t_s":p.at_ms/1000.0,"x":p.actual_pose.x,"y":p.actual_pose.y,"yaw_rad":p.actual_pose.yaw,
                "steering_deg":p.plant.actual_steering_rad.to_degrees(),
                "speed_mps":p.plant.actual_speed_mps,
                "pwm":[p.plant.left_pwm,p.plant.right_pwm],
                "current_a":[p.plant.left_current_a,p.plant.right_current_a],
                "lateral_g":p.plant.lateral_accel_g
            })).collect::<Vec<_>>(),
        });
        runs.push(
            json!({"name":name, "minimum_rear_midpoint_radius_m":config.minimum_radius_m(),
                          "maneuvers":results,"track_following":tracking,"physics":config}),
        );
    }
    Ok(json!({
        "measured":false,"runs":runs,
        "method":"Identical surface, motor, current, throttle ramps, command delay and controller seeds. Steering clips to each vehicle's guarded range. Figure eight and hairpin are scripted commands.",
        "limitation":"Ideal bicycle tyre kinematics. No lateral tyre compliance, steering load feedback or load transfer. Electronic differential is proportional open-loop PWM allocation, with no measured wheel speed.",
    }))
}

fn maneuver(name: &str, duration: f64, input: Input, config: PhysicsConfig) -> Value {
    let dt = config.simulation.control_dt_s;
    let mut plant = Plant::new(
        config,
        Pose {
            x: 0.0,
            y: 0.0,
            yaw: 0.0,
        },
    );
    let mut trace = Vec::new();
    let mut max_current: f64 = 0.0;
    let mut max_speed: f64 = 0.0;
    let mut max_lat: f64 = 0.0;
    let mut max_wheel_difference: f64 = 0.0;
    let mut squared_error = 0.0;
    let mut reversal_s = None;
    let steps = (duration / dt).round() as usize;
    for n in 0..steps {
        let t = n as f64 * dt;
        let (pwm, requested_deg) = input(t);
        let steering =
            (requested_deg.to_radians() / config.steering.max_angle_rad).clamp(-1.0, 1.0);
        plant.advance(Actuation {
            pwm: PwmDuty::new(pwm),
            steering: SteeringFraction::new(steering),
            neutral_mode: NeutralMode::ActiveBrake,
        });
        let sample = plant.sample();
        max_current = max_current
            .max(sample.left_current_a.abs())
            .max(sample.right_current_a.abs());
        max_speed = max_speed.max(sample.actual_speed_mps.abs());
        max_lat = max_lat.max(sample.lateral_accel_g.abs());
        max_wheel_difference = max_wheel_difference
            .max((sample.left_wheel_omega_rad_s - sample.right_wheel_omega_rad_s).abs());
        squared_error += (steering * config.steering.max_angle_rad - sample.actual_steering_rad)
            .to_degrees()
            .powi(2);
        if name == "acceleration_and_reversal"
            && t >= 2.6
            && sample.actual_speed_mps < -0.02
            && reversal_s.is_none()
        {
            reversal_s = Some(t + dt - 2.6);
        }
        let pose = plant.pose();
        if n % 2 == 0 {
            trace.push(json!({
                "t_s":t+dt,"x":pose.x,"y":pose.y,"yaw_rad":pose.yaw,
                "command_deg":requested_deg,"target_deg":(steering*config.steering.max_angle_rad).to_degrees(),
                "steering_deg":sample.actual_steering_rad.to_degrees(),"speed_mps":sample.actual_speed_mps,
                "pwm":[sample.left_pwm,sample.right_pwm],
                "current_a":[sample.left_current_a,sample.right_current_a],"lateral_g":sample.lateral_accel_g,
            }));
        }
    }
    json!({"name":name,"peak_current_a_per_motor":max_current,"peak_speed_mps":max_speed,
           "peak_lateral_g":max_lat,"peak_rear_omega_difference_rad_s":max_wheel_difference,
           "steering_rmse_deg_relative_to_clipped_command":(squared_error/steps as f64).sqrt(),
           "reversal_to_negative_0_02_mps_s":reversal_s,"trace":trace})
}
