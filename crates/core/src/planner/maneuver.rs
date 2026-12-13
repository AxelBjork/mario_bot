use super::{corner_speed_limit, target, ClosedPath, Projection};
use crate::{control::Target, DriveModel, Pose, Track};

const FULL_REVERSE_DISTANCE_M: f64 = 0.28;
const MIN_REALIGN_REVERSE_DISTANCE_M: f64 = 0.21;
const MIN_LEG_DISTANCE_M: f64 = 0.062;
const REJOIN_HEADING_ERROR_RAD: f64 = 0.23;
const RECOVERY_SPEED_MPS: f64 = 0.28;
const REJOIN_SPEED_MPS: f64 = 0.16;
const RECOVERY_DECEL_MPS2: f64 = 0.52;
pub(super) const REVERSAL_SPEED_MPS: f64 = 0.15;
const STATIONARY_SPEED_MPS: f64 = 0.022;
const REACHED_LEG_END_M: f64 = 0.021;
const RECOVERY_LOOKAHEAD_M: f64 = 0.15;

#[derive(Clone, Copy)]
struct Arc {
    start: Pose,
    length: f64,
    direction: f64,
    curvature: f64,
}

impl Arc {
    fn at(self, distance: f64) -> Pose {
        follow_arc(self.start, self.direction * distance, self.curvature)
    }

    fn progress(self, pose: Pose) -> f64 {
        // Use the nearest radial point for a curved leg, or the dot product
        // along a straight leg. Neither changes when filtered speed lags.
        let (sin, cos) = self.start.yaw.sin_cos();
        if self.curvature.abs() < 1e-8 {
            return self.direction
                * ((pose.x - self.start.x) * cos + (pose.y - self.start.y) * sin);
        }
        let center_x = self.start.x - sin / self.curvature;
        let center_y = self.start.y + cos / self.curvature;
        let start_angle = (self.start.y - center_y).atan2(self.start.x - center_x);
        let current_angle = (pose.y - center_y).atan2(pose.x - center_x);
        self.direction * wrap_angle(current_angle - start_angle) / self.curvature
    }

    fn steering(self, pose: Pose, checkpoint: Pose, bound: f64) -> f64 {
        let dx = checkpoint.x - pose.x;
        let dy = checkpoint.y - pose.y;
        let (sin, cos) = pose.yaw.sin_cos();
        let denominator = dx * dx + dy * dy;
        if denominator <= 1e-6 {
            return self.curvature;
        }
        (2.0 * (-dx * sin + dy * cos) / denominator).clamp(-bound, bound)
    }
}

pub(super) fn follow_arc(pose: Pose, signed_distance: f64, curvature: f64) -> Pose {
    let half_turn = curvature * signed_distance * 0.5;
    let distance = if half_turn.abs() <= 1e-8 {
        signed_distance
    } else {
        signed_distance * half_turn.sin() / half_turn
    };
    let mid_yaw = pose.yaw + half_turn;
    Pose {
        x: pose.x + distance * mid_yaw.cos(),
        y: pose.y + distance * mid_yaw.sin(),
        yaw: pose.yaw + 2.0 * half_turn,
    }
}

struct Route {
    legs: Vec<Arc>,
    goal_station: f64,
}

impl Route {
    fn same_direction_legs(&self, index: usize) -> impl Iterator<Item = &Arc> {
        let direction = self.legs[index].direction;
        self.legs[index..]
            .iter()
            .take_while(move |leg| leg.direction == direction)
    }

    fn checkpoint(&self, index: usize, progress: f64) -> Pose {
        let mut distance = progress + RECOVERY_LOOKAHEAD_M;
        let mut legs = self.same_direction_legs(index).peekable();
        while let Some(leg) = legs.next() {
            if distance <= leg.length || legs.peek().is_none() {
                return leg.at(distance);
            }
            distance -= leg.length;
        }
        unreachable!("the current leg is included");
    }
}

enum Stage {
    Driving,
    Reversing {
        next: usize,
        steering: crate::control::SteeringRadians,
    },
    Braking,
}

pub(super) struct Maneuver {
    route: Route,
    origin: Pose,
    radius: f64,
    leg_index: usize,
    stage: Stage,
    stage_started_ms: f64,
}

