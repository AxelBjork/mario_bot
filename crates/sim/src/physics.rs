use kart_core::{
    control::{RecoveryDistances, Target},
    Pose,
};
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum NeutralMode {
    #[default]
    Coast,
    ActiveBrake,
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct VehicleConfig {
    pub mass_kg: f64,
    pub wheelbase_m: f64,
    pub front_track_m: f64,
    pub rear_track_m: f64,
    pub rear_wheel_radius_m: f64,
    pub front_wheel_radius_m: f64,
    pub cg_height_m: f64,
    pub cg_to_front_m: f64,
    pub cg_to_rear_m: f64,
    pub friction_coefficient: f64,
    pub rolling_resistance: f64,
    pub gravity: f64,
    pub ground_clearance_m: f64,
}

impl Default for VehicleConfig {
    fn default() -> Self {
        Self {
            mass_kg: 1.25,
            wheelbase_m: 0.248,
            front_track_m: 0.152,
            rear_track_m: 0.208,
            rear_wheel_radius_m: 0.0344,
            front_wheel_radius_m: 0.028,
            cg_height_m: 0.0847,
            cg_to_front_m: 0.1287,
            cg_to_rear_m: 0.1193,
            friction_coefficient: 1.0,
            rolling_resistance: 0.025,
            gravity: 9.81,
            ground_clearance_m: 0.0104,
        }
    }
}

impl VehicleConfig {
    pub fn front_normal_force_n(self) -> f64 {
        self.mass_kg * self.gravity * self.cg_to_rear_m / self.wheelbase_m
    }

    pub fn rear_normal_force_n(self) -> f64 {
        self.mass_kg * self.gravity * self.cg_to_front_m / self.wheelbase_m
    }

    pub fn rear_traction_limit_n(self) -> f64 {
        self.friction_coefficient * self.rear_normal_force_n()
    }

    pub fn rolling_force_n(self) -> f64 {
        self.rolling_resistance * self.mass_kg * self.gravity
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct DriveConfig {
    pub motor_count: u8,
    pub gear_ratio: f64,
    pub gear_efficiency: f64,
    pub supply_voltage: f64,
    pub resistance_ohm: f64,
    pub back_emf_constant: f64,
    pub torque_constant: f64,
    pub friction_current_a: f64,
    pub current_time_constant_s: f64,
    pub current_limit_a: f64,
    pub max_pwm: f64,
    pub pwm_ramp_s: f64,
    pub neutral_mode: NeutralMode,
    pub electronic_differential: bool,
}

impl Default for DriveConfig {
    fn default() -> Self {
        Self {
            motor_count: 2,
            gear_ratio: 3.0,
            gear_efficiency: 0.8,
            supply_voltage: 12.0,
            resistance_ohm: 2.258,
            back_emf_constant: 0.0611,
            torque_constant: 0.0839,
            friction_current_a: 0.24,
            current_time_constant_s: 0.02,
            current_limit_a: 1.2,
            max_pwm: 0.75,
            pwm_ramp_s: 0.5,
            neutral_mode: NeutralMode::Coast,
            electronic_differential: false,
        }
    }
}

impl DriveConfig {
    pub fn no_load_motor_omega_rad_s(self, voltage: f64) -> f64 {
        (voltage.abs() - self.resistance_ohm * self.friction_current_a).max(0.0)
            / self.back_emf_constant
            * sign(voltage)
    }

    pub fn uncapped_stall_torque_nm(self, voltage: f64) -> f64 {
        self.motor_torque_nm(voltage / self.resistance_ohm, 0.0)
    }

    fn motor_torque_nm(self, current: f64, motor_omega: f64) -> f64 {
        let effective_current = if motor_omega.abs() <= 1e-7 {
            // Static friction absorbs small torques at rest.
            sign(current) * (current.abs() - self.friction_current_a).max(0.0)
        } else {
            current - self.friction_current_a * sign(motor_omega)
        };
        self.torque_constant * effective_current
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct SteeringConfig {
    pub max_angle_rad: f64,
    pub mechanical_stop_rad: f64,
    pub time_constant_s: f64,
    pub max_rate_rad_s: f64,
    pub backlash_rad: f64,
}

impl Default for SteeringConfig {
    fn default() -> Self {
        Self {
            max_angle_rad: 0.383972,
            mechanical_stop_rad: 0.5124,
            time_constant_s: 0.12,
            max_rate_rad_s: std::f64::consts::PI,
            backlash_rad: 0.0,
        }
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct TimingConfig {
    pub physics_dt_s: f64,
    pub control_dt_s: f64,
    pub command_delay_s: f64,
    pub lateral_acceleration_warning_g: f64,
}

impl Default for TimingConfig {
    fn default() -> Self {
        Self {
            physics_dt_s: 0.001,
            control_dt_s: 0.02,
            command_delay_s: 0.08,
            lateral_acceleration_warning_g: 0.4,
        }
    }
}

/// Sampled CAD transfer from the servo shaft to equivalent wheel steering.
#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct SteeringTransfer {
    pub motor_rad: [f64; 21],
    pub equivalent_rad: [f64; 21],
    pub hard_stops_motor_rad: [f64; 2],
}

impl SteeringTransfer {
    fn interpolate(input: &[f64; 21], output: &[f64; 21], value: f64) -> f64 {
        let i = input.partition_point(|knot| *knot < value);
        if i == 0 {
            return output[0];
        }
        if i == input.len() {
            return output[i - 1];
        }
        let fraction = (value - input[i - 1]) / (input[i] - input[i - 1]);
        output[i - 1] + fraction * (output[i] - output[i - 1])
    }

    pub fn to_equivalent(self, motor: f64) -> f64 {
        Self::interpolate(&self.motor_rad, &self.equivalent_rad, motor)
    }

    pub fn to_motor(self, equivalent: f64) -> f64 {
        Self::interpolate(&self.equivalent_rad, &self.motor_rad, equivalent)
    }

    fn validate(self, required_angle: f64) -> bool {
        let ordered = |values: &[f64; 21]| {
            values.iter().all(|v| v.is_finite())
                && values.windows(2).all(|pair| pair[0] < pair[1])
                && values[10].abs() < 1e-10
        };
        ordered(&self.motor_rad)
            && ordered(&self.equivalent_rad)
            && self.hard_stops_motor_rad.iter().all(|v| v.is_finite())
            && self.hard_stops_motor_rad[0] < self.motor_rad[0]
            && self.hard_stops_motor_rad[1] > self.motor_rad[20]
            && self.equivalent_rad[0] <= -required_angle
            && self.equivalent_rad[20] >= required_angle
    }
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct PhysicsConfig {
    pub vehicle: VehicleConfig,
    pub drive: DriveConfig,
    pub steering: SteeringConfig,
    pub steering_transfer: Option<SteeringTransfer>,
    pub simulation: TimingConfig,
}

impl PhysicsConfig {
    fn wheel_angle(self, actuator: f64) -> f64 {
        self.steering_transfer
            .map_or(actuator, |map| map.to_equivalent(actuator))
    }

    fn actuator_target(self, angle: f64) -> f64 {
        self.steering_transfer
            .map_or(angle, |map| map.to_motor(angle))
    }

    fn actuator_stops(self) -> [f64; 2] {
        self.steering_transfer.map_or(
            [
                -self.steering.mechanical_stop_rad,
                self.steering.mechanical_stop_rad,
            ],
            |map| map.hard_stops_motor_rad,
        )
    }

    fn axle_pwm(self, duty: f64, equivalent: f64) -> [f64; 2] {
        if !self.drive.electronic_differential {
            return [duty; 2];
        }
        let ratio = (equivalent.tan() / self.vehicle.wheelbase_m * self.vehicle.rear_track_m * 0.5)
            .clamp(-0.95, 0.95);
        let duty = duty.signum() * duty.abs().min(self.drive.max_pwm / (1.0 + ratio.abs()));
        [duty * (1.0 - ratio), duty * (1.0 + ratio)]
    }

    pub fn no_load_speed_mps(self) -> f64 {
        let drive = self.drive;
        drive.no_load_motor_omega_rad_s(drive.supply_voltage * drive.max_pwm)
            * self.vehicle.rear_wheel_radius_m
            / drive.gear_ratio
    }

    pub fn steady_speed_mps(self) -> f64 {
        let drive = self.drive;
        let vehicle = self.vehicle;
        let rolling_torque = vehicle.rolling_force_n() * vehicle.rear_wheel_radius_m
            / (f64::from(drive.motor_count) * drive.gear_ratio * drive.gear_efficiency);
        let load_current = drive.friction_current_a + rolling_torque / drive.torque_constant;
        let omega = (drive.supply_voltage * drive.max_pwm - drive.resistance_ohm * load_current)
            .max(0.0)
            / drive.back_emf_constant;
        omega * vehicle.rear_wheel_radius_m / drive.gear_ratio
    }

    pub fn minimum_radius_m(self) -> f64 {
        self.vehicle.wheelbase_m / self.steering.max_angle_rad.tan()
    }

    pub(crate) fn validate(self) -> Result<(), String> {
        fn positive(values: &[f64]) -> bool {
            values.iter().all(|value| value.is_finite() && *value > 0.0)
        }

        let vehicle = self.vehicle;
        if !positive(&[
            vehicle.mass_kg,
            vehicle.wheelbase_m,
            vehicle.front_track_m,
            vehicle.rear_track_m,
            vehicle.front_wheel_radius_m,
            vehicle.rear_wheel_radius_m,
            vehicle.cg_height_m,
            vehicle.cg_to_front_m,
            vehicle.cg_to_rear_m,
            vehicle.friction_coefficient,
            vehicle.gravity,
            vehicle.ground_clearance_m,
        ]) || !vehicle.rolling_resistance.is_finite()
            || vehicle.rolling_resistance < 0.0
            || (vehicle.cg_to_front_m + vehicle.cg_to_rear_m - vehicle.wheelbase_m).abs()
                > 1e-6 * vehicle.wheelbase_m
            || !positive(&[
                vehicle.front_normal_force_n(),
                vehicle.rear_normal_force_n(),
                vehicle.rear_traction_limit_n(),
            ])
            || !vehicle.rolling_force_n().is_finite()
        {
            return Err(
                "Invalid vehicle physics. CG distances must add up to the wheelbase.".into(),
            );
        }

        let drive = self.drive;
        if drive.motor_count != 2
            || !positive(&[
                drive.gear_ratio,
                drive.gear_efficiency,
                drive.supply_voltage,
                drive.resistance_ohm,
                drive.back_emf_constant,
                drive.torque_constant,
                drive.current_time_constant_s,
                drive.current_limit_a,
                drive.max_pwm,
                drive.pwm_ramp_s,
            ])
            || drive.gear_efficiency > 1.0
            || drive.max_pwm > 1.0
            || !drive.friction_current_a.is_finite()
            || !(0.0..drive.current_limit_a).contains(&drive.friction_current_a)
            || !positive(&[self.no_load_speed_mps()])
        {
            return Err("Invalid two-motor drive physics".into());
        }

        let steering = self.steering;
        if self
            .steering_transfer
            .is_some_and(|map| !map.validate(steering.max_angle_rad))
        {
            return Err("Invalid sampled steering transfer".into());
        }
        if !positive(&[
            steering.max_angle_rad,
            steering.mechanical_stop_rad,
            steering.time_constant_s,
            steering.max_rate_rad_s,
            self.minimum_radius_m(),
        ]) || steering.max_angle_rad > steering.mechanical_stop_rad
            || steering.mechanical_stop_rad >= std::f64::consts::FRAC_PI_2
            || !steering.backlash_rad.is_finite()
            || !(0.0..steering.max_angle_rad).contains(&steering.backlash_rad)
        {
            return Err("Invalid steering physics".into());
        }

        let timing = self.simulation;
        if !positive(&[
            timing.physics_dt_s,
            timing.control_dt_s,
            timing.lateral_acceleration_warning_g,
        ]) || !timing.command_delay_s.is_finite()
            || !(0.0..=1.0).contains(&timing.command_delay_s)
            || !(0.001..=0.1).contains(&timing.control_dt_s)
            || !(1.0..=1_000.0).contains(&(timing.control_dt_s / timing.physics_dt_s).round())
            || timing.physics_dt_s > drive.current_time_constant_s
            || timing.physics_dt_s > steering.time_constant_s
            || !exact_steps(timing.control_dt_s, timing.physics_dt_s)
            || !exact_steps(timing.command_delay_s, timing.physics_dt_s)
            || !exact_steps(0.1, timing.control_dt_s)
        {
            return Err("Invalid timing. Control and delay must be whole physics steps, and 100 ms detections must be whole control steps.".into());
        }
        Ok(())
    }
}

fn exact_steps(duration: f64, step: f64) -> bool {
    let count = duration / step;
    (count - count.round()).abs() <= 1e-8
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct Actuation {
    /// Signed duty command, where 1.0 applies full supply voltage.
    pub pwm: f64,
    /// Requested angle as a fraction of the configured steering range.
    pub steering: f64,
    pub neutral_mode: NeutralMode,
}

impl Default for Actuation {
    fn default() -> Self {
        Self {
            pwm: 0.0,
            steering: 0.0,
            neutral_mode: NeutralMode::Coast,
        }
    }
}

pub(crate) fn actuation_for_target(
    config: PhysicsConfig,
    target: Target,
    velocity_mps: f64,
) -> Actuation {
    actuation_for_motion(config, target, velocity_mps, false)
}

pub(crate) fn actuation_for_motion(
    config: PhysicsConfig,
    target: Target,
    velocity_mps: f64,
    recovery: bool,
) -> Actuation {
    let drive = config.drive;
    let vehicle = config.vehicle;
    let neutral_mode = drive.neutral_mode;
    if target.speed == 0.0 {
        return Actuation {
            pwm: 0.0,
            steering: target.steering / config.steering.max_angle_rad,
            neutral_mode,
        };
    }

    let motor_speed = target.speed * drive.gear_ratio / vehicle.rear_wheel_radius_m;
    let rolling_torque = vehicle.rolling_force_n() * vehicle.rear_wheel_radius_m
        / (f64::from(drive.motor_count) * drive.gear_ratio * drive.gear_efficiency);
    let load_current = drive.friction_current_a + rolling_torque / drive.torque_constant;
    let feedforward = (drive.back_emf_constant * motor_speed
        + drive.resistance_ohm * load_current * sign(target.speed))
        / drive.supply_voltage;
    // At small tracking errors use feedback to offset load or gearing changes.
    let speed_gain = if recovery { 0.12 } else { 0.30 };
    let pwm = feedforward + speed_gain * (target.speed - velocity_mps);

    Actuation {
        pwm: sign(target.speed)
            * (sign(target.speed) * pwm).clamp(
                if recovery {
                    drive.max_pwm.min(0.01)
                } else {
                    0.0
                },
                drive.max_pwm,
            ),
        steering: target.steering / config.steering.max_angle_rad,
        neutral_mode,
    }
}

#[derive(Clone, Copy, Debug, Default, Serialize)]
pub struct PlantSample {
    pub actual_speed_mps: f64,
    pub longitudinal_accel_mps2: f64,
    pub longitudinal_accel_g: f64,
    pub actual_steering_rad: f64,
    pub left_pwm: f64,
    pub right_pwm: f64,
    /// Internal slew-limited duty before neutral disconnects or shorts the motors.
    pub ramped_pwm: f64,
    pub left_current_a: f64,
    pub right_current_a: f64,
    pub left_wheel_omega_rad_s: f64,
    pub right_wheel_omega_rad_s: f64,
    pub left_motor_omega_rad_s: f64,
    pub right_motor_omega_rad_s: f64,
    /// Torque at the wheel after the gearbox and before the rear traction cap.
    pub left_torque_nm: f64,
    pub right_torque_nm: f64,
    pub lateral_accel_g: f64,
    pub lateral_acceleration_warning: bool,
}

const X: usize = 0;
const Y: usize = 1;
const YAW: usize = 2;
const SPEED: usize = 3;
const STEER: usize = 4;
const DUTY: usize = 5;
const LEFT_CURRENT: usize = 6;
const RIGHT_CURRENT: usize = 7;

type State = [f64; 8];

#[derive(Clone, Copy)]
struct ModelOutput {
    yaw_rate: f64,
    wheel_omega: [f64; 2],
    motor_omega: [f64; 2],
    wheel_torques: [f64; 2],
    drive_force_n: f64,
}

#[derive(Clone, Copy)]
enum MotorMode {
    Powered { direction: f64 },
    Coast,
    Brake,
}

impl MotorMode {
    fn for_command(command: Actuation) -> Self {
        if command.pwm != 0.0 {
            Self::Powered {
                direction: command.pwm.signum(),
            }
        } else {
            match command.neutral_mode {
                NeutralMode::Coast => Self::Coast,
                NeutralMode::ActiveBrake => Self::Brake,
            }
        }
    }
}

#[derive(Clone)]
pub(crate) struct Plant {
    config: PhysicsConfig,
    state: State,
    time_step: usize,
    substeps: usize,
    delay_steps: usize,
    applied: Actuation,
    queued: VecDeque<(usize, Actuation)>,
    pub distance_m: f64,
    longitudinal_accel_mps2: f64,
}

impl Plant {
    pub(crate) fn new(config: PhysicsConfig, pose: Pose) -> Self {
        let timing = config.simulation;
        Self {
            config,
            state: [pose.x, pose.y, pose.yaw, 0.0, 0.0, 0.0, 0.0, 0.0],
            time_step: 0,
            substeps: (timing.control_dt_s / timing.physics_dt_s).round() as usize,
            delay_steps: (timing.command_delay_s / timing.physics_dt_s).round() as usize,
            applied: Actuation {
                neutral_mode: config.drive.neutral_mode,
                ..Actuation::default()
            },
            queued: VecDeque::new(),
            distance_m: 0.0,
            longitudinal_accel_mps2: 0.0,
        }
    }

    pub(crate) fn pose(&self) -> Pose {
        Pose {
            x: self.state[X],
            y: self.state[Y],
            yaw: super::wrap_angle(self.state[YAW]),
        }
    }

    pub(crate) fn sample(&self) -> PlantSample {
        let output = model_output(self.config, self.state);
        let lateral_accel_g = self.state[SPEED] * output.yaw_rate / self.config.vehicle.gravity;
        let applied_duty = match MotorMode::for_command(self.applied) {
            MotorMode::Powered { .. } => self.state[DUTY],
            MotorMode::Coast | MotorMode::Brake => 0.0,
        };
        let equivalent = self.config.wheel_angle(self.state[STEER]);
        let [left_pwm, right_pwm] = self.config.axle_pwm(applied_duty, equivalent);
        PlantSample {
            actual_speed_mps: self.state[SPEED],
            longitudinal_accel_mps2: self.longitudinal_accel_mps2,
            longitudinal_accel_g: self.longitudinal_accel_mps2 / self.config.vehicle.gravity,
            actual_steering_rad: equivalent,
            left_pwm,
            right_pwm,
            ramped_pwm: self.state[DUTY],
            left_current_a: self.state[LEFT_CURRENT],
            right_current_a: self.state[RIGHT_CURRENT],
            left_wheel_omega_rad_s: output.wheel_omega[0],
            right_wheel_omega_rad_s: output.wheel_omega[1],
            left_motor_omega_rad_s: output.motor_omega[0],
            right_motor_omega_rad_s: output.motor_omega[1],
            left_torque_nm: output.wheel_torques[0],
            right_torque_nm: output.wheel_torques[1],
            lateral_accel_g,
            lateral_acceleration_warning: lateral_accel_g.abs()
                > self.config.simulation.lateral_acceleration_warning_g,
        }
    }

    pub(crate) fn advance(&mut self, input: Actuation) {
        let previous_speed = self.state[SPEED];
        self.queued
            .push_back((self.time_step + self.delay_steps, input));
        for _ in 0..self.substeps {
            while self
                .queued
                .front()
                .is_some_and(|(time, _)| *time <= self.time_step)
            {
                self.applied = self.queued.pop_front().unwrap().1;
            }
            self.step();
            self.time_step += 1;
        }
        self.longitudinal_accel_mps2 =
            (self.state[SPEED] - previous_speed) / self.config.simulation.control_dt_s;
    }

    fn step(&mut self) {
        let config = self.config;
        let dt = config.simulation.physics_dt_s;
        let previous = self.state;
        let target_pwm = self
            .applied
            .pwm
            .clamp(-config.drive.max_pwm, config.drive.max_pwm);
        let ramp_rate = config.drive.max_pwm / config.drive.pwm_ramp_s;
        let motor_mode = MotorMode::for_command(self.applied);
        let steering_target = config.actuator_target(
            self.applied.steering.clamp(-1.0, 1.0) * config.steering.max_angle_rad,
        );

        // A rate-limited ZOH command is linear within a substep until it reaches its target.
        let duty_rate = ((target_pwm - previous[DUTY]) / dt).clamp(-ramp_rate, ramp_rate);
        let k1 = derivative(config, previous, motor_mode, steering_target, duty_rate);
        let k2 = derivative(
            config,
            offset(previous, k1, dt * 0.5),
            motor_mode,
            steering_target,
            duty_rate,
        );
        let k3 = derivative(
            config,
            offset(previous, k2, dt * 0.5),
            motor_mode,
            steering_target,
            duty_rate,
        );
        let k4 = derivative(
            config,
            offset(previous, k3, dt),
            motor_mode,
            steering_target,
            duty_rate,
        );
        for i in 0..8 {
            self.state[i] = previous[i] + dt / 6.0 * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]);
        }

        let [lo, hi] = config.actuator_stops();
        self.state[STEER] = self.state[STEER].clamp(lo, hi);
        self.state[DUTY] = self.state[DUTY].clamp(-config.drive.max_pwm, config.drive.max_pwm);
        for i in [LEFT_CURRENT, RIGHT_CURRENT] {
            self.state[i] =
                self.state[i].clamp(-config.drive.current_limit_a, config.drive.current_limit_a);
        }
        let neutral_stop_time = if target_pwm == 0.0 && previous[SPEED] * k1[SPEED] < 0.0 {
            let time = -previous[SPEED] / k1[SPEED];
            (time <= dt).then_some(time)
        } else {
            None
        };
        let ds = if let Some(time) = neutral_stop_time {
            // End the substep at the zero-speed event. Otherwise the RK stages
            // can sample both signs of Coulomb friction and chatter around rest.
            let ds = previous[SPEED] * time * 0.5;
            let turn = ds * config.wheel_angle(previous[STEER]).tan() / config.vehicle.wheelbase_m;
            let mid_yaw = previous[YAW] + turn * 0.5;
            self.state[X] = previous[X] + ds * mid_yaw.cos();
            self.state[Y] = previous[Y] + ds * mid_yaw.sin();
            self.state[YAW] = previous[YAW] + turn;
            self.state[SPEED] = 0.0;
            ds
        } else {
            let crossing_zero = previous[SPEED] * self.state[SPEED] <= 0.0;
            if crossing_zero && self.state[SPEED] * target_pwm <= 0.0 {
                // Drag and residual current may arrest velocity. Only a
                // drive command can start movement in the opposite direction.
                self.state[SPEED] = 0.0;
            }
            dt * (previous[SPEED] + self.state[SPEED]) * 0.5
        };
        self.distance_m += ds.abs();
    }
}

fn model_output(config: PhysicsConfig, state: State) -> ModelOutput {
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

fn derivative(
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

pub(crate) fn recovery_distances(config: PhysicsConfig) -> RecoveryDistances {
    let speed_step_mps = config.no_load_speed_mps().max(0.30) * 1.10 / 20.0;
    let distance = |bin: usize| {
        let speed = bin as f64 * speed_step_mps;
        if bin == 0 {
            return 0.0;
        }
        let mut plant = Plant::new(config, Pose::default());
        let steady = actuation_for_target(
            config,
            Target {
                speed,
                steering: 0.0,
            },
            speed,
        );
        plant.state[SPEED] = speed;
        plant.state[DUTY] = steady.pwm;
        plant.applied = steady;
        let current = config.drive.friction_current_a
            + config.vehicle.rolling_force_n() * config.vehicle.rear_wheel_radius_m
                / (2.0
                    * config.drive.gear_ratio
                    * config.drive.gear_efficiency
                    * config.drive.torque_constant);
        plant.state[LEFT_CURRENT] = current.min(config.drive.current_limit_a);
        plant.state[RIGHT_CURRENT] = plant.state[LEFT_CURRENT];
        let target = Target {
            speed: -0.15,
            steering: 0.0,
        };
        let steps = (3.0 / config.simulation.control_dt_s).ceil() as usize;
        for _ in 0..steps.min(300) {
            plant.advance(actuation_for_motion(
                config,
                target,
                plant.state[SPEED],
                true,
            ));
            if plant.state[SPEED] <= 0.005 {
                break;
            }
        }
        plant.pose().x.max(0.0)
    };
    RecoveryDistances {
        speed_step_mps,
        reversal_m: std::array::from_fn(distance),
    }
}

fn offset(state: State, derivative: State, dt: f64) -> State {
    std::array::from_fn(|i| state[i] + derivative[i] * dt)
}

fn sign(value: f64) -> f64 {
    if value == 0.0 {
        0.0
    } else {
        value.signum()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::TAU;

    fn close(actual: f64, expected: f64, tolerance: f64) {
        assert!(
            (actual - expected).abs() <= tolerance,
            "expected {expected} ± {tolerance}, got {actual}"
        );
    }

    fn forward_input(physics: PhysicsConfig) -> Actuation {
        Actuation {
            pwm: physics.drive.max_pwm,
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
            steering: -1.0,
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
            steering: 1.0,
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
                pwm: -forward.pwm,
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
            steering: 0.4,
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
                (vehicle.mass_kg * acceleration.abs() - vehicle.rolling_force_n())
                    .hypot(lateral_force),
                vehicle.rear_traction_limit_n(),
                1e-12,
            );
        }
    }
}
