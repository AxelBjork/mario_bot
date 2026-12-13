use crate::{
    limits::run_limits, progress::project_to_path, PhysicsConfig, PlantSample, PoseSeed,
    SimulationCourse,
};
use kart_core::{control::Target, Pose};
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RunStatus {
    Completed,
    Stalled,
    TimeLimit,
    TrackingLost,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct CommandFrame {
    pub at_ms: f64,
    pub actual_pose: Pose,
    pub course_progress_m: f64,
    pub estimated_pose: Option<Pose>,
    pub detection_pose: Option<Pose>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detection_captured_ms: Option<f64>,
    pub command: Target,
    pub requested_pwm: f64,
    pub cross_track_error_m: f64,
    pub recovery_active: bool,
    #[serde(flatten)]
    pub plant: PlantSample,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AppliedDisturbance {
    pub at_ms: f64,
    pub lateral_m: f64,
    pub yaw_rad: f64,
    pub actual_pose: Pose,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SimulationMetrics {
    pub distance_m: f64,
    pub requested_laps: u32,
    pub completed_laps: f64,
    pub cross_track_rmse_m: f64,
    pub cross_track_max_m: f64,
    pub command_count: usize,
    pub recoveries_completed: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SimulationResult {
    pub status: RunStatus,
    pub initial_detection: PoseSeed,
    pub noise_seed: u64,
    pub elapsed_ms: f64,
    pub final_pose: Pose,
    pub final_state: PlantSample,
    pub physics: PhysicsConfig,
    pub step_ms: f64,
    pub detection_period_ms: f64,
    pub position_noise_std_m: f64,
    pub yaw_noise_std_rad: f64,
    pub disturbances: Vec<AppliedDisturbance>,
    pub metrics: SimulationMetrics,
    pub commands: Vec<CommandFrame>,
}

impl SimulationResult {
    /// Apply the same work and timing bounds to a browser trace as a local trial.
    pub fn validate_camera_trace(&self, course: &SimulationCourse) -> Result<(), String> {
        let limits = run_limits(course, self.initial_detection, 1)?;
        let ticks = self.commands.len();
        if ticks == 0
            || ticks > limits.tick_budget
            || self.metrics.command_count != ticks
            || self.metrics.requested_laps != 1
            || self.physics != limits.physics
            || self.initial_detection.at_ms != 0.0
            || !self.disturbances.is_empty()
            || !crate::valid_period(self.detection_period_ms, limits.step_ms)
            || (self.step_ms - limits.step_ms).abs() > 1e-8
            || (self.elapsed_ms - self.step_ms * ticks as f64).abs() > 1e-6
            || self.commands.iter().enumerate().any(|(i, f)| {
                (f.at_ms - i as f64 * self.step_ms).abs() > 1e-6
                    || f.requested_pwm.abs() > 1.0
                    || f.plant.left_pwm.abs() > 1.0
                    || f.plant.right_pwm.abs() > 1.0
            })
        {
            return Err("Invalid projected camera trace bounds or timing".into());
        }
        Ok(())
    }

    pub fn final_cross_track_error(&self, course: &SimulationCourse) -> f64 {
        let segments: Vec<_> = kart_core::closed_segments(&course.path).collect();
        project_to_path(self.final_pose, &segments, None).1
    }
}
