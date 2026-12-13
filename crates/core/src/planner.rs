use crate::{control::Target, DriveModel, Pose, Track};

mod maneuver;
mod path;
mod pursuit;
use maneuver::{Entry, FirstLeg, Maneuver, ManeuverTick, Motion, Step as RecoveryStep};
use path::{ClosedPath, Projection};
use pursuit::{corner_speed_limit, forward_target, target};

const MIN_SHIFT_SPEED_MPS: f64 = 0.025;
const SHIFT_STOP_HOLD_MS: f64 = 180.0;
const FORWARD_BLOCK_HOLD_MS: f64 = 240.0;
const FORWARD_CLEAR_HOLD_MS: f64 = 180.0;
pub(crate) const DEFAULT_COMMAND_DELAY_S: f64 = 0.08;
const REJOIN_START_SPEED_MPS: f64 = 0.30;
const REJOIN_ACCEL_MPS2: f64 = 1.0;

pub(crate) const STOP: Target = Target {
    speed: 0.0,
    steering: crate::control::SteeringRadians(0.0),
};

#[derive(Default)]
enum Phase {
    #[default]
    Forward,
    CheckingRecovery {
        blocked_since_ms: f64,
        stationary_since_ms: Option<f64>,
        forward_since_ms: Option<f64>,
    },
    ApproachingRecovery {
        origin: Pose,
        since_ms: f64,
        require_full_turn: bool,
    },
    Recovery(Maneuver),
    Blocked,
}

/// Closed-path tracking with an optional free-space maneuver for simulation.
/// Changing the course resets the projection and gear state.
pub struct TrajectoryPlanner {
    path: Option<ClosedPath>,
    station: Option<f64>,
    phase: Phase,
    last_time_ms: Option<f64>,
    estimated_curvature: f64,
    last_recovery_station: Option<f64>,
    rejoined_station: Option<f64>,
    recovery_exit_station: Option<f64>,
    command_delay_s: f64,
    simulated_clearance_m: Option<f64>,
    recovery_distances: Option<RecoveryDistances>,
}

/// Sampled distance travelled before opposing drive brings the vehicle to rest.
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
pub struct RecoveryDistances {
    pub speed_step_mps: f64,
    pub reversal_m: [f64; 21],
}

impl RecoveryDistances {
    pub(crate) fn valid(&self) -> bool {
        self.speed_step_mps.is_finite()
            && self.speed_step_mps > 0.0
            && self
                .reversal_m
                .iter()
                .all(|distance| distance.is_finite() && *distance >= 0.0)
    }
    fn at_speed(&self, speed: f64) -> f64 {
        let samples = &self.reversal_m;
        let bin = (speed.abs() / self.speed_step_mps).clamp(0.0, (samples.len() - 1) as f64);
        let i = bin.floor() as usize;
        let next = samples[(i + 1).min(samples.len() - 1)];
        samples[i] + (next - samples[i]) * bin.fract()
    }
}

impl Default for TrajectoryPlanner {
    fn default() -> Self {
        Self {
            path: None,
            station: None,
            phase: Phase::Forward,
            last_time_ms: None,
            estimated_curvature: 0.0,
            last_recovery_station: None,
            rejoined_station: None,
            recovery_exit_station: None,
            command_delay_s: DEFAULT_COMMAND_DELAY_S,
            simulated_clearance_m: None,
            recovery_distances: None,
        }
    }
}

impl TrajectoryPlanner {
    /// Compensate for known transport delay in the approach speed profile.
    pub fn with_command_delay_s(mut self, delay_s: f64) -> Self {
        if delay_s.is_finite() && delay_s >= 0.0 {
            self.command_delay_s = delay_s;
        }
        self
    }

    /// Enable off-lane recovery inside a declared obstacle-free simulation disk.
    /// The disk is centred on the rear axle when planning the maneuver. The default
    /// planner assumes no such clearance.
    pub fn with_simulated_recovery(mut self, clearance_radius_m: f64) -> Self {
        self.simulated_clearance_m = (0.25..=3.0)
            .contains(&clearance_radius_m)
            .then_some(clearance_radius_m);
        self
    }

