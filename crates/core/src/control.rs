use super::*;
use crate::buwizz::Feedback;
use nalgebra::{SMatrix, SVector};

type Covariance = SMatrix<f64, 3, 3>;
type StateVector = SVector<f64, 3>;

const CAMERA_POSITION_STD_M: f64 = 0.02;
const CAMERA_YAW_STD_RAD: f64 = 0.05;
const MIN_SHIFT_SPEED_MPS: f64 = 0.02;
const SHIFT_STOP_HOLD_MS: f64 = 100.0;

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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Gear {
    Forward,
    Reverse,
}

#[derive(Clone, Copy, Debug)]
enum PlannerPhase {
    Forward,
    StoppingForReverse { stopped_since_ms: Option<f64> },
    Reverse { distance_m: f64 },
    StoppingForForward { stopped_since_ms: Option<f64> },
}

/// Receding-horizon path planner. `max_steer` defines its minimum turn radius;
/// when the forward checkpoint has no feasible bounded-curvature arc, it stops,
/// backs along the course for a short recovery distance, stops again, and replans.
pub struct TrajectoryPlanner {
    phase: PlannerPhase,
    last_time_ms: Option<f64>,
}

impl Default for TrajectoryPlanner {
    fn default() -> Self {
        Self {
            phase: PlannerPhase::Forward,
            last_time_ms: None,
        }
    }
}

impl TrajectoryPlanner {
    pub fn command(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        measured_speed_mps: Option<f64>,
        now_ms: f64,
    ) -> Target {
        let dt_s = self
            .last_time_ms
            .map_or(0.0, |last| ((now_ms - last) / 1000.0).clamp(0.0, 0.3));
        self.last_time_ms = Some(now_ms);
        let measured_speed_mps = measured_speed_mps.filter(|value| value.is_finite());
        let speed = measured_speed_mps.unwrap_or(0.0);
        let stop = Target {
            speed: 0.0,
            steering: 0.0,
        };

        match self.phase {
            PlannerPhase::Forward => {
                if let Some(target) = pursuit(course, pose, Gear::Forward) {
                    return target;
                }
                if pursuit(course, pose, Gear::Reverse).is_some() {
                    self.phase = PlannerPhase::StoppingForReverse {
                        stopped_since_ms: None,
                    };
                }
                stop
            }
            PlannerPhase::StoppingForReverse {
                mut stopped_since_ms,
            } => {
                if measured_speed_mps.is_none() || speed.abs() > MIN_SHIFT_SPEED_MPS {
                    stopped_since_ms = None;
                } else if let Some(since) = stopped_since_ms {
                    if now_ms - since >= SHIFT_STOP_HOLD_MS {
                        self.phase = PlannerPhase::Reverse { distance_m: 0.0 };
                        if let Some(mut target) = pursuit(course, pose, Gear::Reverse) {
                            target.speed = -target.speed.abs();
                            return target;
                        }
                        return stop;
                    }
                } else {
                    stopped_since_ms = Some(now_ms);
                }
                self.phase = PlannerPhase::StoppingForReverse { stopped_since_ms };
                stop
            }
            PlannerPhase::Reverse { mut distance_m } => {
                distance_m += speed.abs() * dt_s;
                let recovery_distance = course.drive.lookahead.max(course.drive.wheelbase);
                if distance_m >= recovery_distance {
                    self.phase = PlannerPhase::StoppingForForward {
                        stopped_since_ms: None,
                    };
                    return stop;
                }
                if let Some(mut target) = pursuit(course, pose, Gear::Reverse) {
                    target.speed = -target.speed.abs();
                    self.phase = PlannerPhase::Reverse { distance_m };
                    target
                } else {
                    self.phase = PlannerPhase::StoppingForForward {
                        stopped_since_ms: None,
                    };
                    stop
                }
            }
            PlannerPhase::StoppingForForward {
                mut stopped_since_ms,
            } => {
                if measured_speed_mps.is_none() || speed.abs() > MIN_SHIFT_SPEED_MPS {
                    stopped_since_ms = None;
                } else if let Some(since) = stopped_since_ms {
                    if now_ms - since >= SHIFT_STOP_HOLD_MS {
                        self.phase = PlannerPhase::Forward;
                        return stop;
                    }
                } else {
                    stopped_since_ms = Some(now_ms);
                }
                self.phase = PlannerPhase::StoppingForForward { stopped_since_ms };
                stop
            }
        }
    }
}

