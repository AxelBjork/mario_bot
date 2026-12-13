//! Shared fixed-step plant, control, lap accounting and termination.
use crate::{
    limits::{run_limits, RunLimits},
    physics::{self, actuation_for_motion, Plant},
    progress::CourseProgress,
    wrap_angle, CommandFrame, PhysicsConfig, PoseSeed, RunStatus, SimulationCourse,
    SimulationMetrics, SimulationOptions, SimulationResult, DETECTION_PERIOD_MS, POSITION_NOISE_M,
    SIMULATED_RECOVERY_ENVELOPE_M, YAW_NOISE_RAD,
};
use kart_core::control::{
    ControlOutput, ControlState, Controller, ControllerConfig, SimulatedRecovery, TimestampMs,
};
use kart_core::{Pose, WorldPoint};
use std::f64::consts::PI;

pub(crate) fn simulation_config(physics: PhysicsConfig) -> ControllerConfig {
    ControllerConfig {
        command_delay_s: physics.simulation.command_delay_s,
        simulated_recovery: Some(SimulatedRecovery {
            clearance_m: SIMULATED_RECOVERY_ENVELOPE_M,
            distances: physics::recovery_distances(physics),
        }),
    }
}

pub(super) struct Runner {
    pub course: SimulationCourse,
    pub plant: Plant,
    pub period_ms: f64,
    pub status: Option<RunStatus>,
    pub stop: Option<(f64, f64)>,
    controller: Controller,
    progress: CourseProgress,
    commands: Vec<CommandFrame>,
    initial: PoseSeed,
    laps: u32,
    limits: RunLimits,
    cross_track: f64,
    stalled_ticks: usize,
    follow_ticks: usize,
}

impl Runner {
    pub fn new(course: SimulationCourse, initial: PoseSeed, laps: u32) -> Result<Self, String> {
        let limits = run_limits(&course, initial, laps)?;
        let mut controller = Controller::new(course.track(), simulation_config(limits.physics))?;
        controller.arm(initial.at_ms.try_into()?)?;
        Ok(Self {
            period_ms: DETECTION_PERIOD_MS,
            plant: Plant::new(limits.physics, initial.pose),
            progress: CourseProgress::new(limits.initial_station, limits.perimeter),
            commands: Vec::with_capacity(limits.expected_ticks),
            cross_track: limits.initial_error,
            course,
            controller,
            initial,
            limits,
            laps,
            status: None,
            stop: None,
            stalled_ticks: 0,
            follow_ticks: 0,
        })
    }

    pub fn now(&self) -> f64 {
        self.initial.at_ms + self.commands.len() as f64 * self.limits.step_ms
    }

    pub fn step_ms(&self) -> f64 {
        self.limits.step_ms
    }

    pub fn capture_stride(&self) -> usize {
        (self.period_ms / self.limits.step_ms).round() as usize
    }

    /// Clearance sampling only needs the minimum distance. Compare squared
    /// residuals and take one square root per footprint sample.
    pub fn path_distance(&self, point: WorldPoint) -> f64 {
        self.limits
            .segments
            .iter()
            .map(|segment| {
                let (_, [dx, dy]) = segment.nearest(point);
                dx * dx + dy * dy
            })
            .fold(f64::INFINITY, f64::min)
            .sqrt()
    }

    pub fn observe(&mut self, measurement: PoseSeed) -> Result<bool, String> {
        Ok(self.controller.observe(
            self.now().try_into()?,
            measurement.at_ms.try_into()?,
            measurement.pose,
        ))
    }

    pub fn camera_tick(&mut self, accepted: Option<PoseSeed>) -> Result<(), String> {
        let output = self.controller.tick(self.now().try_into()?);
        self.advance(output, accepted.map(|m| m.pose), accepted.map(|m| m.at_ms))
    }

    fn preview_tick(&mut self, detection: Option<Pose>) -> Result<(), String> {
        let now = TimestampMs::try_from(self.now())?;
        let output =
            self.controller
                .tick_ground_truth(now, self.plant.pose(), self.plant.speed_mps());
        self.advance(output, detection, None)
    }

