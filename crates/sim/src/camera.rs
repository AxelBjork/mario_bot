//! Delayed camera input and optional footprint scoring.
mod motion;
mod scene;
use super::{runner::Runner, PoseSeed, SimulationCourse, SimulationResult};
use kart_core::{
    control::{Event, Session},
    Course, Pose,
};
pub use motion::{Motion, Operator};
pub use scene::{floor_layout, CameraFrame, Faults, Scene, TagGroup, View};
use serde::Serialize;
use std::collections::VecDeque;

#[derive(Serialize)]
pub struct TrackingStop {
    pub requested_at_ms: f64,
    pub distance_m: f64,
    pub settled: bool,
}

pub struct Trial {
    pub scene: Scene,
    pub faults: Faults,
    runner: Runner,
    pending: VecDeque<(f64, PoseSeed)>,
    min_clearance: Option<f64>,
}

impl Trial {
    pub fn new(
        course: SimulationCourse,
        start: Pose,
        scene: Scene,
        faults: Faults,
        score_clearance: bool,
    ) -> Result<Self, String> {
        if faults.delay_ms > 1_000 {
            return Err("Simulated observation delay must be at most 1000 ms".into());
        }
        let initial = PoseSeed {
            at_ms: 0.0,
            pose: start,
        };
        let mut trial = Self {
            runner: Runner::new(course, initial, 1)?,
            min_clearance: score_clearance.then_some(f64::INFINITY),
            scene,
            faults,
            pending: VecDeque::new(),
        };
        trial.score_footprint(start);
        Ok(trial)
    }

    pub fn set_period(&mut self, period: f64) -> Result<(), &'static str> {
        if !crate::valid_period(period, self.runner.step_ms()) {
            return Err("Choose a 40–200 ms capture period aligned to control ticks");
        }
        self.runner.period_ms = period;
        Ok(())
    }

    pub fn truth(&self) -> (Pose, f64) {
        (self.runner.plant.pose(), self.runner.now())
    }

    pub fn frame(&self) -> CameraFrame {
        self.scene
            .frame(self.runner.plant.pose(), self.runner.now(), self.faults)
    }

    pub fn advance(&mut self, detection: Option<Pose>) -> Result<bool, String> {
        if self.runner.status.is_some() {
            return Ok(true);
        }
        let at_ms = self.runner.now();
        if let Some(pose) = detection {
            self.pending.push_back((
                at_ms + f64::from(self.faults.delay_ms),
                PoseSeed { at_ms, pose },
            ));
        }
        let steps = self.runner.capture_stride();
        for _ in 0..steps {
            self.tick()?;
            if self.runner.status.is_some() {
                return Ok(true);
            }
        }
        Ok(false)
    }

    fn score_footprint(&mut self, pose: Pose) {
        let Some(min_clearance) = &mut self.min_clearance else {
            return;
        };
        let (sin, cos) = pose.yaw.sin_cos();
        let length = self.runner.course.rig.wheelbase + 0.175;
        let width = self.runner.course.rig.kart_width;
        // Every point in the rectangular footprint is within half a grid cell
        // of a sample. Subtract that distance for a lower bound on clearance.
        let grid = 8;
        let dx = length / f64::from(grid);
        let dy = width / f64::from(grid);
        let unsampled_m = dx.hypot(dy) / 2.0;
        for i in 0..=grid {
            for j in 0..=grid {
                let x = -0.09 + f64::from(i) * dx;
                let y = -width / 2.0 + f64::from(j) * dy;
                let error = self
                    .runner
                    .path_distance([pose.x + x * cos - y * sin, pose.y + x * sin + y * cos]);
                *min_clearance =
                    min_clearance.min(self.runner.course.lane_width / 2.0 - error - unsampled_m);
            }
        }
    }

    fn tick(&mut self) -> Result<(), String> {
        let now = self.runner.now();
        let mut accepted = None;
        while let Some(&(available, measurement)) = self.pending.front() {
            if available > now {
                break;
            }
            self.pending.pop_front();
            if self.runner.observe(measurement)? {
                accepted = Some(measurement);
            }
        }
        self.runner.camera_tick(accepted)?;
        self.score_footprint(self.runner.plant.pose());
        Ok(())
    }

    pub fn finish(self) -> Result<TrialResult, String> {
        let tracking_stop = self
            .runner
            .stop
            .map(|(requested_at_ms, distance)| TrackingStop {
                requested_at_ms,
                distance_m: self.runner.plant.distance_m - distance,
                settled: self.runner.plant.speed_mps().abs() <= 0.004,
            });
        Ok(TrialResult {
            result: self.runner.finish(None)?,
            min_clearance_m: self.min_clearance,
            tracking_stop,
        })
    }
}

