use crate::WorldPoint;

pub struct TrackSegment {
    delta: WorldPoint,
    pub(crate) start: WorldPoint,
    pub(crate) direction: WorldPoint,
    pub(crate) length: f64,
    pub(crate) station: f64,
}

/// Iterate over a validated closed path once, in increasing station order.
pub fn closed_segments(path: &[WorldPoint]) -> impl Iterator<Item = TrackSegment> + '_ {
    let mut station = 0.0;
    path.iter()
        .zip(path.iter().cycle().skip(1))
        .map(move |(&a, &b)| {
            let dx = b[0] - a[0];
            let dy = b[1] - a[1];
            let length = dx.hypot(dy);
            let segment = TrackSegment {
                delta: [dx, dy],
                start: a,
                direction: [dx / length, dy / length],
                length,
                station,
            };
            station += length;
            segment
        })
}

impl TrackSegment {
    /// Nearest point on the whole segment, without the planner's heading or
    /// reachability preferences. Returns path station and residual in metres.
    pub fn nearest(&self, [x, y]: WorldPoint) -> (f64, WorldPoint) {
        let x = x - self.start[0];
        let y = y - self.start[1];
        let t = ((x * self.direction[0] + y * self.direction[1]) / self.length).clamp(0., 1.);
        (
            self.station + t * self.length,
            [x - t * self.delta[0], y - t * self.delta[1]],
        )
    }

    /// Closest point on the intersection with a reachable arclength interval.
    pub fn nearest_in(&self, [x, y]: WorldPoint, start: f64, end: f64) -> Option<(f64, f64)> {
        let low = (start - self.station).max(0.);
        let high = (end - self.station).min(self.length);
        if low > high {
            return None;
        }
        let along = ((x - self.start[0]) * self.direction[0]
            + (y - self.start[1]) * self.direction[1])
            .clamp(low, high);
        let [u, v] = self.point(along);
        Some((self.station + along, (x - u).hypot(y - v)))
    }

    pub(crate) fn point(&self, distance: f64) -> WorldPoint {
        [
            self.start[0] + distance * self.direction[0],
            self.start[1] + distance * self.direction[1],
        ]
    }
}
