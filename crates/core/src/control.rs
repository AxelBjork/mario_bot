use super::*;
mod session;
mod tracker;
pub use crate::planner::{follow, RecoveryDistances, TrajectoryPlanner};
use crate::planner::{DEFAULT_COMMAND_DELAY_S, STOP};
pub use session::{Event, ReplayTick, Session};
pub use tracker::PoseTracker;

pub const POSE_DEADLINE_MS: f64 = 250.0;
const MAX_PREDICTION_MS: f64 = 100.0;

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Target {
    /// Signed target speed; negative values request reverse travel.
    pub speed: f64,
    /// Front steering angle in radians. `DriveModel::max_steer` bounds the minimum radius.
    pub steering: SteeringRadians,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(transparent)]
pub struct SteeringRadians(pub f64);

/// Milliseconds on a single monotonic session clock, including fractional ticks.
#[derive(Debug, Copy, Clone, PartialEq, PartialOrd, Serialize, Deserialize)]
#[serde(try_from = "f64")]
pub struct TimestampMs(f64);

impl TimestampMs {
    pub fn get(self) -> f64 {
        self.0
    }
}

impl TryFrom<f64> for TimestampMs {
    type Error = &'static str;
    fn try_from(value: f64) -> Result<Self, Self::Error> {
        if value.is_finite() && value >= 0.0 {
            Ok(Self(value))
        } else {
            Err("Expected finite non-negative session time in milliseconds")
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ControllerConfig {
    pub command_delay_s: f64,
    /// Only simulation and offline replay may declare free space for reversing.
    pub simulated_recovery: Option<SimulatedRecovery>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SimulatedRecovery {
    pub clearance_m: f64,
    pub distances: RecoveryDistances,
}

impl Default for ControllerConfig {
    fn default() -> Self {
        Self {
            command_delay_s: DEFAULT_COMMAND_DELAY_S,
            simulated_recovery: None,
        }
    }
}

impl ControllerConfig {
    fn planner(&self) -> Result<TrajectoryPlanner, &'static str> {
        if !self.command_delay_s.is_finite() || self.command_delay_s < 0.0 {
            return Err("Invalid command delay");
        }
        let mut planner = TrajectoryPlanner::default().with_command_delay_s(self.command_delay_s);
        if let Some(sim) = &self.simulated_recovery {
            if !(0.25..=3.0).contains(&sim.clearance_m) || !sim.distances.valid() {
                return Err("Invalid simulated recovery parameters");
            }
            planner = planner
                .with_simulated_recovery(sim.clearance_m)
                .with_recovery_distances(sim.distances.clone());
        }
        Ok(planner)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ControlState {
    Disarmed,
    Armed,
    TrackingLost,
    Fault,
    Stopped,
}

#[derive(Debug)]
pub struct ControlOutput {
    pub state: ControlState,
    pub target: Target,
    pub estimated_pose: Option<Pose>,
    pub speed_mps: f64,
    pub recovering: bool,
    pub rejoined_station_m: Option<f64>,
}

/// Deterministic control loop. The caller supplies the clock and measurements.
/// A new arm always discards old motion, path progress and reversal state.
pub struct Controller {
    drive: DriveModel,
    path: Vec<WorldPoint>,
    lane_width: f64,
    config: ControllerConfig,
    planner: TrajectoryPlanner,
    tracker: PoseTracker,
    state: ControlState,
    armed_at: TimestampMs,
    last_time: TimestampMs,
}

impl Controller {
    pub fn new(track: Track<'_>, config: ControllerConfig) -> Result<Self, &'static str> {
        track.perimeter()?;
        if !track.drive.valid() {
            return Err("Invalid drive model");
        }
        Ok(Self {
            drive: *track.drive,
            path: track.path.to_vec(),
            lane_width: track.lane_width,
            planner: config.planner()?,
            config,
            tracker: PoseTracker::default(),
            state: ControlState::Disarmed,
            armed_at: TimestampMs(0.),
            last_time: TimestampMs(0.),
        })
    }

    fn advance_clock(&mut self, now: TimestampMs) -> bool {
        if now < self.last_time {
            self.state = ControlState::Fault;
            return false;
        }
        self.last_time = now;
        true
    }

    pub fn arm(&mut self, now: TimestampMs) -> Result<(), &'static str> {
        if !self.advance_clock(now) {
            return Err("Arm time moved backwards");
        }
        if self.state == ControlState::Armed {
            return Err("Controller already armed");
        }
        self.planner = self.config.planner()?;
        self.planner.prepare(Track {
            path: &self.path,
            drive: &self.drive,
            lane_width: self.lane_width,
        });
        self.tracker = PoseTracker::default();
        self.armed_at = now;
        self.state = ControlState::Armed;
        Ok(())
    }

    pub fn stop(&mut self, now: TimestampMs) {
        if self.advance_clock(now) {
            self.state = ControlState::Stopped;
        }
    }

    pub fn fault(&mut self, now: TimestampMs) {
        self.advance_clock(now);
        self.state = ControlState::Fault;
    }

    fn check_deadline(&mut self, now: TimestampMs) {
        let last = self.tracker.captured_ms().unwrap_or(self.armed_at.0);
        if self.advance_clock(now)
            && self.state == ControlState::Armed
            && now.0 - last >= POSE_DEADLINE_MS
        {
            self.state = ControlState::TrackingLost;
        }
    }

    pub fn observe(&mut self, now: TimestampMs, captured: TimestampMs, pose: Pose) -> bool {
        // Check before accepting the frame, even when there were no intervening ticks.
        self.check_deadline(now);
        self.state == ControlState::Armed
            && captured >= self.armed_at
            && self.tracker.observe(pose, captured.0, now.0, self.drive)
    }

    pub fn tick(&mut self, now: TimestampMs) -> ControlOutput {
        self.check_deadline(now);
        self.plan(
            now,
            self.tracker.estimate(now.0),
            self.tracker.speed_mps(),
            self.tracker.observed_motion_mps(now.0),
        )
    }

    /// Fast simulation bypasses the camera, filter and visual deadline.
    pub fn tick_ground_truth(
        &mut self,
        now: TimestampMs,
        pose: Pose,
        speed_mps: f64,
    ) -> ControlOutput {
        self.advance_clock(now);
        if ![pose.x, pose.y, pose.yaw, speed_mps]
            .into_iter()
            .all(f64::is_finite)
        {
            self.fault(now);
        }
        self.plan(now, Some(pose), speed_mps, None)
    }

    fn plan(
        &mut self,
        now: TimestampMs,
        pose: Option<Pose>,
        speed: f64,
        motion: Option<f64>,
    ) -> ControlOutput {
        let pose = pose.filter(|_| self.state == ControlState::Armed);
        let target = pose.map_or(STOP, |pose| {
            let track = Track {
                path: &self.path,
                drive: &self.drive,
                lane_width: self.lane_width,
            };
            self.planner
                .command_prepared(track, pose, Some(speed), motion, now.0)
        });
        ControlOutput {
            state: self.state,
            target,
            estimated_pose: pose,
            speed_mps: speed,
            recovering: pose.is_some() && self.planner.recovering(),
            rejoined_station_m: self.planner.take_rejoined_station(),
        }
    }
}

#[cfg(test)]
mod tests;