pub(super) enum Step {
    Moving(Target),
    Rejoined(Projection),
    Blocked,
}

#[derive(Clone, Copy)]
pub(super) struct Motion {
    pub signed_speed_mps: f64,
    pub observed_speed_mps: f64,
}

#[derive(Clone, Copy)]
pub(super) struct Entry {
    pub start: Pose,
    pub station: f64,
    pub clearance_radius: f64,
    pub require_full_turn: bool,
    pub now_ms: f64,
}

pub(super) enum FirstLeg {
    Forward,
    Reverse { lead: Option<(f64, f64)> },
}

pub(super) struct ManeuverTick {
    pub pose: Pose,
    pub motion: Option<Motion>,
    pub delay_s: f64,
    pub reversal_distance_m: f64,
    pub now_ms: f64,
}

impl Maneuver {
    pub(super) fn plan(
        path: &ClosedPath,
        model: &DriveModel,
        entry: Entry,
        first: FirstLeg,
    ) -> Option<Self> {
        let Entry {
            start,
            station,
            clearance_radius,
            require_full_turn,
            now_ms,
        } = entry;
        let (lead, reverse_first) = match first {
            FirstLeg::Forward => (None, false),
            FirstLeg::Reverse { lead } => (lead, true),
        };
        // The envelope is the caller's declared obstacle-free disk. Leave
        // room for the rest of the vehicle around the rear-axle state.
        let radius = clearance_radius - (model.wheelbase + model.kart_width * 0.5);
        let (lead_length, lead_curvature) = lead.unwrap_or((0.0, 0.0));
        let entry = follow_arc(start, lead_length, lead_curvature);
        let mut route = best_route(
            path,
            model,
            entry,
            station + lead_length,
            radius,
            require_full_turn,
            reverse_first,
        )?;
        if lead_length > 0.0 {
            route.legs.insert(
                0,
                Arc {
                    start,
                    length: lead_length,
                    direction: 1.0,
                    curvature: lead_curvature,
                },
            );
        }
        if !inside_envelope(&route.legs, start, radius) {
            return None;
        }
        Some(Self {
            route,
            origin: start,
            radius,
            leg_index: 0,
            stage: Stage::Driving,
            stage_started_ms: now_ms,
        })
    }