    pub fn with_recovery_distances(mut self, distances: RecoveryDistances) -> Self {
        if distances.valid() {
            self.recovery_distances = Some(distances);
        }
        self
    }

    fn reversal_distance(&self, speed: f64) -> f64 {
        self.recovery_distances.as_ref().map_or_else(
            || speed.abs() * self.command_delay_s + speed * speed / 2.0,
            |table| table.at_speed(speed),
        )
    }

    /// True while preparing or executing a recovery maneuver.
    pub fn recovering(&self) -> bool {
        matches!(
            self.phase,
            Phase::CheckingRecovery { .. } | Phase::ApproachingRecovery { .. } | Phase::Recovery(_)
        )
    }

    /// Return the verified downstream arclength once after re-entering the lane.
    pub fn take_rejoined_station(&mut self) -> Option<f64> {
        self.rejoined_station.take()
    }

    pub fn command(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        measured_speed_mps: Option<f64>,
        now_ms: f64,
    ) -> Target {
        self.command_with_observed_motion(course, pose, measured_speed_mps, None, now_ms)
    }

    /// When available, use fresh pose displacement for the reversal check.
    /// The signed, smoothed speed continues to guide tracking and braking.
    pub fn command_with_observed_motion(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        measured_speed_mps: Option<f64>,
        observed_motion_mps: Option<f64>,
        now_ms: f64,
    ) -> Target {
        if self
            .path
            .as_ref()
            .is_none_or(|path| path.points != course.path)
        {
            self.path = ClosedPath::new(course);
            self.station = None;
            self.phase = Phase::Forward;
            self.last_recovery_station = None;
            self.rejoined_station = None;
            self.recovery_exit_station = None;
            self.estimated_curvature = 0.0;
        }
        self.command_prepared(
            course,
            pose,
            measured_speed_mps,
            observed_motion_mps,
            now_ms,
        )
    }

    /// The controller owns a fixed track for the duration of a run.
    pub(crate) fn prepare(&mut self, course: Track<'_>) {
        self.path = ClosedPath::new(course);
    }

