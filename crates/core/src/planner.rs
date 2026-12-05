use crate::{control::Target, DriveModel, Pixel, Pose, Track};

mod maneuver;
use maneuver::{follow_arc, Maneuver, Motion, Step as RecoveryStep};

const MIN_SHIFT_SPEED_MPS: f64 = 0.025;
const SHIFT_STOP_HOLD_MS: f64 = 180.0;
const FORWARD_BLOCK_HOLD_MS: f64 = 240.0;
const FORWARD_CLEAR_HOLD_MS: f64 = 180.0;
const APPROACH_DECEL_MPS2: f64 = 1.0;
const DEFAULT_COMMAND_DELAY_S: f64 = 0.08;
const STEERING_LEAD_S: f64 = 0.06;
const REJOIN_START_SPEED_MPS: f64 = 0.30;
const REJOIN_ACCEL_MPS2: f64 = 1.0;

const STOP: Target = Target {
    speed: 0.0,
    steering: 0.0,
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
pub struct RecoveryDistances {
    pub speed_step_mps: f64,
    pub reversal_m: [f64; 21],
}

impl RecoveryDistances {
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
        if distances.speed_step_mps.is_finite()
            && distances.speed_step_mps > 0.0
            && distances
                .reversal_m
                .iter()
                .all(|distance| distance.is_finite() && *distance >= 0.0)
        {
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
        let Some(path) = self.path.as_ref() else {
            return STOP;
        };

        let reversal_distance = self.reversal_distance(speed);
        let motion = measured.map(|speed| Motion {
            signed_speed_mps: speed,
            observed_speed_mps: observed_motion_mps
                .filter(|value| value.is_finite() && *value >= 0.0)
                .unwrap_or_else(|| speed.abs()),
        });
        if let Phase::Recovery(maneuver) = &mut self.phase {
            match maneuver.command(
                path,
                course,
                pose,
                motion,
                self.command_delay_s,
                reversal_distance,
                now_ms,
            ) {
                RecoveryStep::Moving(command) => return command,
                RecoveryStep::Rejoined(projection) => {
                    self.station = Some(projection.station);
                    self.rejoined_station = Some(projection.station);
                    self.recovery_exit_station = Some(projection.station);
                    self.estimated_curvature = 0.0;
                    self.phase = Phase::Forward;
                    return forward_target(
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
                    .unwrap_or(STOP);
                }
                RecoveryStep::Blocked => self.phase = Phase::Blocked,
            }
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
                if let Some(mut target) = forward {
                    if let Some(exit) = self.recovery_exit_station {
                        let travelled = (projection.station - exit).max(0.0);
                        let pace = (REJOIN_START_SPEED_MPS.powi(2)
                            + 2.0 * REJOIN_ACCEL_MPS2 * travelled)
                            .sqrt();
                        if pace < course.drive.speed {
                            target.speed = target.speed.min(pace);
                        } else {
                            self.recovery_exit_station = None;
                        }
                    }
                    let commanded = target.steering.tan() / course.drive.wheelbase;
                    let alpha = (dt_s / (self.command_delay_s + 0.12)).clamp(0.0, 1.0);
                    self.estimated_curvature += alpha * (commanded - self.estimated_curvature);
                    return target;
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
            Phase::ApproachingRecovery { .. } => {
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
            self.phase = match Maneuver::plan(
                path,
                course.drive,
                pose,
                projection.station,
                radius,
                unturnable_corner || sharp_turn,
                now_ms,
                None,
                false,
            ) {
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
        if motion.signed_speed_mps <= 0.36 {
            let path = self.path.as_ref().expect("validated path");
            let braking_distance = self.reversal_distance(motion.signed_speed_mps);
            let reverse_lead =
                (motion.signed_speed_mps > MIN_SHIFT_SPEED_MPS).then_some((braking_distance, 0.0));
            let reverse_first = Maneuver::plan(
                path,
                course.drive,
                pose,
                projection.station,
                radius,
                require_full_turn,
                now_ms,
                reverse_lead,
                true,
            );
            let route = reverse_first.or_else(|| {
                Maneuver::plan(
                    path,
                    course.drive,
                    pose,
                    projection.station,
                    radius,
                    require_full_turn,
                    now_ms,
                    None,
                    false,
                )
            });
            if let Some(mut maneuver) = route {
                if let RecoveryStep::Moving(command) = maneuver.command(
                    path,
                    course,
                    pose,
                    Some(motion),
                    self.command_delay_s,
                    braking_distance,
                    now_ms,
                ) {
                    self.last_recovery_station = Some(projection.station);
                    self.phase = Phase::Recovery(maneuver);
                    return command;
                }
            }
        }
        // Keep a little more rolling speed on sampled bends, where pursuit
        // can lose steering authority before the kart has slowed.
        let approach_speed: f64 = if require_full_turn { 0.22 } else { 0.24 };
        target(course.drive, approach_speed.min(course.drive.speed), 0.0)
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

fn target(model: &DriveModel, speed: f64, curvature: f64) -> Target {
    Target {
        speed,
        steering: (model.wheelbase * curvature)
            .atan()
            .clamp(-model.max_steer, model.max_steer),
    }
}

fn corner_speed_limit(model: &DriveModel, curvature: f64) -> f64 {
    (model.corner_accel_mps2 / curvature.abs().max(1e-8)).sqrt()
}

fn forward_target(
    path: &ClosedPath,
    course: Track<'_>,
    pose: Pose,
    projection: Projection,
    speed: f64,
    last_curvature: f64,
    command_delay_s: f64,
) -> Option<Target> {
    let clearance = (course.lane_width - course.drive.kart_width) / 2.0;
    if projection.error > clearance {
        return None;
    }
    let lookahead = course.drive.lookahead + (0.14 * speed).min(0.18);
    let lead_distance = speed * (command_delay_s + STEERING_LEAD_S);
    let (steer_pose, steer_projection) = if lead_distance > 1e-4 {
        let predicted = follow_arc(pose, lead_distance, last_curvature);
        path.project(predicted, Some(projection.station), lead_distance)
            .filter(|proj| proj.error <= clearance)
            .map_or((pose, projection), |proj| (predicted, proj))
    } else {
        (pose, projection)
    };
    let curvature = pursuit(path, course, steer_pose, steer_projection, lookahead)
        .or_else(|| pursuit(path, course, pose, projection, lookahead))?;
    let preview = (lookahead * 1.5).max(speed * 0.9).min(path.length / 4.0);
    let curvature_window = (course.drive.wheelbase * 0.75)
        .clamp(0.09, 0.20)
        .min(path.length / 8.0);
    let corner_speed = |curvature| corner_speed_limit(course.drive, curvature);
    let mut limit = course.drive.speed.min(corner_speed(curvature));
    // Braking envelope from the nearest section to the farthest preview sample.
    for sample in 0..=8 {
        let distance = preview * f64::from(sample) / 8.0;
        let curvature_ahead = path.curvature(projection.station + distance, curvature_window);
        let brake_distance = (distance - speed * command_delay_s).max(0.0);
        let approach_speed = (corner_speed(curvature_ahead).powi(2)
            + 2.0 * APPROACH_DECEL_MPS2 * brake_distance)
            .sqrt();
        limit = limit.min(approach_speed);
    }
    Some(target(course.drive, limit, curvature))
}

fn pursuit(
    path: &ClosedPath,
    course: Track<'_>,
    pose: Pose,
    projection: Projection,
    lookahead: f64,
) -> Option<f64> {
    let clearance = (course.lane_width - course.drive.kart_width) / 2.0;
    if projection.error > clearance {
        return None;
    }
    let bound = course.drive.max_steer.tan() / course.drive.wheelbase;
    let minimum = (course.drive.wheelbase * 0.65).min(path.length / 5.0);
    let start = lookahead.max(minimum).min(path.length / 5.0);
    let max_lookahead = (start * 2.0).min(path.length / 4.0);
    let (sin, cos) = pose.yaw.sin_cos();
    let mut saturated = None;

    for sample in 0..=10 {
        let along = start + (max_lookahead - start) * f64::from(sample) / 10.0;
        let [x, y] = path.point(projection.station + along);
        let dx = x - pose.x;
        let dy = y - pose.y;
        let forward_distance = dx * cos + dy * sin;
        if forward_distance <= minimum * 0.1 {
            continue;
        }
        let lateral = -dx * sin + dy * cos;
        let curvature = 2.0 * lateral / (dx * dx + dy * dy);
        if curvature.abs() <= bound {
            // Increasing lookahead helps with a slightly wrong heading. Check
            // that a long checkpoint is reachable inside the immediate lane.
            if sample == 0 || arc_keeps_lane(path, pose, projection, curvature, clearance, start) {
                return Some(curvature);
            }
        } else if saturated.is_none() && curvature.abs() <= 1.35 * bound {
            saturated = Some(curvature.clamp(-bound, bound));
        }
    }

    // Understeer through a small, transient excess demand if the achievable arc
    // stays in lane. Do not select an arbitrary checkpoint across the loop.
    saturated
        .filter(|curvature| arc_keeps_lane(path, pose, projection, *curvature, clearance, start))
}

fn arc_keeps_lane(
    path: &ClosedPath,
    pose: Pose,
    projection: Projection,
    curvature: f64,
    clearance: f64,
    lookahead: f64,
) -> bool {
    for fraction in [0.35, 0.7, 1.0] {
        let travel = fraction * lookahead;
        let predicted = follow_arc(pose, travel, curvature);
        if path
            .project(predicted, Some(projection.station), travel)
            .is_none_or(|estimated| estimated.error > clearance)
        {
            return false;
        }
    }
    true
}

struct ClosedPath {
    points: Vec<Pixel>,
    segments: Vec<Segment>,
    corners: Vec<(f64, f64)>,
    length: f64,
}

struct Segment {
    start: Pixel,
    direction: Pixel,
    length: f64,
    station: f64,
}

#[derive(Clone, Copy)]
struct Projection {
    station: f64,
    error: f64,
}

impl ClosedPath {
    fn new(course: Track<'_>) -> Option<Self> {
        let length = course.perimeter().ok()?;
        let mut station = 0.0;
        let segments: Vec<_> = course
            .path
            .iter()
            .zip(course.path.iter().cycle().skip(1))
            .map(|(&a, &b)| {
                let dx = b[0] - a[0];
                let dy = b[1] - a[1];
                let length = dx.hypot(dy);
                let segment = Segment {
                    start: a,
                    direction: [dx / length, dy / length],
                    length,
                    station,
                };
                station += length;
                segment
            })
            .collect();
        let corners = segments
            .iter()
            .zip(segments.iter().cycle().skip(1))
            .filter_map(|(before, after)| {
                let [ax, ay] = before.direction;
                let [bx, by] = after.direction;
                let turn = (ax * by - ay * bx).atan2(ax * bx + ay * by).abs();
                (turn >= 0.30).then_some((after.station, turn))
            })
            .collect();
        Some(Self {
            points: course.path.to_vec(),
            segments,
            corners,
            length,
        })
    }

    fn unturnable_corner_ahead(&self, course: Track<'_>, station: f64, speed: f64) -> bool {
        let minimum_radius = course.drive.wheelbase / course.drive.max_steer.tan();
        let lane_clearance = (course.lane_width - course.drive.kart_width) * 0.5;
        let stop_window = (course.drive.lookahead * 0.8).max(0.16) + speed * 0.13;
        self.corners.iter().any(|&(corner_station, turn)| {
            let ahead = (corner_station - station).rem_euclid(self.length);
            // The nearest line under the midpoint of the tightest circular
            // fillet gives the minimum lateral room for rounding this corner.
            ahead <= stop_window && minimum_radius * (1.0 - (turn * 0.5).cos()) > lane_clearance
        })
    }

    fn sharp_corner_near(&self, station: f64, lookahead: f64) -> bool {
        self.corners.iter().any(|&(corner_station, turn)| {
            let offset = (corner_station - station + self.length * 0.5).rem_euclid(self.length)
                - self.length * 0.5;
            turn >= 1.05 && (-0.08..=lookahead.max(0.30)).contains(&offset)
        })
    }

    fn point(&self, station: f64) -> Pixel {
        let station = station.rem_euclid(self.length);
        let segment = &self.segments[self
            .segments
            .partition_point(|segment| segment.station <= station)
            - 1];
        segment.point(station - segment.station)
    }

    fn heading(&self, station: f64) -> f64 {
        let a = self.point(station - 0.045);
        let b = self.point(station + 0.045);
        (b[1] - a[1]).atan2(b[0] - a[0])
    }

    fn curvature(&self, station: f64, half_window: f64) -> f64 {
        // Sample by arc length so tighter waypoint spacing cannot increase
        // steering penalties by itself.
        let a = self.point(station - half_window);
        let b = self.point(station);
        let c = self.point(station + half_window);
        let ab = [b[0] - a[0], b[1] - a[1]];
        let bc = [c[0] - b[0], c[1] - b[1]];
        let ac = [c[0] - a[0], c[1] - a[1]];
        let chord_product = ab[0].hypot(ab[1]) * bc[0].hypot(bc[1]) * ac[0].hypot(ac[1]);
        if chord_product <= 1e-8 {
            return 0.0;
        }
        2.0 * (ab[0] * bc[1] - ab[1] * bc[0]) / chord_product
    }

    fn project(&self, pose: Pose, previous: Option<f64>, travel: f64) -> Option<Projection> {
        let expected = previous.map(|station| station + travel);
        let gate = (0.18 + travel.abs() * 0.55).min(self.length / 4.0);
        let (sin, cos) = pose.yaw.sin_cos();
        // Search only the course section reachable from the previous estimate.
        // This keeps nearby parallel lanes and the closed-course seam distinct.
        let mut best = None;
        let mut best_score = f64::INFINITY;
        let mut inspect = |segment: &Segment, offset: f64, min: f64, max: f64| {
            let start = segment.station + offset;
            let earliest = (min - start).max(0.0);
            let latest = (max - start).min(segment.length);
            if earliest > latest {
                return;
            }
            let distance = ((pose.x - segment.start[0]) * segment.direction[0]
                + (pose.y - segment.start[1]) * segment.direction[1])
                .clamp(earliest, latest);
            let [x, y] = segment.point(distance);
            let error = (pose.x - x).hypot(pose.y - y);
            let station = start + distance;
            let score = error
                + expected.map_or_else(
                    || 0.015 * (1.0 - cos * segment.direction[0] - sin * segment.direction[1]),
                    |expected| 0.015 * (station - expected).abs(),
                );
            if score < best_score {
                best = Some(Projection { station, error });
                best_score = score;
            }
        };
        if let Some(expected) = expected {
            let offset = expected - expected.rem_euclid(self.length);
            let min = expected - gate;
            let max = expected + gate;
            for offset in [offset - self.length, offset, offset + self.length] {
                if max < offset || min > offset + self.length {
                    continue;
                }
                let start = self
                    .segments
                    .partition_point(|segment| segment.station + segment.length < min - offset);
                for segment in &self.segments[start..] {
                    if segment.station + offset > max {
                        break;
                    }
                    inspect(segment, offset, min, max);
                }
            }
        } else {
            for segment in &self.segments {
                inspect(segment, 0.0, 0.0, self.length);
            }
        }
        best
    }
}

impl Segment {
    fn point(&self, distance: f64) -> Pixel {
        [
            self.start[0] + distance * self.direction[0],
            self.start[1] + distance * self.direction[1],
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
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

    fn stadium() -> Vec<Pixel> {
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
        assert!(straight.steering.abs() < 1e-8);
        assert!(straight.speed > entering.speed);
        assert!(entering.speed > corner.speed);
        assert!(corner.speed > 0.35);
        assert!((-course.drive.max_steer..-0.20).contains(&corner.steering));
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
