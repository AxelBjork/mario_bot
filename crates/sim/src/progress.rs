use kart_core::{Pose, TrackSegment};
pub(super) struct CourseProgress {
    station_m: f64,
    perimeter_m: f64,
    pub(super) distance_m: f64,
    recovery_distance_m: f64,
    pub(super) recoveries_completed: usize,
}

impl CourseProgress {
    pub(super) fn new(station_m: f64, perimeter_m: f64) -> Self {
        Self {
            station_m,
            perimeter_m,
            distance_m: 0.0,
            recovery_distance_m: 0.0,
            recoveries_completed: 0,
        }
    }

    pub(super) fn advance(
        &mut self,
        pose: Pose,
        path: &[TrackSegment],
        travelled_m: f64,
        speed_mps: f64,
        recovering: bool,
    ) -> f64 {
        if recovering {
            self.recovery_distance_m += travelled_m;
            return project_to_path(pose, path, None).1;
        }

        // Nearby track branches can offer competing projections. Use only a
        // station within reach of the kart's physical advance this step.
        let (station, error) = project_to_path(
            pose,
            path,
            Some((self.station_m, self.perimeter_m, travelled_m * 3.0)),
        );
        if let Some(station) = station {
            let delta = wrapped_distance(station - self.station_m, self.perimeter_m);
            if delta <= 0.0 || speed_mps > 0.0 {
                self.distance_m += delta;
            }
            self.station_m = station;
        }
        error
    }

    pub(super) fn rejoin(
        &mut self,
        pose: Pose,
        path: &[TrackSegment],
        lane_width: f64,
        verified_station_m: f64,
    ) {
        let verified_station = verified_station_m.rem_euclid(self.perimeter_m);
        if let (Some(station), _) = project_to_path(
            pose,
            path,
            Some((verified_station, self.perimeter_m, lane_width)),
        ) {
            // The planner has confirmed a local rejoin. Count only a reachable
            // signed change in station instead of any detour arcs taken off lane.
            let delta = wrapped_distance(station - self.station_m, self.perimeter_m);
            let reachable_span = self.recovery_distance_m.min(self.perimeter_m / 4.0);
            if delta.abs() <= reachable_span {
                self.distance_m += delta;
            }
            self.station_m = station;
            self.recoveries_completed += 1;
        }
        self.recovery_distance_m = 0.0;
    }
}

fn wrapped_distance(delta: f64, perimeter: f64) -> f64 {
    if delta > perimeter * 0.5 {
        delta - perimeter
    } else if delta < -perimeter * 0.5 {
        delta + perimeter
    } else {
        delta
    }
}

pub(super) fn project_to_path(
    pose: Pose,
    path: &[TrackSegment],
    reachable: Option<(f64, f64, f64)>,
) -> (Option<f64>, f64) {
    let mut best_error = f64::INFINITY;
    let mut reachable_error = f64::INFINITY;
    let mut reachable_position = None;
    for segment in path {
        let (position, [dx, dy]) = segment.nearest([pose.x, pose.y]);
        let error = dx.hypot(dy);
        best_error = best_error.min(error);
        let mut consider = |position, error| {
            if error < reachable_error {
                reachable_error = error;
                reachable_position = Some(position);
            }
        };
        // At a bend the nearest point can jump outside this tick's window.
        // Clip the segment to that window instead of discarding it entirely.
        if let Some((last, perimeter, span)) = reachable {
            for center in [last, last - perimeter, last + perimeter] {
                if let Some((station, distance)) =
                    segment.nearest_in([pose.x, pose.y], center - span, center + span)
                {
                    consider(station, distance);
                }
            }
        } else {
            consider(position, error);
        }
    }
    (reachable_position, best_error)
}

#[cfg(test)]
mod tests {
    use super::*;
    use kart_core::closed_segments;

    #[test]
    fn clips_to_reachable_station_across_the_finish_line() {
        let path: Vec<_> = closed_segments(&[[0., 0.], [1., 0.], [1., 1.], [0., 1.]]).collect();
        let pose = Pose {
            x: 0.1,
            y: 0.,
            yaw: 0.,
        };
        let (station, error) = project_to_path(pose, &path, Some((3.98, 4., 0.05)));
        assert!((station.unwrap() - 0.03).abs() < 1e-10);
        assert!(error < 1e-10);
    }
}