    pub(super) fn command(
        &mut self,
        path: &ClosedPath,
        course: Track<'_>,
        tick: ManeuverTick,
    ) -> Step {
        let ManeuverTick {
            pose,
            motion,
            delay_s,
            reversal_distance_m,
            now_ms,
        } = tick;
        let model = course.drive;
        if distance(self.origin, pose) > self.radius {
            return Step::Blocked;
        }
        let Some(Motion {
            signed_speed_mps: speed,
            observed_speed_mps: observed,
        }) = motion
        else {
            // With stale speed, a direction change is never allowed.
            return Step::Blocked;
        };
        if let Stage::Reversing { next, steering } = self.stage {
            let upcoming = self.route.legs[next];
            let elapsed = now_ms - self.stage_started_ms;
            if elapsed > 2000.0 + delay_s * 1000.0 {
                return Step::Blocked;
            }
            // Commit through the zero crossing. Start steering before the
            // new direction takes up drive, while limiting departure speed.
            if elapsed >= delay_s * 1000.0 && speed * upcoming.direction >= 0.01 {
                self.leg_index = next;
                self.stage = Stage::Driving;
                self.stage_started_ms = now_ms;
            } else {
                let next_angle = target(model, 0.0, upcoming.curvature).steering;
                let blend = ((0.55 - observed) / 0.25).clamp(0.0, 1.0);
                return Step::Moving(Target {
                    speed: upcoming.direction * REVERSAL_SPEED_MPS.min(model.speed),
                    steering: crate::control::SteeringRadians(
                        steering.0 + (next_angle.0 - steering.0) * blend,
                    ),
                });
            }
        }
        if matches!(self.stage, Stage::Driving) {
            while let [leg, next, ..] = &self.route.legs[self.leg_index..] {
                if next.direction != leg.direction
                    || leg.progress(pose) < leg.length - REACHED_LEG_END_M
                    || distance(pose, leg.at(leg.length)) > 0.13
                {
                    break;
                }
                self.leg_index += 1;
                self.stage_started_ms = now_ms;
            }
        }

        let leg = self.route.legs[self.leg_index];
        let parked = target(model, 0.0, leg.curvature);
        let progress = leg.progress(pose);
        let error = distance(pose, leg.at(progress.clamp(0.0, leg.length)));
        if error > 0.13 {
            return Step::Blocked;
        }
        let elapsed_ms = now_ms - self.stage_started_ms;
        match self.stage {
            Stage::Driving => {
                let bound = 0.99 * steering_bound(model);
                let cap = RECOVERY_SPEED_MPS
                    .min(model.speed)
                    .min(corner_speed_limit(model, bound.max(leg.curvature.abs())));
                if elapsed_ms / 1000.0 > 1.6 + 2.4 * leg.length / cap {
                    return Step::Blocked;
                }
                let remaining = leg.length - progress.max(0.0);
                let mut same_direction = self.route.same_direction_legs(self.leg_index).skip(1);
                let (length_after, count_after) = same_direction
                    .by_ref()
                    .fold((0.0, 0), |(length, count), next| {
                        (length + next.length, count + 1)
                    });
                let next = self.leg_index + 1 + count_after;
                let distance_to_change = remaining + length_after;
                let checkpoint = self.route.checkpoint(self.leg_index, progress.max(0.0));
                let curvature = leg.steering(pose, checkpoint, bound);
                if let Some(upcoming) = self.route.legs.get(next) {
                    if distance_to_change <= reversal_distance_m.max(REACHED_LEG_END_M) {
                        let steering = target(model, 0.0, curvature).steering;
                        self.stage = Stage::Reversing { next, steering };
                        self.stage_started_ms = now_ms;
                        return Step::Moving(Target {
                            speed: upcoming.direction * REVERSAL_SPEED_MPS.min(model.speed),
                            steering: if speed.abs() <= 0.30 {
                                target(model, 0.0, upcoming.curvature).steering
                            } else {
                                steering
                            },
                        });
                    }
                } else if remaining <= REACHED_LEG_END_M && next == self.leg_index + 1 {
                    if let Some(projection) = self.verified_rejoin(path, course, pose) {
                        return Step::Rejoined(projection);
                    }
                    if remaining <= -0.07 {
                        self.stage = Stage::Braking;
                        self.stage_started_ms = now_ms;
                        return Step::Moving(parked);
                    }
                }
                let can_roll_through = self.route.legs[self.leg_index..]
                    .iter()
                    .all(|leg| leg.direction > 0.0);
                let end_speed = if can_roll_through {
                    REJOIN_SPEED_MPS
                } else {
                    0.0
                };
                let brake_distance = (distance_to_change - speed.abs() * delay_s).max(0.004);
                let safe_speed = (end_speed * end_speed
                    + 2.0 * RECOVERY_DECEL_MPS2 * brake_distance)
                    .sqrt()
                    .min(cap);
                Step::Moving(target(model, leg.direction * safe_speed, curvature))
            }
            Stage::Braking => {
                if elapsed_ms > 3000.0 + delay_s * 1000.0 {
                    return Step::Blocked;
                }
                if elapsed_ms < delay_s * 1000.0 {
                    return Step::Moving(parked);
                }
                if observed > STATIONARY_SPEED_MPS {
                    return Step::Moving(parked);
                }

                self.verified_rejoin(path, course, pose)
                    .map_or(Step::Blocked, Step::Rejoined)
            }
            Stage::Reversing { .. } => unreachable!("reversal handled before tracking"),
        }
    }

    fn verified_rejoin(
        &self,
        path: &ClosedPath,
        course: Track<'_>,
        pose: Pose,
    ) -> Option<Projection> {
        let clearance = (course.lane_width - course.drive.kart_width) * 0.5;
        path.project(pose, Some(self.route.goal_station), 0.0)
            .filter(|projection| {
                projection.error <= clearance
                    && (projection.station - self.route.goal_station).abs() <= 0.12
                    && wrap_angle(pose.yaw - path.heading(projection.station)).abs()
                        <= REJOIN_HEADING_ERROR_RAD
            })
    }
}

