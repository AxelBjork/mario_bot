use super::*;
use crate::buwizz::Feedback;
pub use crate::planner::{follow, RecoveryDistances, TrajectoryPlanner};

pub const POSE_DEADLINE_MS: f64 = 250.0;
const MAX_PREDICTION_MS: f64 = 100.0;

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Target {
    /// Signed target speed; negative values request reverse travel.
    pub speed: f64,
    /// Front steering angle in radians. `DriveModel::max_steer` bounds the minimum radius.
    pub steering: f64,
}

/// Estimate motion from successive absolute rear-axle poses.
#[derive(Default)]
pub struct PoseTracker {
    last: Option<(Pose, f64)>,
    speed_mps: f64,
    turn_rad_s: f64,
    observed_motion_mps: Option<f64>,
}

impl PoseTracker {
    pub fn observe(&mut self, pose: Pose, captured_ms: f64, now_ms: f64, rig: DriveModel) -> bool {
        if !(0.0..POSE_DEADLINE_MS).contains(&(now_ms - captured_ms))
            || ![pose.x, pose.y, pose.yaw].into_iter().all(f64::is_finite)
        {
            return false;
        }
        if let Some((last, last_ms)) = self.last {
            let dt = (captured_ms - last_ms) / 1000.0;
            if dt <= 0.0 {
                return false;
            }
            let dx = pose.x - last.x;
            let dy = pose.y - last.y;
            let turn = wrap_angle(pose.yaw - last.yaw);
            let max_turn_rate = rig.speed * rig.max_steer.tan() / rig.wheelbase;
            let displacement = dx.hypot(dy);
            if displacement > 0.025 + 2.0 * rig.speed * dt
                || turn.abs() > 0.18 + 2.0 * max_turn_rate * dt
            {
                return false;
            }
            let (sin, cos) = (last.yaw + turn / 2.0).sin_cos();
            let raw_speed = ((dx * cos + dy * sin) / dt).clamp(-1.5 * rig.speed, 1.5 * rig.speed);
            self.observed_motion_mps = (dt <= 0.2).then_some(displacement / dt);
            self.speed_mps = (self.speed_mps + raw_speed) / 2.0;
            self.turn_rad_s =
                (self.turn_rad_s + (turn / dt).clamp(-max_turn_rate, max_turn_rate)) / 2.0;
        }
        self.last = Some((pose, captured_ms));
        true
    }

    pub fn captured_ms(&self) -> Option<f64> {
        self.last.map(|(_, at_ms)| at_ms)
    }

    pub fn speed_mps(&self) -> f64 {
        self.speed_mps
    }

    /// Recent displacement magnitude for confirming a stop without the signed
    /// speed filter's settling lag.
    pub fn observed_motion_mps(&self, now_ms: f64) -> Option<f64> {
        let age_ms = now_ms - self.captured_ms()?;
        self.observed_motion_mps
            .filter(|_| (0.0..=120.0).contains(&age_ms))
    }

    pub fn estimate(&self, now_ms: f64) -> Option<Pose> {
        let (last, captured_ms) = self.last?;
        let age_ms = now_ms - captured_ms;
        if !(0.0..POSE_DEADLINE_MS).contains(&age_ms) {
            return None;
        }
        let dt = age_ms.min(MAX_PREDICTION_MS) / 1000.0;
        let turn = self.turn_rad_s * dt;
        let distance = self.speed_mps * dt;
        let (sin, cos) = (last.yaw + turn * 0.5).sin_cos();
        Some(Pose {
            x: last.x + distance * cos,
            y: last.y + distance * sin,
            yaw: wrap_angle(last.yaw + turn),
        })
    }
}

fn wrap_angle(angle: f64) -> f64 {
    angle.sin().atan2(angle.cos())
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Event {
    Vision {
        at: f64,
        captured: f64,
        tags: Vec<Tag>,
    },
    Feedback {
        at: f64,
        data: Feedback,
    },
    Tick {
        at: f64,
        target: Option<Target>,
    },
    Stop {
        at: f64,
        reason: String,
    },
    Write {
        at: f64,
        speed: i32,
        steering: i32,
    },
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Session {
    pub course: Course,
    pub events: Vec<Event>,
}