    fn advance(
        &mut self,
        output: ControlOutput,
        detection_pose: Option<Pose>,
        detection_captured_ms: Option<f64>,
    ) -> Result<(), String> {
        let now = self.now();
        let physics = self.limits.physics;
        if output.state == ControlState::TrackingLost && self.stop.is_none() {
            self.stop = Some((now, self.plant.distance_m));
        }
        let ControlOutput {
            target: command,
            estimated_pose,
            recovering: recovery_active,
            ..
        } = output;
        let actual_pose = self.plant.pose();
        if let Some(station_m) = output.rejoined_station_m {
            self.progress.rejoin(
                actual_pose,
                &self.limits.segments,
                self.course.lane_width,
                station_m,
            );
        }
        let actuation = actuation_for_motion(physics, command, output.speed_mps, recovery_active);
        self.commands.push(CommandFrame {
            at_ms: now,
            actual_pose,
            course_progress_m: self.progress.distance_m,
            estimated_pose,
            detection_pose,
            detection_captured_ms,
            command,
            requested_pwm: actuation.pwm.get(),
            cross_track_error_m: self.cross_track,
            recovery_active,
            plant: self.plant.sample(),
        });
        let previous_distance = self.plant.distance_m;
        self.plant.advance(actuation);
        let pose = self.plant.pose();
        let speed = self.plant.speed_mps();
        if ![pose.x, pose.y, pose.yaw, speed, self.plant.distance_m]
            .into_iter()
            .all(f64::is_finite)
        {
            return Err("Simulation physics diverged".into());
        }
        let travelled = self.plant.distance_m - previous_distance;
        self.cross_track = self.progress.advance(
            pose,
            &self.limits.segments,
            travelled,
            speed,
            recovery_active,
        );

        self.follow_ticks += usize::from(!recovery_active);
        self.stalled_ticks = if travelled < 1e-8 {
            self.stalled_ticks + 1
        } else {
            0
        };
        if let Some((at_ms, _)) = self.stop {
            let applied = self.now() - at_ms
                >= physics.simulation.command_delay_s * 1000.0 + self.limits.step_ms;
            if (applied && speed.abs() <= 0.004) || self.commands.len() >= self.limits.tick_budget {
                self.status = Some(RunStatus::TrackingLost);
            }
        } else if self.progress.distance_m >= self.limits.target_distance {
            self.status = Some(RunStatus::Completed);
        } else if self.stalled_ticks >= self.limits.stall_ticks {
            self.status = Some(RunStatus::Stalled);
        } else if self.follow_ticks >= self.limits.follow_tick_budget
            || self.commands.len() >= self.limits.tick_budget
        {
            self.status = Some(RunStatus::TimeLimit);
        }
        Ok(())
    }

    pub fn finish(self, noise_seed: Option<u64>) -> Result<SimulationResult, String> {
        let elapsed_ms = self.commands.len() as f64 * self.limits.step_ms;
        let status = self.status.ok_or("Simulation is still running")?;
        let plant = self.plant.sample();
        let (sum, max) = self
            .commands
            .iter()
            .fold((0.0_f64, 0.0_f64), |(sum, max), frame| {
                (
                    sum + frame.cross_track_error_m.powi(2),
                    max.max(frame.cross_track_error_m),
                )
            });
        let count = self.commands.len();
        let result = SimulationResult {
            status,
            initial_detection: self.initial,
            noise_seed: noise_seed.unwrap_or(0),
            elapsed_ms,
            final_pose: self.plant.pose(),
            final_state: plant,
            physics: self.limits.physics,
            step_ms: self.limits.step_ms,
            detection_period_ms: self.period_ms,
            position_noise_std_m: noise_seed.map_or(0.0, |_| POSITION_NOISE_M),
            yaw_noise_std_rad: noise_seed.map_or(0.0, |_| YAW_NOISE_RAD),
            disturbances: Vec::new(),
            metrics: SimulationMetrics {
                distance_m: self.plant.distance_m,
                requested_laps: self.laps,
                completed_laps: self.progress.distance_m / self.limits.perimeter,
                cross_track_rmse_m: (sum / count as f64).sqrt(),
                cross_track_max_m: max,
                command_count: count,
                recoveries_completed: self.progress.recoveries_completed,
            },
            commands: self.commands,
        };

        Ok(result)
    }
}

/// Fast preview uses plant truth. Noisy samples are diagnostics only.
pub fn simulate(
    course: &SimulationCourse,
    initial: PoseSeed,
    options: SimulationOptions,
) -> Result<SimulationResult, String> {
    let mut runner = Runner::new(course.clone(), initial, options.laps)?;
    let mut rng = NormalRng::new(options.seed);
    let stride = runner.capture_stride();
    while runner.status.is_none() {
        let tick = runner.commands.len();
        let detection = if tick == 0 {
            Some(initial.pose)
        } else {
            tick.is_multiple_of(stride)
                .then(|| noisy_pose(runner.plant.pose(), &mut rng))
        };
        runner.preview_tick(detection)?;
    }
    runner.finish(Some(options.seed))
}

struct NormalRng {
    state: u64,
    spare: Option<f64>,
}

impl NormalRng {
    fn new(seed: u64) -> Self {
        Self {
            state: seed,
            spare: None,
        }
    }

    fn uniform(&mut self) -> f64 {
        let mut z = self.state.wrapping_add(0x9e3779b97f4a7c15);
        self.state = z;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^= z >> 31;
        ((z >> 11) as f64 + 0.5) / ((1_u64 << 53) as f64)
    }

    fn normal(&mut self) -> f64 {
        if let Some(value) = self.spare.take() {
            return value;
        }
        let radius = (-2.0 * self.uniform().ln()).sqrt();
        let angle = 2.0 * PI * self.uniform();
        self.spare = Some(radius * angle.sin());
        radius * angle.cos()
    }
}

fn noisy_pose(pose: Pose, rng: &mut NormalRng) -> Pose {
    Pose {
        x: pose.x + rng.normal() * POSITION_NOISE_M,
        y: pose.y + rng.normal() * POSITION_NOISE_M,
        yaw: wrap_angle(pose.yaw + rng.normal() * YAW_NOISE_RAD),
    }
}
