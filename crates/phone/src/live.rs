//! Phone-local, forward-only control. JS owns the monotonic clock, camera and
//! serialized GATT writes. The default profile is for the disconnected mock.
use kart_core::{
    buwizz::{self, Feedback},
    control::{Controller, ControllerConfig, Event, Session, Target, TimestampMs},
    Course, DriveModel, Pose,
};
use serde::{Deserialize, Serialize};
use serde_json::json;
use wasm_bindgen::prelude::*;

const PORT: u8 = 3;

fn decode<T: serde::de::DeserializeOwned>(data: &str) -> Result<T, JsError> {
    serde_json::from_str(data).map_err(|error| JsError::new(&error.to_string()))
}

fn time(ms: f64) -> Result<TimestampMs, JsError> {
    TimestampMs::try_from(ms).map_err(JsError::new)
}

#[wasm_bindgen]
pub fn hub_protocol() -> String {
    json!({
        "service": buwizz::SERVICE, "application": buwizz::APPLICATION,
        "timeout": buwizz::BRAKE_ON_TIMEOUT, "watchdog": buwizz::WATCHDOG,
        "pwm": buwizz::SIMPLE_PWM, "brake": buwizz::BRAKE,
        "position": buwizz::position_mode(PORT), "status": buwizz::STATUS_ID
    })
    .to_string()
}