fn best_route(
    path: &ClosedPath,
    model: &DriveModel,
    origin: Pose,
    station: f64,
    radius: f64,
    require_full_turn: bool,
    reverse_first: bool,
) -> Option<Route> {
    if radius <= 0.0 {
        return None;
    }
    let (minimum_reverse_distance, rejoin_heading_span) = if require_full_turn {
        (FULL_REVERSE_DISTANCE_M, 0.24)
    } else {
        (MIN_REALIGN_REVERSE_DISTANCE_M, 0.42)
    };
    let mut best = None;
    let mut best_cost = f64::INFINITY;

    // Seek re-entry on a downstream segment with room for ordinary pursuit.
    for sample in 0..15 {
        let ahead = 0.22 + 0.055 * f64::from(sample);
        if ahead > radius * 1.6 || ahead > path.length / 4.0 {
            break;
        }
        let goal_station = station + ahead;
        let yaw = path.heading(goal_station);
        if wrap_angle(path.heading(goal_station - 0.11) - path.heading(goal_station + 0.11)).abs()
            > rejoin_heading_span
        {
            continue;
        }
        let [x, y] = path.point(goal_station);
        let destination = Pose { x, y, yaw };
        let heading_delta = wrap_angle(yaw - origin.yaw);
        if distance(origin, destination) > radius || !(0.35..=2.75).contains(&heading_delta.abs()) {
            continue;
        }
        let handedness = heading_delta.signum();

        // Choose three bounded arcs with fixed F/R/F gears. The angles sum
        // exactly to the downstream heading. Optional collinear end sections
        // solve the remaining two position constraints without moving the goal.
        for curvature_fraction in [0.98, 0.90, 0.82] {
            let curve = curvature_fraction * steering_bound(model);
            for first in -8..=26 {
                if (first == 0) != reverse_first {
                    continue;
                }
                let first = f64::from(first) * 0.065 * handedness;
                for middle in 5..=22 {
                    let middle = f64::from(middle) * 0.065 * handedness;
                    let last = heading_delta - first - middle;
                    let angles = [first, middle, last];
                    let lengths = angles.map(|angle| angle.abs() / curve);
                    if (!reverse_first && lengths[0] < MIN_LEG_DISTANCE_M)
                        || !(minimum_reverse_distance..=0.68).contains(&lengths[1])
                        || lengths[2] < MIN_LEG_DISTANCE_M
                        || angles.iter().any(|angle| angle.abs() > 1.7)
                    {
                        continue;
                    }
                    let gears = [1.0, -1.0, 1.0];
                    let mut end = origin;
                    for index in 0..3 {
                        end = follow_arc(
                            end,
                            gears[index] * lengths[index],
                            gears[index] * angles[index].signum() * curve,
                        );
                    }
                    let Some((approach, exit)) =
                        line_offsets(origin, end, destination, gears[usize::from(reverse_first)])
                    else {
                        continue;
                    };
                    let cost = approach
                        + exit
                        + lengths[0]
                        + 1.1 * lengths[1]
                        + lengths[2]
                        + if approach >= 0.04 { 0.08 } else { 0.0 }
                        + if exit >= 0.04 { 0.08 } else { 0.0 }
                        + 0.025 * (first.signum() != handedness) as u8 as f64;
                    if cost >= best_cost || cost > radius * 3.8 {
                        continue;
                    }
                    let mut legs = Vec::with_capacity(5);
                    let mut start = origin;
                    if approach > 1e-8 {
                        push_leg(
                            &mut legs,
                            &mut start,
                            approach,
                            gears[usize::from(reverse_first)],
                            0.0,
                        );
                    }
                    for index in usize::from(reverse_first)..3 {
                        push_leg(
                            &mut legs,
                            &mut start,
                            lengths[index],
                            gears[index],
                            gears[index] * angles[index].signum() * curve,
                        );
                    }
                    if exit > 1e-8 {
                        push_leg(&mut legs, &mut start, exit, 1.0, 0.0);
                    }
                    if !inside_envelope(&legs, origin, radius) {
                        continue;
                    }
                    best_cost = cost;
                    best = Some(Route { legs, goal_station });
                }
            }
        }
    }
    best
}

fn inside_envelope(legs: &[Arc], origin: Pose, radius: f64) -> bool {
    legs.iter().all(|leg| {
        (0..=12)
            .all(|i| distance(origin, leg.at(leg.length * f64::from(i) / 12.0)) <= radius - 0.05)
    })
}