    pub(crate) fn command_prepared(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        measured_speed_mps: Option<f64>,
        observed_motion_mps: Option<f64>,
        now_ms: f64,
    ) -> Target {
        if ![pose.x, pose.y, pose.yaw, now_ms]
            .into_iter()
            .all(f64::is_finite)
        {
            return STOP;
        }
        let dt_s = self.last_time_ms.map_or(0.0, |previous| {
            ((now_ms - previous) / 1000.0).clamp(0.0, 0.3)
        });
        self.last_time_ms = Some(now_ms);
        let measured = measured_speed_mps.filter(|value| value.is_finite());
        let speed = measured.unwrap_or(0.0);
        let Some(path) = self.path.as_ref() else {
            return STOP;
        };

        let motion = measured.map(|speed| Motion {
            signed_speed_mps: speed,
            observed_speed_mps: observed_motion_mps
                .filter(|value| value.is_finite() && *value >= 0.0)
                .unwrap_or_else(|| speed.abs()),
        });
        if matches!(self.phase, Phase::Recovery(_)) {
            return self.execute_recovery(course, pose, motion, now_ms);
        }
        if matches!(self.phase, Phase::Blocked) {
            return STOP;
        }
        let Some(projection) = path.project(pose, self.station, speed * dt_s) else {
            return STOP;
        };
        self.station = Some(projection.station);
        let speed = speed.max(0.0);
        let unturnable_corner = path.unturnable_corner_ahead(course, projection.station, speed);
        let forward = if unturnable_corner {
            None
        } else {
            forward_target(
                path,
                course,
                pose,
                projection,
                speed,
                self.estimated_curvature,
                self.command_delay_s,
            )
        };
        let (blocked_since_ms, previous_stop, previous_forward) = match self.phase {
            Phase::Forward => {
                if let Some(target) = forward {
                    return self.track_forward(course.drive, projection, dt_s, target);
                }
                // Edited loops can run out of steering over several small
                // segments. Try a rolling entry whenever pursuit is blocked
                // and a moving kart has declared recovery clearance.
                if self.simulated_clearance_m.is_some()
                    && motion.is_some_and(|motion| motion.signed_speed_mps > MIN_SHIFT_SPEED_MPS)
                    && self
                        .last_recovery_station
                        .is_none_or(|last| projection.station - last >= 0.26)
                {
                    self.phase = Phase::ApproachingRecovery {
                        origin: pose,
                        since_ms: now_ms,
                        require_full_turn: unturnable_corner
                            || path.sharp_corner_near(projection.station, course.drive.lookahead),
                    };
                    return self.approach_recovery(course, pose, projection, motion, now_ms);
                }
                self.estimated_curvature = 0.0;
                self.recovery_exit_station = None;
                (now_ms, None, None)
            }
            Phase::ApproachingRecovery {
                require_full_turn, ..
            } => {
                if !require_full_turn {
                    if let Some(target) = forward {
                        self.phase = Phase::Forward;
                        return self.track_forward(course.drive, projection, dt_s, target);
                    }
                }
                return self.approach_recovery(course, pose, projection, motion, now_ms);
            }
            Phase::CheckingRecovery {
                blocked_since_ms,
                stationary_since_ms,
                forward_since_ms,
            } => (blocked_since_ms, stationary_since_ms, forward_since_ms),
            _ => return STOP,
        };

        let Some(radius) = self.simulated_clearance_m else {
            return STOP;
        };
        let stationary_since_ms = stopped_since(previous_stop, measured, now_ms);
        let forward_since_ms = forward.map(|_| previous_forward.unwrap_or(now_ms));
        if now_ms - blocked_since_ms >= FORWARD_BLOCK_HOLD_MS
            && stop_held(stationary_since_ms, now_ms)
        {
            if let Some(target) = forward.filter(|_| {
                forward_since_ms.is_some_and(|since| now_ms - since >= FORWARD_CLEAR_HOLD_MS)
            }) {
                self.phase = Phase::Forward;
                return target;
            }
            if self
                .last_recovery_station
                .is_some_and(|station| projection.station - station < 0.26)
            {
                // A failed local retry does not replenish the recovery budget.
                self.phase = Phase::Blocked;
                return STOP;
            }
            self.last_recovery_station = Some(projection.station);
            let sharp_turn = path.sharp_corner_near(projection.station, course.drive.lookahead);
            let entry = Entry {
                start: pose,
                station: projection.station,
                clearance_radius: radius,
                require_full_turn: unturnable_corner || sharp_turn,
                now_ms,
            };
            self.phase = match Maneuver::plan(path, course.drive, entry, FirstLeg::Forward) {
                Some(maneuver) => Phase::Recovery(maneuver),
                None => Phase::Blocked,
            };
        } else {
            self.phase = Phase::CheckingRecovery {
                blocked_since_ms,
                stationary_since_ms,
                forward_since_ms,
            };
        }
        STOP
    }

    fn track_forward(
        &mut self,
        model: &DriveModel,
        projection: Projection,
        dt_s: f64,
        mut target: Target,
    ) -> Target {
        if let Some(exit) = self.recovery_exit_station {
            let travelled = (projection.station - exit).max(0.0);
            let pace =
                (REJOIN_START_SPEED_MPS.powi(2) + 2.0 * REJOIN_ACCEL_MPS2 * travelled).sqrt();
            if pace < model.speed {
                target.speed = target.speed.min(pace);
            } else {
                self.recovery_exit_station = None;
            }
        }
        let commanded = target.steering.0.tan() / model.wheelbase;
        let alpha = (dt_s / (self.command_delay_s + 0.12)).clamp(0.0, 1.0);
        self.estimated_curvature += alpha * (commanded - self.estimated_curvature);
        target
    }