/// Return one feasible pure-pursuit checkpoint for the requested travel gear.
fn pursuit(c: Track<'_>, p: Pose, gear: Gear) -> Option<Target> {
    let n = c.path.len();
    if n < 3 {
        return None;
    }
    let mut best = f64::INFINITY;
    let mut nearest = (0, 0.);
    let mut perimeter = 0.;
    for i in 0..n {
        let a = c.path[i];
        let b = c.path[(i + 1) % n];
        let dx = b[0] - a[0];
        let dy = b[1] - a[1];
        let len = dx.hypot(dy);
        if len < 0.001 {
            return None;
        }
        perimeter += len;
        let t = (((p.x - a[0]) * dx + (p.y - a[1]) * dy) / (len * len)).clamp(0., 1.);
        let error = (p.x - a[0] - dx * t).hypot(p.y - a[1] - dy * t);
        if error < best {
            best = error;
            nearest = (i, t)
        }
    }
    if best > (c.lane_width - c.drive.kart_width) / 2. {
        return None;
    }
    let max_curvature = c.drive.max_steer.tan() / c.drive.wheelbase;
    let max_lookahead = (c.drive.lookahead * 4.0).min(perimeter * 0.25);
    let steps = 24;
    for step in 0..=steps {
        let lookahead =
            c.drive.lookahead + (max_lookahead - c.drive.lookahead) * step as f64 / steps as f64;
        let target = point_along_path(c, nearest, lookahead, gear == Gear::Forward)?;
        let dx = target[0] - p.x;
        let dy = target[1] - p.y;
        let local_x = dx * p.yaw.cos() + dy * p.yaw.sin();
        let local_y = -dx * p.yaw.sin() + dy * p.yaw.cos();
        let in_travel_direction = match gear {
            Gear::Forward => local_x > 0.02,
            Gear::Reverse => local_x < -0.02,
        };
        let distance_squared = dx * dx + dy * dy;
        if !in_travel_direction || distance_squared < 1e-8 {
            continue;
        }
        let curvature = 2.0 * local_y / distance_squared;
        if curvature.abs() <= max_curvature {
            return Some(Target {
                speed: c.drive.speed,
                steering: (c.drive.wheelbase * curvature).atan(),
            });
        }
    }
    None
}

/// Pure-pursuit convenience for callers that only support forward motion.
pub fn follow(c: Track<'_>, p: Pose) -> Option<Target> {
    pursuit(c, p, Gear::Forward)
}

fn point_along_path(
    course: Track<'_>,
    (mut index, mut fraction): (usize, f64),
    mut distance: f64,
    forward: bool,
) -> Option<[f64; 2]> {
    let count = course.path.len();
    for _ in 0..=count {
        let a = course.path[index];
        let b = course.path[(index + 1) % count];
        let length = (b[0] - a[0]).hypot(b[1] - a[1]);
        if length < 0.001 {
            return None;
        }
        let available = if forward {
            length * (1.0 - fraction)
        } else {
            length * fraction
        };
        if distance <= available {
            let next_fraction = if forward {
                fraction + distance / length
            } else {
                fraction - distance / length
            };
            return Some([
                a[0] + (b[0] - a[0]) * next_fraction,
                a[1] + (b[1] - a[1]) * next_fraction,
            ]);
        }
        distance -= available;
        if forward {
            index = (index + 1) % count;
            fraction = 0.0;
        } else {
            index = (index + count - 1) % count;
            fraction = 1.0;
        }
    }
    None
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
