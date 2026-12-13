//! Convert speed in m/s and wheel angle in radians to normalized plant inputs.
use super::{sign, NeutralMode, PhysicsConfig};
use kart_core::control::Target;

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct PwmDuty(f64);

impl PwmDuty {
    pub fn new(value: f64) -> Self {
        Self(value.clamp(-1., 1.))
    }
    pub fn get(self) -> f64 {
        self.0
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct SteeringFraction(f64);

impl SteeringFraction {
    pub fn new(value: f64) -> Self {
        Self(value.clamp(-1., 1.))
    }
    pub fn get(self) -> f64 {
        self.0
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Actuation {
    /// Signed duty command, where 1.0 applies full supply voltage.
    pub pwm: PwmDuty,
    /// Requested angle as a fraction of the configured steering range.
    pub steering: SteeringFraction,
    pub neutral_mode: NeutralMode,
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
    let steering = SteeringFraction::new(target.steering.0 / config.steering.max_angle_rad);
    let drive = config.drive;
    let vehicle = config.vehicle;
    let neutral_mode = drive.neutral_mode;
    if target.speed == 0.0 {
        return Actuation {
            pwm: PwmDuty::default(),
            steering,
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
        pwm: PwmDuty::new(
            sign(target.speed)
                * (sign(target.speed) * pwm).clamp(
                    if recovery {
                        drive.max_pwm.min(0.01)
                    } else {
                        0.0
                    },
                    drive.max_pwm,
                ),
        ),
        steering,
        neutral_mode,
    }
}
