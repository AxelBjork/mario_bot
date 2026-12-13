//! Forward pursuit and the braking envelope.
use super::{maneuver::follow_arc, ClosedPath, DriveModel, Pose, Projection, Target, Track};
const STEERING_LEAD_S: f64 = 0.06;
const APPROACH_DECEL_MPS2: f64 = 1.0;
pub(super) fn target(model: &DriveModel, speed: f64, curvature: f64) -> Target {
    Target {
        speed,
        steering: crate::control::SteeringRadians(
            (model.wheelbase * curvature)
                .atan()
                .clamp(-model.max_steer, model.max_steer),
        ),
    }
}

pub(super) fn corner_speed_limit(model: &DriveModel, curvature: f64) -> f64 {
    (model.corner_accel_mps2 / curvature.abs().max(1e-8)).sqrt()
}

pub(super) fn forward_target(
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