#[derive(Serialize)]
pub struct TrialResult {
    pub result: SimulationResult,
    pub min_clearance_m: Option<f64>,
    pub tracking_stop: Option<TrackingStop>,
}

/// Record the observations delivered to the controller, including rejected
/// fixes after a blackout. This replays the loop without rerunning OpenCV.
pub fn record_session(
    calibration: Course,
    id: &str,
    result: &SimulationResult,
    measurements: impl IntoIterator<Item = (f64, PoseSeed)>,
) -> Result<Session, &'static str> {
    record_sensor_session(calibration, id, "projected-camera-v1", result, measurements)
}

pub fn record_sensor_session(
    calibration: Course,
    id: &str,
    profile: &str,
    result: &SimulationResult,
    measurements: impl IntoIterator<Item = (f64, PoseSeed)>,
) -> Result<Session, &'static str> {
    let mut session = Session::new(
        calibration,
        id.into(),
        profile.into(),
        crate::runner::simulation_config(result.physics),
    );
    session.events.push(Event::Arm {
        at: result.initial_detection.at_ms.try_into()?,
    });
    let mut pending = measurements.into_iter().peekable();
    for frame in &result.commands {
        let at = frame.at_ms.try_into()?;
        while let Some((_, measurement)) =
            pending.next_if(|(available, _)| *available <= frame.at_ms)
        {
            session.events.push(Event::Pose {
                at,
                captured: measurement.at_ms.try_into()?,
                pose: measurement.pose,
                reprojection_rms_px: None,
            });
        }
        session.events.push(Event::Tick {
            at,
            target: Some(frame.command),
        });
    }
    session.events.push(Event::Stop {
        at: (result.initial_detection.at_ms + result.elapsed_ms).try_into()?,
        reason: format!("{:?}", result.status),
    });
    Ok(session)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tracking_deadline_latches_neutral_after_a_blackout() {
        for delay_ms in [0, 40] {
            check_blackout(delay_ms);
        }
    }

    fn check_blackout(delay_ms: u32) {
        let course: SimulationCourse =
            serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap();
        let start: PoseSeed =
            serde_json::from_str(include_str!("../../../examples/demo-pose.json")).unwrap();
        let scene = Scene::new(&course, &course.path, None).unwrap();
        let mut trial = Trial::new(
            course,
            start.pose,
            scene,
            Faults {
                delay_ms,
                ..Faults::default()
            },
            false,
        )
        .unwrap();
        let calibration = trial.scene.course.clone();
        let mut fixes = Vec::new();
        while trial.runner.status.is_none() {
            let pose = (!(2000.0..2300.0).contains(&trial.runner.now()))
                .then(|| trial.runner.plant.pose());
            let at_ms = trial.runner.now();
            if let Some(pose) = pose {
                fixes.push((at_ms + f64::from(delay_ms), PoseSeed { at_ms, pose }));
            }
            trial.advance(pose).unwrap();
        }
        let stopped = trial.finish().unwrap();
        let recorded = record_session(calibration, "blackout", &stopped.result, fixes).unwrap();
        let session: Session =
            serde_json::from_slice(&serde_json::to_vec(&recorded).unwrap()).unwrap();
        let mut ticks = 0;
        session
            .replay(
                |_, _, _| panic!("pose replay does not run PnP"),
                |tick| {
                    assert_eq!(tick.recorded, tick.computed);
                    assert_eq!(
                        tick.computed.unwrap(),
                        stopped.result.commands[ticks].command
                    );
                    if tick.at_ms.get() >= 2160. {
                        assert_eq!(tick.state, kart_core::control::ControlState::TrackingLost);
                    }
                    ticks += 1;
                },
            )
            .unwrap();
        assert_eq!(ticks, stopped.result.commands.len());
        let stop = stopped.tracking_stop.unwrap();
        assert!(stop.settled);
        assert_eq!(stop.requested_at_ms, 2160.0);
        assert!(stopped.result.elapsed_ms > 2300.0);
        assert!(stopped
            .result
            .commands
            .iter()
            .filter(|frame| frame.at_ms >= stop.requested_at_ms)
            .all(|frame| frame.command.speed == 0.0));
    }
}