#[wasm_bindgen]
pub fn hub_feedback(bytes: &[u8]) -> Result<String, JsError> {
    let report =
        buwizz::Status::decode(bytes, PORT).ok_or_else(|| JsError::new("Invalid BuWizz status"))?;
    Ok(
        json!({"feedback":report.feedback,"flags":report.flags,"currents":report.currents_a,
        "temperature":report.temperature_c})
        .to_string(),
    )
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Reference {
    pf5: i8,
    pf6: i8,
    steering: i32,
}

impl Reference {
    fn packet(self) -> Option<[u8; 21]> {
        if self.pf5.unsigned_abs() > 25
            || self.pf6.unsigned_abs() > 25
            || self.steering.unsigned_abs() > 15
        {
            return None;
        }
        buwizz::motor_data(PORT, self.steering, self.pf5, self.pf6)
    }
}

#[wasm_bindgen]
pub fn motor_packet(data: &str) -> Result<Vec<u8>, JsError> {
    decode::<Reference>(data)?
        .packet()
        .map(Vec::from)
        .ok_or_else(|| JsError::new("Motor reference out of bounds"))
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Calibration {
    id: String,
    speed_mps: f64,
    pf5: i8,
    pf6: i8,
    angle_rad: f64,
    left_counts: i32,
    right_counts: i32,
    command_delay_ms: f64,
}

impl Calibration {
    fn validate(&self, drive: DriveModel) -> Result<(), &'static str> {
        if self.id.trim().is_empty()
            || self.id == "mock"
            || !(0.0..=500.).contains(&self.command_delay_ms)
            || !(drive.speed..=0.5).contains(&self.speed_mps)
            || !(drive.max_steer..=1.5).contains(&self.angle_rad)
            || ![self.pf5, self.pf6]
                .iter()
                .all(|duty| (1..=25).contains(&duty.unsigned_abs()))
            || self.left_counts.signum() == self.right_counts.signum()
            || ![self.left_counts, self.right_counts]
                .iter()
                .all(|n| (1..=15).contains(&n.unsigned_abs()))
        {
            return Err("Check measured profile, signed PF duties, opposite PU3 endpoints and course limits");
        }
        Ok(())
    }

    fn reference(&self, target: Target) -> Reference {
        let duty = (target.speed / self.speed_mps).clamp(0., 1.);
        let angle = (target.steering.0 / self.angle_rad).clamp(-1., 1.);
        let end = if angle >= 0. {
            self.left_counts
        } else {
            self.right_counts
        };
        Reference {
            pf5: (duty * f64::from(self.pf5)).round() as i8,
            pf6: (duty * f64::from(self.pf6)).round() as i8,
            steering: (angle.abs() * f64::from(end)).round() as i32,
        }
    }
}

fn course(data: &str) -> Result<Course, JsError> {
    let course: Course = decode(data)?;
    course.validate().map_err(JsError::new)?;
    if course
        .floor
        .tags
        .keys()
        .chain(course.rig.markers.keys())
        .any(|&id| id >= 587)
        || course.rig.markers.values().any(|corners| {
            corners
                .iter()
                .zip(corners.iter().cycle().skip(1))
                .any(|(a, b)| {
                    let edge = (a[0] - b[0]).hypot(a[1] - b[1]).hypot(a[2] - b[2]);
                    !(0.001..=1.).contains(&edge)
                })
        })
    {
        return Err(JsError::new(
            "Check AprilTag IDs and measured marker corners in metres",
        ));
    }
    Ok(course)
}

#[wasm_bindgen]
pub fn validate_course(data: &str) -> Result<(), JsError> {
    course(data).map(|_| ())
}

#[wasm_bindgen]
pub struct LiveController {
    controller: Controller,
    session: Session,
    calibration: Calibration,
    captured: Option<TimestampMs>,
}

#[wasm_bindgen]
impl LiveController {
    #[wasm_bindgen(constructor)]
    pub fn new(data: &str, id: String, profile: Option<String>) -> Result<Self, JsError> {
        let course = course(data)?;
        let drive = course.rig.drive;
        let calibration = if let Some(data) = profile {
            let measured: Calibration = decode(&data)?;
            measured.validate(drive).map_err(JsError::new)?;
            measured
        } else {
            Calibration {
                id: "mock".into(),
                speed_mps: drive.speed,
                pf5: 10,
                pf6: -10,
                angle_rad: drive.max_steer,
                left_counts: 10,
                right_counts: -10,
                command_delay_ms: 80.,
            }
        };
        let config = ControllerConfig {
            command_delay_s: calibration.command_delay_ms / 1000.,
            simulated_recovery: None,
        };
        let controller = Controller::new(course.track(), config.clone()).map_err(JsError::new)?;
        let session = Session::new(course, id, calibration.id.clone(), config);
        Ok(Self {
            controller,
            session,
            calibration,
            captured: None,
        })
    }

    pub fn arm(&mut self, now: f64) -> Result<(), JsError> {
        let at = time(now)?;
        self.controller.arm(at).map_err(JsError::new)?;
        self.session.events.push(Event::Arm { at });
        self.captured = None;
        Ok(())
    }

    pub fn observe(&mut self, now: f64, captured: f64, data: &str) -> Result<bool, JsError> {
        let at = time(now)?;
        let captured = time(captured)?;
        let pose: Pose = decode(data)?;
        let accepted = self.controller.observe(at, captured, pose);
        self.session.events.push(Event::Pose {
            at,
            captured,
            pose,
            reprojection_rms_px: None,
        });
        if accepted {
            self.captured = Some(captured);
        }
        Ok(accepted)
    }

    pub fn tick(&mut self, now: f64) -> Result<String, JsError> {
        let at = time(now)?;
        let output = self.controller.tick(at);
        let target = output.target;
        self.session.events.push(Event::Tick {
            at,
            target: Some(target),
        });
        Ok(
            json!({"state":output.state,"pose":output.estimated_pose, "captured":self.captured,
            "target":target,"reference":self.calibration.reference(target)})
            .to_string(),
        )
    }

    pub fn feedback(&mut self, now: f64, data: &str) -> Result<(), JsError> {
        let at = time(now)?;
        let data: Feedback = decode(data)?;
        if !data.healthy {
            self.controller.fault(at);
        }
        self.session.events.push(Event::Feedback { at, data });
        Ok(())
    }

    pub fn written(
        &mut self,
        now: f64,
        requested: f64,
        data: &str,
        error: Option<String>,
    ) -> Result<(), JsError> {
        let at = time(now)?;
        let reference: Reference = decode(data)?;
        if error.is_some() {
            self.controller.fault(at);
        }
        self.session.events.push(Event::Write {
            at,
            requested_at: Some(time(requested)?),
            speed: reference.pf5.into(),
            pf6: Some(reference.pf6.into()),
            steering: reference.steering,
            error,
        });
        Ok(())
    }

    pub fn stop(&mut self, now: f64, reason: String) -> Result<(), JsError> {
        let at = time(now)?;
        self.controller.stop(at);
        self.session.events.push(Event::Stop { at, reason });
        Ok(())
    }

    pub fn recording(&self) -> Result<String, JsError> {
        serde_json::to_string(&self.session).map_err(|e| JsError::new(&e.to_string()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn measured_signs_endpoints_and_packet_limits() {
        let mut cal = Calibration {
            id: "test".into(),
            speed_mps: 0.3,
            pf5: -16,
            pf6: 20,
            angle_rad: 0.25,
            left_counts: -10,
            right_counts: 12,
            command_delay_ms: 80.,
        };
        let drive = DriveModel {
            speed: 0.3,
            wheelbase: 0.2,
            kart_width: 0.25,
            corner_accel_mps2: 0.2,
            max_steer: 0.25,
            lookahead: 0.25,
        };
        cal.validate(drive).unwrap();
        let target = |speed, rad| Target {
            speed,
            steering: kart_core::control::SteeringRadians(rad),
        };
        let r = cal.reference(target(0.15, 0.125));
        assert_eq!((r.pf5, r.pf6, r.steering), (-8, 10, -5));
        assert_eq!(
            r.packet().unwrap(),
            buwizz::motor_data(3, -5, -8, 10).unwrap()
        );
        assert_eq!(cal.reference(target(-1., -1.)).steering, 12);
        assert_eq!(cal.reference(target(-1., -1.)).pf5, 0);
        cal.left_counts = 10;
        assert!(cal.validate(drive).is_err());
        cal.left_counts = -10;
        cal.pf6 = 26;
        assert!(cal.validate(drive).is_err());
        assert!(Reference { pf5: 26, ..r }.packet().is_none());
    }
}