fn line_offsets(origin: Pose, end: Pose, destination: Pose, entry_dir: f64) -> Option<(f64, f64)> {
    let x = destination.x - end.x;
    let y = destination.y - end.y;
    let (a_sin, a_cos) = origin.yaw.sin_cos();
    let (b_sin, b_cos) = destination.yaw.sin_cos();
    let determinant = a_cos * b_sin - a_sin * b_cos;
    if determinant.abs() < 0.1 {
        return None;
    }
    let approach = entry_dir * (x * b_sin - y * b_cos) / determinant;
    let exit = (a_cos * y - a_sin * x) / determinant;
    // Very short extensions add a stop for negligible improvement. In these
    // cases keep the trajectory endpoint within the bounded rejoin tolerance.
    if !(-0.027..=0.65).contains(&approach) || !(-0.027..=0.52).contains(&exit) {
        return None;
    }
    Some((
        if approach >= 0.04 { approach } else { 0.0 },
        if exit >= 0.04 { exit } else { 0.0 },
    ))
}

fn push_leg(legs: &mut Vec<Arc>, start: &mut Pose, length: f64, direction: f64, curvature: f64) {
    let leg = Arc {
        start: *start,
        length,
        direction,
        curvature,
    };
    legs.push(leg);
    *start = leg.at(length);
}

fn steering_bound(model: &DriveModel) -> f64 {
    model.max_steer.tan() / model.wheelbase
}

fn distance(a: Pose, b: Pose) -> f64 {
    (a.x - b.x).hypot(a.y - b.y)
}

fn wrap_angle(angle: f64) -> f64 {
    angle.sin().atan2(angle.cos())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::FRAC_PI_2;

    fn model() -> DriveModel {
        DriveModel {
            wheelbase: 0.248,
            kart_width: 0.277,
            speed: 0.53,
            corner_accel_mps2: DriveModel::default_corner_accel_mps2(),
            max_steer: 30.0_f64.to_radians(),
            lookahead: 0.27,
        }
    }

    fn sharp_loop(sign: f64) -> [[f64; 2]; 8] {
        [
            [0.0, 0.0],
            [0.65, 0.0],
            [1.30, 0.0],
            [1.30, sign * 1.30],
            [0.0, sign * 1.30],
            [-1.30, sign * 1.30],
            [-1.30, 0.0],
            [-0.65, 0.0],
        ]
    }

    #[test]
    fn plans_mirrored_three_point_turns_and_finds_downstream_tangents() {
        for sign in [-1.0, 1.0] {
            let model = model();
            let points = sharp_loop(sign);
            let course = Track {
                path: &points,
                drive: &model,
                lane_width: 0.42,
            };
            let origin = Pose {
                x: 1.10,
                y: 0.0,
                yaw: 0.0,
            };
            let path = ClosedPath::new(course).unwrap();
            let station = path.project(origin, None, 0.0).unwrap().station;
            let entry = Entry {
                start: origin,
                station,
                clearance_radius: 1.25,
                require_full_turn: true,
                now_ms: 0.,
            };
            let turn = Maneuver::plan(&path, &model, entry, FirstLeg::Forward).unwrap();
            let changes = turn
                .route
                .legs
                .windows(2)
                .filter(|pair| pair[0].direction != pair[1].direction)
                .count();
            assert_eq!(changes, 2);
            let reverse = turn
                .route
                .legs
                .iter()
                .find(|leg| leg.direction < 0.0)
                .unwrap();
            assert!(reverse.length >= FULL_REVERSE_DISTANCE_M);
            let last = *turn.route.legs.last().unwrap();
            let end = last.at(last.length);
            assert!((end.x - 1.30).abs() <= 0.04);
            assert!(end.y * sign > 0.12);
            assert!(wrap_angle(end.yaw - sign * FRAC_PI_2).abs() < 1e-8);
            for leg in turn.route.legs {
                assert!(leg.curvature.abs() <= steering_bound(&model));
            }
            assert!(Maneuver::plan(
                &path,
                &model,
                Entry {
                    clearance_radius: 0.42,
                    ..entry
                },
                FirstLeg::Forward
            )
            .is_none());
        }
    }
}
