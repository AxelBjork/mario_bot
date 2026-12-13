//! Motor and chassis equations evaluated by the integrator.
use super::*;
pub(super) fn model_output(config: PhysicsConfig, state: State) -> ModelOutput {
    let vehicle = config.vehicle;
    let drive = config.drive;
    let yaw_rate = state[SPEED] * config.wheel_angle(state[STEER]).tan() / vehicle.wheelbase_m;
    let rear_half_track = vehicle.rear_track_m * 0.5;
    let wheel_omega = [
        state[SPEED] - yaw_rate * rear_half_track,
        state[SPEED] + yaw_rate * rear_half_track,
    ]
    .map(|speed| speed / vehicle.rear_wheel_radius_m);
    let motor_omega = wheel_omega.map(|omega| drive.gear_ratio * omega);
    let wheel_torques = [
        drive.motor_torque_nm(state[LEFT_CURRENT], motor_omega[0]),
        drive.motor_torque_nm(state[RIGHT_CURRENT], motor_omega[1]),
    ]
    .map(|torque| torque * drive.gear_ratio * drive.gear_efficiency);
    let traction_limit = vehicle.rear_traction_limit_n();
    let drive_force_n = ((wheel_torques[0] + wheel_torques[1]) / vehicle.rear_wheel_radius_m)
        .clamp(-traction_limit, traction_limit);

    ModelOutput {
        yaw_rate,
        wheel_omega,
        motor_omega,
        wheel_torques,
        drive_force_n,
    }
}

pub(super) fn derivative(
    config: PhysicsConfig,
    state: State,
    mode: MotorMode,
    steering_target: f64,
    duty_rate: f64,
) -> State {
    let drive = config.drive;
    let output = model_output(config, state);
    let duties = config.axle_pwm(state[DUTY], config.wheel_angle(state[STEER]));
    let current_reference = |index: usize| {
        let voltage = match mode {
            MotorMode::Powered { .. } => duties[index] * drive.supply_voltage,
            MotorMode::Coast => return 0.0,
            MotorMode::Brake => 0.0,
        };
        ((voltage - drive.back_emf_constant * output.motor_omega[index]) / drive.resistance_ohm)
            .clamp(-drive.current_limit_a, drive.current_limit_a)
    };
    let vehicle = config.vehicle;
    let mut drive_force = output.drive_force_n;
    if matches!(mode, MotorMode::Powered { direction } if state[SPEED] * direction < 0.0)
        && drive_force * state[SPEED] < 0.0
    {
        let rear_share = vehicle.cg_to_front_m / vehicle.wheelbase_m;
        let lateral_force = vehicle.mass_kg * (state[SPEED] * output.yaw_rate).abs() * rear_share;
        let grip = (vehicle.rear_traction_limit_n().powi(2) - lateral_force.powi(2))
            .max(0.0)
            .sqrt();
        drive_force = drive_force.clamp(-grip, grip);
    }
    let rolling = vehicle.rolling_force_n();
    let dv = if state[SPEED].abs() <= 1e-7 {
        if matches!(mode, MotorMode::Powered { .. }) {
            sign(drive_force) * (drive_force.abs() - rolling).max(0.0)
        } else {
            0.0
        }
    } else {
        drive_force - rolling * sign(state[SPEED])
    } / config.vehicle.mass_kg;

    let steering = config.steering;
    let error = steering_target - state[STEER];
    let steering_error = if steering_target == 0.0 {
        error
    } else {
        sign(error) * (error.abs() - steering.backlash_rad * 0.5).max(0.0)
    };
    let steering_rate = (steering_error / steering.time_constant_s)
        .clamp(-steering.max_rate_rad_s, steering.max_rate_rad_s);

    [
        state[SPEED] * state[YAW].cos(),
        state[SPEED] * state[YAW].sin(),
        output.yaw_rate,
        dv,
        steering_rate,
        duty_rate,
        (current_reference(0) - state[LEFT_CURRENT]) / drive.current_time_constant_s,
        (current_reference(1) - state[RIGHT_CURRENT]) / drive.current_time_constant_s,
    ]
}