    fn execute_recovery(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        motion: Option<Motion>,
        now_ms: f64,
    ) -> Target {
        let speed = motion.map_or(0., |m| m.signed_speed_mps);
        let reversal_distance = self.reversal_distance(speed);
        let path = self.path.as_ref().expect("prepared path");
        let Phase::Recovery(maneuver) = &mut self.phase else {
            return STOP;
        };
        let tick = ManeuverTick {
            pose,
            motion,
            delay_s: self.command_delay_s,
            reversal_distance_m: reversal_distance,
            now_ms,
        };
        match maneuver.command(path, course, tick) {
            RecoveryStep::Moving(command) => command,
            RecoveryStep::Rejoined(projection) => {
                self.station = Some(projection.station);
                self.rejoined_station = Some(projection.station);
                self.recovery_exit_station = Some(projection.station);
                self.estimated_curvature = 0.0;
                self.phase = Phase::Forward;
                forward_target(
                    path,
                    course,
                    pose,
                    projection,
                    speed.max(0.0),
                    0.0,
                    self.command_delay_s,
                )
                .map(|mut command| {
                    command.speed = command.speed.min(REJOIN_START_SPEED_MPS);
                    command
                })
                .unwrap_or(STOP)
            }
            RecoveryStep::Blocked => {
                self.phase = Phase::Blocked;
                STOP
            }
        }
    }
    fn approach_recovery(
        &mut self,
        course: Track<'_>,
        pose: Pose,
        projection: Projection,
        motion: Option<Motion>,
        now_ms: f64,
    ) -> Target {
        let Phase::ApproachingRecovery {
            origin,
            since_ms,
            require_full_turn,
        } = self.phase
        else {
            return STOP;
        };
        let Some(motion) = motion else {
            self.phase = Phase::Blocked;
            return STOP;
        };
        let radius = self.simulated_clearance_m.expect("recovery clearance");
        let allowance = radius - course.drive.wheelbase - course.drive.kart_width * 0.5;
        if (pose.x - origin.x).hypot(pose.y - origin.y) > allowance * 0.65
            || now_ms - since_ms > 3000.0
        {
            self.phase = Phase::Blocked;
            return STOP;
        }
        // Just after a rejoin the filtered signed speed can lag a rapid
        // acceleration. Allow the plant to slow before planning the lead.
        let entry_speed = motion.signed_speed_mps.max(motion.observed_speed_mps);
        if entry_speed <= 0.36 {
            let path = self.path.as_ref().expect("validated path");
            let braking_distance = self.reversal_distance(entry_speed);
            let reverse_lead =
                (motion.signed_speed_mps > MIN_SHIFT_SPEED_MPS).then_some((braking_distance, 0.0));
            let entry = Entry {
                start: pose,
                station: projection.station,
                clearance_radius: radius,
                require_full_turn,
                now_ms,
            };
            let route = Maneuver::plan(
                path,
                course.drive,
                entry,
                FirstLeg::Reverse { lead: reverse_lead },
            )
            .or_else(|| Maneuver::plan(path, course.drive, entry, FirstLeg::Forward));
            if let Some(mut maneuver) = route {
                let tick = ManeuverTick {
                    pose,
                    motion: Some(motion),
                    delay_s: self.command_delay_s,
                    reversal_distance_m: braking_distance,
                    now_ms,
                };
                if let RecoveryStep::Moving(command) = maneuver.command(path, course, tick) {
                    self.last_recovery_station = Some(projection.station);
                    self.phase = Phase::Recovery(maneuver);
                    return command;
                }
            }
        }
        // Keep a little more rolling speed on sampled bends, where pursuit
        // can lose steering authority before the kart has slowed.
        let approach_speed: f64 = if require_full_turn { 0.22 } else { 0.24 };
        let curvature = if require_full_turn {
            0.0
        } else {
            self.estimated_curvature
        };
        target(
            course.drive,
            approach_speed.min(course.drive.speed),
            curvature,
        )
    }
}

