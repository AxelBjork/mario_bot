use super::config::SteeringTransfer;
use super::*;
use actuation::{PwmDuty, SteeringFraction};
use std::f64::consts::TAU;

fn close(actual: f64, expected: f64, tolerance: f64) {
    assert!(
        (actual - expected).abs() <= tolerance,
        "expected {expected} ± {tolerance}, got {actual}"
    );
}

fn forward_input(physics: PhysicsConfig) -> Actuation {
    Actuation {
        pwm: PwmDuty::new(physics.drive.max_pwm),
        ..Actuation::default()
    }
}

fn run(plant: &mut Plant, input: Actuation, ticks: usize) {
    for _ in 0..ticks {
        plant.advance(input);
    }
}

#[test]
fn prototype_parameters_reproduce_motor_and_mechanical_checks() {
    let physics = PhysicsConfig::default();
    physics.validate().unwrap();
    let vehicle = physics.vehicle;
    let motor = physics.drive;
    close(
        motor.no_load_motor_omega_rad_s(7.9) * 60.0 / TAU,
        1_150.0,
        1.0,
    );
    close(motor.uncapped_stall_torque_nm(7.0), 0.24, 0.001);
    close(physics.minimum_radius_m(), 0.614, 0.001);
    close(vehicle.front_normal_force_n(), 5.90, 0.01);
    close(vehicle.rear_normal_force_n(), 6.36, 0.01);
    close(vehicle.rear_traction_limit_n(), 6.36, 0.01);
    close(vehicle.rolling_force_n(), 0.307, 0.001);
    close(physics.no_load_speed_mps() * 3.6, 5.71, 0.01);
    close(physics.steady_speed_mps(), 1.576, 0.001);
}

#[test]
fn nonlinear_transfer_interpolates_both_directions_at_true_neutral() {
    let equivalent_rad = std::array::from_fn(|i| (i as f64 - 10.0) * 0.05);
    let motor_rad = equivalent_rad.map(|a| a * if a < 0.0 { 1.22 } else { 0.84 });
    let config = PhysicsConfig {
        steering_transfer: Some(SteeringTransfer {
            motor_rad,
            equivalent_rad,
            hard_stops_motor_rad: [-0.8, 0.55],
        }),
        ..PhysicsConfig::default()
    };
    config.validate().unwrap();
    for theta in [-0.49, -0.07, 0.0, 0.13, 0.48] {
        close(
            config.wheel_angle(config.actuator_target(theta)),
            theta,
            1e-12,
        );
    }
    close(config.actuator_target(0.0), 0.0, 0.0);
    let mut plant = Plant::new(config, Pose::default());
    let target = Actuation {
        steering: SteeringFraction::new(-1.0),
        ..Actuation::default()
    };
    run(&mut plant, target, 300);
    close(
        plant.sample().actual_steering_rad,
        -config.steering.max_angle_rad,
        1e-7,
    );
    run(&mut plant, Actuation::default(), 300);
    close(plant.sample().actual_steering_rad, 0.0, 1e-7);
}

#[test]
fn differential_respects_direction_and_duty_limits() {
    let mut config = PhysicsConfig::default();
    config.drive.electronic_differential = true;
    let angle = std::f64::consts::FRAC_PI_6;
    assert_eq!(config.axle_pwm(0.0, angle), [0., 0.]);
    let forward = config.axle_pwm(config.drive.max_pwm, angle);
    let reverse = config.axle_pwm(-config.drive.max_pwm, angle);
    assert!(forward[0] > 0. && forward[0] < forward[1]);
    assert!(forward[1] <= config.drive.max_pwm + 1e-12);
    assert_eq!(forward, reverse.map(|v| -v));
    assert_eq!(
        config.axle_pwm(config.drive.max_pwm, -angle),
        [forward[1], forward[0]]
    );
}

#[test]
fn commands_wait_for_transport_then_ramp_and_steering_returns_to_center() {
    let physics = PhysicsConfig::default();
    let mut plant = Plant::new(physics, Pose::default());
    let steer = Actuation {
        steering: SteeringFraction::new(1.0),
        ..forward_input(physics)
    };
    run(&mut plant, steer, 4);
    close(plant.sample().left_pwm, 0.0, 0.0);
    close(plant.sample().actual_steering_rad, 0.0, 0.0);
    plant.advance(steer);
    close(plant.sample().left_pwm, 0.030, 1e-12);
    let angle = plant.sample().actual_steering_rad;
    assert!(angle > 0.0 && angle <= physics.steering.max_rate_rad_s * 0.02);
    run(&mut plant, steer, 100);
    close(plant.sample().left_pwm, 0.75, 1e-12);
    close(plant.sample().actual_steering_rad, 0.383972, 1e-6);
    run(&mut plant, Actuation::default(), 100);
    close(plant.sample().actual_steering_rad, 0.0, 1e-6);
}

