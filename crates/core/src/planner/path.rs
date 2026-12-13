//! Closed polyline geometry and local projection across the seam.
use crate::{Pose, Track, TrackSegment as Segment, WorldPoint};
pub(super) struct ClosedPath {
    pub(super) points: Vec<WorldPoint>,
    segments: Vec<Segment>,
    corners: Vec<(f64, f64)>,
    pub(super) length: f64,
}

#[derive(Clone, Copy)]
pub(super) struct Projection {
    pub(super) station: f64,
    pub(super) error: f64,
}

impl ClosedPath {
    pub(super) fn new(course: Track<'_>) -> Option<Self> {
        let length = course.perimeter().ok()?;
        let segments: Vec<_> = crate::closed_segments(course.path).collect();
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

    pub(super) fn unturnable_corner_ahead(
        &self,
        course: Track<'_>,
        station: f64,
        speed: f64,
    ) -> bool {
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

    pub(super) fn sharp_corner_near(&self, station: f64, lookahead: f64) -> bool {
        self.corners.iter().any(|&(corner_station, turn)| {
            let offset = (corner_station - station + self.length * 0.5).rem_euclid(self.length)
                - self.length * 0.5;
            turn >= 1.05 && (-0.08..=lookahead.max(0.30)).contains(&offset)
        })
    }

    pub(super) fn point(&self, station: f64) -> WorldPoint {
        let station = station.rem_euclid(self.length);
        let segment = &self.segments[self
            .segments
            .partition_point(|segment| segment.station <= station)
            - 1];
        segment.point(station - segment.station)
    }

    pub(super) fn heading(&self, station: f64) -> f64 {
        let a = self.point(station - 0.045);
        let b = self.point(station + 0.045);
        (b[1] - a[1]).atan2(b[0] - a[0])
    }

    pub(super) fn curvature(&self, station: f64, half_window: f64) -> f64 {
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

    pub(super) fn project(
        &self,
        pose: Pose,
        previous: Option<f64>,
        travel: f64,
    ) -> Option<Projection> {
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