/// Compute a forward-only command from a fresh projection onto the course.
pub fn follow(course: Track<'_>, pose: Pose) -> Option<Target> {
    let path = ClosedPath::new(course)?;
    let projection = path.project(pose, None, 0.0)?;
    forward_target(
        &path,
        course,
        pose,
        projection,
        0.0,
        0.0,
        DEFAULT_COMMAND_DELAY_S,
    )
}

fn stopped_since(previous: Option<f64>, measured: Option<f64>, now_ms: f64) -> Option<f64> {
    measured
        .filter(|speed| speed.abs() <= MIN_SHIFT_SPEED_MPS)
        .map(|_| previous.unwrap_or(now_ms))
}

fn stop_held(start: Option<f64>, now_ms: f64) -> bool {
    start.is_some_and(|start| now_ms - start >= SHIFT_STOP_HOLD_MS)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::WorldPoint;
    use std::f64::consts::{FRAC_PI_2, PI};

    fn model() -> DriveModel {
        DriveModel {
            wheelbase: 0.248,
            kart_width: 0.277,
            speed: 0.53,
            corner_accel_mps2: DriveModel::default_corner_accel_mps2(),
            max_steer: 22.0_f64.to_radians(),
            lookahead: 0.30,
        }
    }

    fn stadium() -> Vec<WorldPoint> {
        let half_straight = 1.4;
        let radius = 0.82;
        let mut path = vec![[-half_straight, radius], [half_straight, radius]];
        for sample in 1..=24 {
            let angle = FRAC_PI_2 - PI * f64::from(sample) / 24.0;
            path.push([half_straight + radius * angle.cos(), radius * angle.sin()]);
        }
        path.push([-half_straight, -radius]);
        for sample in 1..24 {
            let angle = -FRAC_PI_2 - PI * f64::from(sample) / 24.0;
            path.push([-half_straight + radius * angle.cos(), radius * angle.sin()]);
        }
        path
    }

    #[test]
    fn slows_before_the_bend_and_holds_a_lower_corner_speed() {
        let course = Track {
            path: &stadium(),
            lane_width: 0.62,
            drive: &model(),
        };
        let straight = follow(
            course,
            Pose {
                x: 0.0,
                y: 0.82,
                yaw: 0.0,
            },
        )
        .unwrap();
        let entering_pose = Pose {
            x: 1.32,
            y: 0.82,
            yaw: 0.0,
        };
        let path = ClosedPath::new(course).unwrap();
        let entering = forward_target(
            &path,
            course,
            entering_pose,
            path.project(entering_pose, None, 0.0).unwrap(),
            course.drive.speed,
            0.0,
            DEFAULT_COMMAND_DELAY_S,
        )
        .unwrap();
        let corner = follow(
            course,
            Pose {
                x: 2.22,
                y: 0.0,
                yaw: -FRAC_PI_2,
            },
        )
        .unwrap();
        assert_eq!(straight.speed, course.drive.speed);
        assert!(straight.steering.0.abs() < 1e-8);
        assert!(straight.speed > entering.speed);
        assert!(entering.speed > corner.speed);
        assert!(corner.speed > 0.35);
        assert!((-course.drive.max_steer..-0.20).contains(&corner.steering.0));
    }

    #[test]
    fn holds_local_projection_on_nearby_branches_and_through_the_seam() {
        let course = Track {
            path: &[[-2.0, 0.0], [2.0, 0.0], [2.0, 0.10], [-2.0, 0.10]],
            lane_width: 0.62,
            drive: &model(),
        };
        let path = ClosedPath::new(course).unwrap();
        let close_to_return = Pose {
            x: 0.03,
            y: 0.09,
            yaw: 0.0,
        };
        let projection = path.project(close_to_return, Some(2.0), 0.03).unwrap();
        assert!((projection.station - 2.03).abs() < 1e-8);
        assert!((projection.error - 0.09).abs() < 1e-8);

        let after_seam = Pose {
            x: -1.95,
            y: 0.0,
            yaw: 0.0,
        };
        let projection = path
            .project(after_seam, Some(path.length - 0.03), 0.08)
            .unwrap();
        assert!((projection.station - (path.length + 0.05)).abs() < 1e-8);
    }
}
