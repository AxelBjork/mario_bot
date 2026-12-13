//! Virtual operator. Time is simulation time and never the browser clock.
use super::View;
use kart_core::Pose;
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Preset {
    Fixed,
    Follow,
    Handheld,
    Trackside,
    Walk,
    Manual,
}

#[derive(Clone, Copy, Deserialize, Serialize)]
pub struct Motion {
    preset: Preset,
    seed: u32,
    x: f64,
    y: f64,
    height: f64,
    pan: f64,
    tilt: f64,
    roll: f64,
    distance: f64,
    smoothing: f64,
    shake: f64,
}

pub struct Operator {
    fixed: View,
    target: Option<(f64, f64, f64)>,
}

impl Operator {
    pub fn new(fixed: View) -> Self {
        Self {
            fixed,
            target: None,
        }
    }

    pub fn sample(&mut self, m: Motion, pose: Pose, ms: f64) -> Result<View, &'static str> {
        if !(0.2..=100.).contains(&m.height)
            || !(0.0..=10.).contains(&m.distance)
            || !(0.0..=2.).contains(&m.smoothing)
            || !(0.0..=10.).contains(&m.shake)
            || ![ms, m.x, m.y, m.pan, m.tilt, m.roll, pose.x, pose.y]
                .into_iter()
                .all(f64::is_finite)
        {
            return Err("Invalid camera motion");
        }
        if matches!(m.preset, Preset::Fixed) {
            return Ok(self.fixed);
        }
        let t = ms * 0.001;
        let phase = f64::from(m.seed.wrapping_mul(2654435761)) / f64::from(u32::MAX)
            * std::f64::consts::TAU;
        let wave = |hz: f64| (std::f64::consts::TAU * hz * t + phase * hz).sin();
        let (x, y) = match self.target {
            Some((last, x, y)) if last <= t && m.smoothing > 0. => {
                let a = 1. - ((last - t) / m.smoothing).exp();
                (x + a * (pose.x - x), y + a * (pose.y - y))
            }
            _ => (pose.x, pose.y),
        };
        self.target = Some((t, x, y));
        let handheld = matches!(m.preset, Preset::Handheld | Preset::Walk);
        let shake = m.shake + if handheld { 0.55 } else { 0. };
        let mut height = m.height;
        let mut heading = 90.;
        let mut tilt = m.tilt;
        let mut position = match m.preset {
            Preset::Manual => [0., 0.],
            Preset::Trackside => {
                let origin = [self.fixed.x, self.fixed.y - m.distance];
                let (dx, dy) = (x - origin[0], y - origin[1]);
                heading = dy.atan2(dx).to_degrees();
                tilt += height.atan2(dx.hypot(dy)).to_degrees() - 74.;
                origin
            }
            _ => {
                // Keep some of the opposite row of anchors in view.
                if matches!(m.preset, Preset::Walk) {
                    heading += 18. * wave(0.13);
                    height += 0.18 * wave(0.24);
                    tilt += 4. * wave(0.17);
                }
                let (sin, cos) = heading.to_radians().sin_cos();
                [x - m.distance * cos, y * 0.25 - m.distance * sin]
            }
        };
        if handheld {
            position[0] += 0.045 * wave(0.92);
            height += 0.04 * wave(1.84);
        }
        Ok(View {
            x: position[0] + m.x + 0.01 * shake * wave(3.1),
            y: position[1] + m.y + 0.01 * shake * wave(2.7),
            height: height.clamp(0.2, 100.),
            heading_deg: heading + m.pan + shake * wave(2.6),
            tilt_deg: (tilt + shake * wave(2.2)).clamp(5., 90.),
            roll_deg: m.roll + shake * wave(1.75),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{camera::Scene, SimulationCourse};

    #[test]
    fn seeded_walk_changes_view_but_keeps_an_orthonormal_camera_basis() {
        let demo: SimulationCourse =
            serde_json::from_str(include_str!("../../../../examples/demo-course.json")).unwrap();
        let initial = Scene::new(&demo, &demo.path, None).unwrap().view;
        let mut operator = Operator::new(initial);
        let mut repeat = Operator::new(initial);
        let settings = Motion {
            preset: Preset::Walk,
            seed: 42,
            x: 0.,
            y: 0.,
            height: 3.85,
            pan: 0.,
            tilt: 74.,
            roll: 12.,
            distance: 1.1,
            smoothing: 0.2,
            shake: 0.5,
        };
        let pose = Pose {
            x: 0.,
            y: 0.,
            yaw: 0.,
        };
        let mut previous = None;
        for i in 0..60 {
            let at = f64::from(i) * 100.;
            let axes = operator.sample(settings, pose, at).unwrap().axes();
            assert_eq!(repeat.sample(settings, pose, at).unwrap().axes(), axes);
            assert_ne!(previous, Some(axes));
            previous = Some(axes);
            for (j, a) in axes.iter().enumerate() {
                for (k, b) in axes.iter().enumerate() {
                    let dot: f64 = a.iter().zip(b).map(|(x, y)| x * y).sum();
                    assert!((dot - f64::from(j == k)).abs() < 1e-12);
                }
            }
        }
        let fixed = operator
            .sample(
                Motion {
                    preset: Preset::Fixed,
                    ..settings
                },
                pose,
                200.,
            )
            .unwrap();
        assert_eq!(fixed.axes(), initial.axes());
    }

    #[test]
    fn sensor_period_must_align_with_control_ticks() {
        for period in [40., 100., 200.] {
            assert!(crate::valid_period(period, 20.));
        }
        for period in [0., 20., 55., 300., f64::NAN] {
            assert!(!crate::valid_period(period, 20.));
        }
    }
}
