use super::*;
use crate::buwizz::Feedback;
use nalgebra::{SMatrix, SVector};

type Covariance = SMatrix<f64, 3, 3>;
type StateVector = SVector<f64, 3>;

const CAMERA_POSITION_STD_M: f64 = 0.02;
const CAMERA_YAW_STD_RAD: f64 = 0.05;
pub use crate::planner::{follow, TrajectoryPlanner};

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Target {
    /// Signed target speed; negative values request reverse travel.
    pub speed: f64,
    /// Front steering angle in radians. `DriveModel::max_steer` bounds the minimum radius.
    pub steering: f64,
}

/// Signed encoder counts after applying the steering centre calibration.
#[derive(Clone, Copy)]
pub struct Odometry {
    pub drive_ticks: i32,
    pub steering_ticks: i32,
    pub healthy: bool,
}

pub struct Tracker {
    pose: Option<Pose>,
    covariance: Option<Covariance>,
    state_time: Option<f64>,
    previous: Option<(i32, f64)>,
    seen: Option<f64>,
    blind_distance: f64,
    velocity_mps: Option<f64>,
}

impl Default for Tracker {
    fn default() -> Self {
        Self {
            pose: None,
            covariance: None,
            state_time: None,
            previous: None,
            seen: None,
            blind_distance: 0.0,
            velocity_mps: None,
        }
    }
}

impl Tracker {
    pub fn observe(&mut self, pose: Pose, time: f64) {
        if !time.is_finite() || ![pose.x, pose.y, pose.yaw].into_iter().all(f64::is_finite) {
            return;
        }

        let measurement = StateVector::new(pose.x, pose.y, wrap_angle(pose.yaw));
        let lag_ms = self
            .state_time
            .map_or(0.0, |state_time| (state_time - time).max(0.0));
        let age_scale = 1.0 + lag_ms / 250.0;
        let measurement_covariance = Covariance::from_diagonal(&StateVector::new(
            (CAMERA_POSITION_STD_M * age_scale).powi(2),
            (CAMERA_POSITION_STD_M * age_scale).powi(2),
            (CAMERA_YAW_STD_RAD * age_scale).powi(2),
        ));

        if let (Some(estimate), Some(covariance)) = (self.pose, self.covariance) {
            let state = StateVector::new(estimate.x, estimate.y, estimate.yaw);
            let mut innovation = measurement - state;
            innovation[2] = wrap_angle(innovation[2]);
            let innovation_covariance = covariance + measurement_covariance;
            let Some(inverse) = innovation_covariance.try_inverse() else {
                return;
            };
            // Reject gross tag-pose outliers rather than snapping the kart to a bad solve.
            if innovation.dot(&(inverse * innovation)) > 16.27 {
                return;
            }
            let gain = covariance * inverse;
            let corrected = state + gain * innovation;
            let identity = Covariance::identity();
            // Joseph form keeps the covariance symmetric and positive under roundoff.
            let residual_gain = identity - gain;
            let corrected_covariance = residual_gain * covariance * residual_gain.transpose()
                + gain * measurement_covariance * gain.transpose();
            self.pose = Some(Pose {
                x: corrected[0],
                y: corrected[1],
                yaw: wrap_angle(corrected[2]),
            });
            self.covariance = Some((corrected_covariance + corrected_covariance.transpose()) * 0.5);
        } else {
            self.pose = Some(Pose {
                x: measurement[0],
                y: measurement[1],
                yaw: measurement[2],
            });
            self.covariance = Some(measurement_covariance);
        }

        self.state_time = Some(self.state_time.map_or(time, |last| last.max(time)));
        self.seen = Some(self.seen.map_or(time, |last| last.max(time)));
        if lag_ms == 0.0 {
            self.blind_distance = 0.0;
        }
    }

    pub fn update(&mut self, sample: Odometry, time: f64, rig: &DriveModel) {
        let prev = self.previous.replace((sample.drive_ticks, time));
        let Some((ticks, last_time)) = prev else {
            self.state_time = Some(time);
            return;
        };
        let dt = (time - last_time) / 1000.;
        let ds = sample.drive_ticks.wrapping_sub(ticks) as f64 * rig.metres_per_tick;
        if !sample.healthy || !(0.0..=0.3).contains(&dt) || ds.abs() > 0.01 + 3. * rig.speed * dt {
            self.pose = None;
            self.covariance = None;
            self.velocity_mps = None;
            self.state_time = Some(time);
            return;
        }

        let measured_velocity = ds / dt.max(1e-6);
        self.velocity_mps = Some(match self.velocity_mps {
            Some(previous) => previous * 0.5 + measured_velocity * 0.5,
            None => measured_velocity,
        });
        self.blind_distance += ds.abs();

        if let (Some(p), Some(covariance)) = (self.pose, self.covariance) {
            let angle = (sample.steering_ticks as f64 * rig.steering_rad_per_tick)
                .clamp(-rig.max_steer, rig.max_steer);
            let turn = ds * angle.tan() / rig.wheelbase;
            let middle_yaw = p.yaw + turn * 0.5;
            let predicted = Pose {
                x: p.x + ds * middle_yaw.cos(),
                y: p.y + ds * middle_yaw.sin(),
                yaw: wrap_angle(p.yaw + turn),
            };
            let mut transition = Covariance::identity();
            transition[(0, 2)] = -ds * middle_yaw.sin();
            transition[(1, 2)] = ds * middle_yaw.cos();
            let distance_noise = 0.001 + 0.03 * ds.abs();
            let heading_noise = 0.002 + 0.05 * turn.abs();
            let process_noise = Covariance::from_diagonal(&StateVector::new(
                distance_noise.powi(2),
                distance_noise.powi(2),
                heading_noise.powi(2),
            ));
            self.pose = Some(predicted);
            let predicted_covariance =
                transition * covariance * transition.transpose() + process_noise;
            self.covariance = Some((predicted_covariance + predicted_covariance.transpose()) * 0.5);
        }
        self.state_time = Some(time);
    }

    pub fn velocity_mps(&self) -> Option<f64> {
        self.velocity_mps
    }

    pub fn estimate(&self, now: f64, rig: &DriveModel) -> Option<Pose> {
        let age = now - self.seen?;
        let feedback_age = now - self.previous?.1;
        if !(0.0..=250.).contains(&feedback_age) || age < 0. {
            return None;
        }
        if age <= 180.
            || (age <= 800.
                && rig.max_blind_distance > 0.
                && self.blind_distance < rig.max_blind_distance)
        {
            self.pose
        } else {
            None
        }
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
    pub centre: i32,
    pub events: Vec<Event>,
}
