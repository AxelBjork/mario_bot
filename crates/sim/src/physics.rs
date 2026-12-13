use kart_core::{
    control::{RecoveryDistances, Target},
    Pose,
};
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;

mod actuation;
mod config;
mod dynamics;
#[cfg(test)]
mod tests;

pub(crate) use actuation::{actuation_for_motion, actuation_for_target, Actuation};
pub(crate) use actuation::{PwmDuty, SteeringFraction};
pub use config::{
    DriveConfig, NeutralMode, PhysicsConfig, SteeringConfig, TimingConfig, VehicleConfig,
};
use dynamics::{derivative, model_output};

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize)]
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
        if command.pwm.get() != 0.0 {
            Self::Powered {
                direction: command.pwm.get().signum(),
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

    pub(crate) fn speed_mps(&self) -> f64 {
        self.state[SPEED]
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
            .get()
            .clamp(-config.drive.max_pwm, config.drive.max_pwm);
        let ramp_rate = config.drive.max_pwm / config.drive.pwm_ramp_s;
        let motor_mode = MotorMode::for_command(self.applied);
        let steering_target =
            config.actuator_target(self.applied.steering.get() * config.steering.max_angle_rad);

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
                steering: Default::default(),
            },
            speed,
        );
        plant.state[SPEED] = speed;
        plant.state[DUTY] = steady.pwm.get();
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
            steering: Default::default(),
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
