//! Versioned, ordered inputs and outputs. No platform clock or transport I/O.
use super::*;
use crate::{buwizz::Feedback, vision::Extrinsic};

const VERSION: u32 = 1;

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Event {
    Arm {
        at: TimestampMs,
    },
    Vision {
        at: TimestampMs,
        captured: TimestampMs,
        tags: Vec<Tag>,
    },
    /// Pose at the estimator input, independent of the platform's PnP solver.
    Pose {
        at: TimestampMs,
        captured: TimestampMs,
        pose: Pose,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        reprojection_rms_px: Option<f64>,
    },
    Feedback {
        at: TimestampMs,
        data: Feedback,
    },
    Tick {
        at: TimestampMs,
        target: Option<Target>,
    },
    Stop {
        at: TimestampMs,
        reason: String,
    },
    /// Completion time, requested raw drive and steering references, and outcome.
    Write {
        at: TimestampMs,
        // Legacy logs have one drive channel. Live sessions store PF5 in
        // speed and preserve the independently calibrated PF6 reference.
        speed: i32,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        pf6: Option<i32>,
        steering: i32,
        #[serde(default)]
        requested_at: Option<TimestampMs>,
        #[serde(default)]
        error: Option<String>,
    },
}

impl Event {
    fn time(&self) -> TimestampMs {
        match *self {
            Self::Arm { at }
            | Self::Vision { at, .. }
            | Self::Pose { at, .. }
            | Self::Feedback { at, .. }
            | Self::Tick { at, .. }
            | Self::Stop { at, .. }
            | Self::Write { at, .. } => at,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Session {
    #[serde(default)]
    schema_version: u32,
    pub course: Course,
    profile: Option<Profile>,
    pub events: Vec<Event>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Profile {
    course_id: String,
    profile_id: String,
    controller: ControllerConfig,
}

#[derive(Debug, Serialize)]
pub struct ReplayTick {
    pub at_ms: TimestampMs,
    pub recorded: Option<Target>,
    pub computed: Option<Target>,
    pub state: ControlState,
}

impl Session {
    pub fn new(
        course: Course,
        course_id: String,
        profile_id: String,
        controller: ControllerConfig,
    ) -> Self {
        Self {
            schema_version: VERSION,
            course,
            profile: Some(Profile {
                course_id,
                profile_id,
                controller,
            }),
            events: Vec::new(),
        }
    }

    pub fn replay(
        &self,
        mut fit: impl FnMut(&Camera, &[Point], &[Pixel]) -> Option<Extrinsic>,
        mut emit: impl FnMut(ReplayTick),
    ) -> Result<(), &'static str> {
        self.course.validate()?;
        let config = match (self.schema_version, &self.profile) {
            (0, None) => ControllerConfig::default(),
            (VERSION, Some(profile))
                if !profile.course_id.is_empty() && !profile.profile_id.is_empty() =>
            {
                profile.controller.clone()
            }
            _ => return Err("Unsupported session schema or missing profile"),
        };
        let mut controller = Controller::new(self.course.track(), config)?;
        let mut previous = TimestampMs(0.);
        if self.schema_version == 0 {
            // Old logs had no arm event. Treat the first event as startup only.
            let startup = match self.events.first() {
                Some(Event::Vision { at, captured, .. } | Event::Pose { at, captured, .. })
                    if captured <= at =>
                {
                    *captured
                }
                Some(event) => event.time(),
                None => previous,
            };
            controller.arm(startup)?;
        }
        for event in &self.events {
            let at = event.time();
            if at < previous {
                return Err("Session events are out of order");
            }
            previous = at;
            match event {
                Event::Arm { .. } => controller.arm(at)?,
                Event::Vision { captured, tags, .. } => {
                    if let Some(pose) = vision::locate(&self.course, tags, &mut fit) {
                        controller.observe(at, *captured, pose);
                    }
                }
                Event::Pose { captured, pose, .. } => {
                    controller.observe(at, *captured, *pose);
                }
                Event::Feedback { data, .. } => {
                    if !data.healthy {
                        controller.fault(at);
                    }
                }
                Event::Write {
                    requested_at,
                    error,
                    ..
                } => {
                    if requested_at.is_some_and(|time| time > at) {
                        return Err("Write completed before request");
                    }
                    if error.is_some() {
                        controller.fault(at);
                    }
                }
                Event::Stop { .. } => controller.stop(at),
                Event::Tick { target, .. } => {
                    let output = controller.tick(at);
                    emit(ReplayTick {
                        at_ms: at,
                        recorded: *target,
                        computed: (self.schema_version != 0 || output.estimated_pose.is_some())
                            .then_some(output.target),
                        state: output.state,
                    });
                }
            }
        }
        Ok(())
    }
}
