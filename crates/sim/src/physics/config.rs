use super::sign;
use serde::{Deserialize, Serialize};
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum NeutralMode {
    #[default]
    Coast,
    ActiveBrake,
}

#[derive(Clone, Copy, Debug, PartialEq, Deserialize, Serialize)]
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

#[derive(Clone, Copy, Debug, PartialEq, Deserialize, Serialize)]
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

    pub(super) fn motor_torque_nm(self, current: f64, motor_omega: f64) -> f64 {
        let effective_current = if motor_omega.abs() <= 1e-7 {
            // Static friction absorbs small torques at rest.
            sign(current) * (current.abs() - self.friction_current_a).max(0.0)
        } else {
            current - self.friction_current_a * sign(motor_omega)
        };
        self.torque_constant * effective_current
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Deserialize, Serialize)]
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

#[derive(Clone, Copy, Debug, PartialEq, Deserialize, Serialize)]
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
#[derive(Clone, Copy, Debug, PartialEq, Deserialize, Serialize)]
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

#[derive(Clone, Copy, Debug, Default, PartialEq, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct PhysicsConfig {
    pub vehicle: VehicleConfig,
    pub drive: DriveConfig,
    pub steering: SteeringConfig,
    pub steering_transfer: Option<SteeringTransfer>,
    pub simulation: TimingConfig,
}

impl PhysicsConfig {
    pub(super) fn wheel_angle(self, actuator: f64) -> f64 {
        self.steering_transfer
            .map_or(actuator, |map| map.to_equivalent(actuator))
    }

    pub(super) fn actuator_target(self, angle: f64) -> f64 {
        self.steering_transfer
            .map_or(angle, |map| map.to_motor(angle))
    }

    pub(super) fn actuator_stops(self) -> [f64; 2] {
        self.steering_transfer.map_or(
            [
                -self.steering.mechanical_stop_rad,
                self.steering.mechanical_stop_rad,
            ],
            |map| map.hard_stops_motor_rad,
        )
    }

    pub(super) fn axle_pwm(self, duty: f64, equivalent: f64) -> [f64; 2] {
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