#[test]
fn forward_and_reverse_produce_opposite_speed_with_balanced_straight_drive() {
    let physics = PhysicsConfig::default();
    let forward = forward_input(physics);
    let mut plant = Plant::new(physics, Pose::default());
    run(&mut plant, forward, 300);
    let moving = plant.sample();
    close(moving.actual_speed_mps, 1.5762, 0.003);
    close(plant.pose().y, 0.0, 1e-12);
    close(plant.pose().yaw, 0.0, 1e-12);
    close(moving.left_current_a, moving.right_current_a, 1e-12);
    close(moving.left_torque_nm, moving.right_torque_nm, 1e-12);
    assert!(plant.pose().x > 0.0);

    run(
        &mut plant,
        Actuation {
            pwm: PwmDuty::new(-forward.pwm.get()),
            ..forward
        },
        300,
    );
    let reversing = plant.sample();
    close(reversing.actual_speed_mps, -moving.actual_speed_mps, 0.003);
    assert!(reversing.left_pwm < 0.0 && reversing.left_current_a < 0.0);
    close(plant.pose().yaw, 0.0, 1e-12);
}

#[test]
fn turning_has_independent_motor_speed_current_and_torque() {
    let physics = PhysicsConfig::default();
    let mut plant = Plant::new(physics, Pose::default());
    let input = Actuation {
        steering: SteeringFraction::new(0.4),
        ..forward_input(physics)
    };
    run(&mut plant, input, 180);
    let sample = plant.sample();
    assert!(sample.left_motor_omega_rad_s < sample.right_motor_omega_rad_s);
    assert!(sample.left_current_a > sample.right_current_a);
    assert!(sample.left_torque_nm > sample.right_torque_nm);
    assert!(sample.lateral_accel_g > 0.0);
    close(
        sample.left_motor_omega_rad_s,
        physics.drive.gear_ratio * sample.left_wheel_omega_rad_s,
        1e-12,
    );
    let curvature = sample.actual_steering_rad.tan() / physics.vehicle.wheelbase_m;
    close(
        sample.lateral_accel_g,
        sample.actual_speed_mps.powi(2) * curvature / physics.vehicle.gravity,
        1e-12,
    );
}

#[test]
fn coasting_and_active_braking_dissipate_motion_differently() {
    let physics = PhysicsConfig::default();
    let neutral = Actuation::default();
    let brake = Actuation {
        neutral_mode: NeutralMode::ActiveBrake,
        ..neutral
    };
    let mut coasting = Plant::new(physics, Pose::default());
    let mut braking = Plant::new(physics, Pose::default());
    for plant in [&mut coasting, &mut braking] {
        run(plant, forward_input(physics), 300);
    }
    let start = coasting.distance_m;
    let mut most_negative_brake_current = 0.0_f64;
    for _ in 0..100 {
        coasting.advance(neutral);
        braking.advance(brake);
        assert!(coasting.sample().actual_speed_mps >= 0.0);
        assert!(braking.sample().actual_speed_mps >= 0.0);
        most_negative_brake_current =
            most_negative_brake_current.min(braking.sample().left_current_a);
    }
    close(coasting.sample().actual_speed_mps, 0.0, 1e-8);
    close(braking.sample().actual_speed_mps, 0.0, 1e-8);
    assert!(most_negative_brake_current < 0.0);
    assert!(
        braking.distance_m - start < coasting.distance_m - start,
        "coast {} m, brake {} m",
        coasting.distance_m - start,
        braking.distance_m - start
    );
}

#[test]
fn current_and_rear_force_are_limited() {
    let physics = PhysicsConfig::default();
    let mut state = [0.0; 8];
    state[LEFT_CURRENT] = physics.drive.current_limit_a;
    state[RIGHT_CURRENT] = physics.drive.current_limit_a;
    state[DUTY] = physics.drive.max_pwm;
    close(
        model_output(physics, state).drive_force_n,
        physics.vehicle.rear_traction_limit_n(),
        1e-12,
    );
    let derivative = derivative(
        physics,
        state,
        MotorMode::Powered { direction: 1.0 },
        0.0,
        0.0,
    );
    close(derivative[LEFT_CURRENT], 0.0, 1e-12);
    close(derivative[RIGHT_CURRENT], 0.0, 1e-12);
    close(
        derivative[SPEED] * physics.vehicle.mass_kg,
        physics.vehicle.rear_traction_limit_n() - physics.vehicle.rolling_force_n(),
        1e-12,
    );
}

#[test]
fn opposing_pwm_shares_rear_grip_with_lateral_force() {
    let physics = PhysicsConfig::default();
    let vehicle = physics.vehicle;
    for direction in [-1.0, 1.0] {
        let mut state = [0.0; 8];
        state[SPEED] = direction * 1.3;
        state[STEER] = physics.steering.max_angle_rad;
        state[LEFT_CURRENT] = -direction * physics.drive.current_limit_a;
        state[RIGHT_CURRENT] = state[LEFT_CURRENT];
        let ay = state[SPEED] * model_output(physics, state).yaw_rate;
        let lateral_force = vehicle.mass_kg * ay * vehicle.cg_to_front_m / vehicle.wheelbase_m;
        let mode = MotorMode::Powered {
            direction: -direction,
        };
        let acceleration = derivative(physics, state, mode, state[STEER], 0.0)[SPEED];
        assert!(acceleration * direction < 0.0);
        close(
            (vehicle.mass_kg * acceleration.abs() - vehicle.rolling_force_n()).hypot(lateral_force),
            vehicle.rear_traction_limit_n(),
            1e-12,
        );
    }
}
