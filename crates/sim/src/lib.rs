//! Fixed-step kart simulation, camera fixtures and offline chassis studies.
use std::f64::consts::PI;

#[cfg(not(target_arch = "wasm32"))]
mod benchmark;
#[cfg(not(target_arch = "wasm32"))]
pub use benchmark::{benchmark, TurnSuite};
pub mod camera;
mod physics;
mod report;
mod track_study;
pub use physics::{
    DriveConfig, NeutralMode, PhysicsConfig, PlantSample, SteeringConfig, TimingConfig,
    VehicleConfig,
};
pub use report::render_svg;
pub use track_study::track_study;

const DETECTION_PERIOD_MS: f64 = 100.0;
fn valid_period(period: f64, step: f64) -> bool {
    (40.0..=200.0).contains(&period) && ((period / step).round() * step - period).abs() < 1e-6
}
const POSITION_NOISE_M: f64 = 0.005;
const YAW_NOISE_RAD: f64 = PI / 180.0;
const SIMULATED_RECOVERY_ENVELOPE_M: f64 = 1.25;
// Preserve millimetre-scale geometry even near the coordinate limit.
const MAX_MAP_COORDINATE_M: f64 = 1e12;

mod course;
mod limits;
mod progress;
mod runner;
mod telemetry;
#[cfg(test)]
mod tests;

pub use course::{
    remap_start, PlannerLimitOptions, PlannerLimits, PoseSeed, SimulationCourse, SimulationOptions,
};
pub use runner::simulate;
pub use telemetry::{
    AppliedDisturbance, CommandFrame, RunStatus, SimulationMetrics, SimulationResult,
};

fn wrap_angle(angle: f64) -> f64 {
    (angle + PI).rem_euclid(2.0 * PI) - PI
}
