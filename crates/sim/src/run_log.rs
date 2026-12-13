//! Local, write-only simulator archive. No recordings are served over HTTP.
use csv::Writer;
use kart_core::{Course, Pose, Tag, Track};
use kart_sim::camera::{Faults, Motion, View};
use kart_sim::{RunStatus, SimulationCourse, SimulationResult};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{
    fs::{self, File},
    io,
    path::Path,
    sync::atomic::{AtomicU64, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};

pub const ROOT: &str = "runs/sim-server";

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
enum Renderer {
    Scene,
    Markers,
}

#[derive(Serialize, Deserialize)]
struct Video {
    source: Renderer,
    motion: Motion,
    period: f64,
    interactive: bool,
    #[serde(rename = "dropEvery")]
    drop_every: u32,
    faults: Faults,
    effects: std::collections::BTreeMap<String, f64>,
}

#[derive(Serialize, Deserialize)]
pub struct Capture {
    at_ms: f64,
    pose: Option<Pose>,
    tags: Vec<Tag>,
    view: Option<View>,
    motion: Option<Motion>,
    errors: Option<std::collections::BTreeMap<String, f64>>,
    processing_ms: Option<f64>,
    dropped: Option<bool>,
    #[serde(default, skip_deserializing)]
    accepted_at_ms: Option<f64>,
}

#[derive(Serialize, Deserialize)]
pub struct Observations {
    video: Option<Video>,
    pub frames: Vec<Capture>,
    #[serde(default)]
    delay_ms: u32,
    pub tracking_stop_ms: Option<f64>,
}

impl Observations {
    pub fn roof_tags(&self) -> bool {
        matches!(
            self.video.as_ref().map(|v| &v.source),
            Some(Renderer::Scene)
        )
    }

    fn source(&self) -> &'static str {
        match self.video.as_ref().map(|v| &v.source) {
            Some(Renderer::Scene) => "synthetic_3d",
            Some(Renderer::Markers) => "synthetic_markers",
            None => "projected_camera",
        }
    }

    pub fn validate(&mut self, result: &SimulationResult) -> Result<(), &'static str> {
        let period = result.detection_period_ms;
        let stride = (period / result.step_ms).round() as usize;
        if self
            .video
            .as_ref()
            .is_some_and(|v| v.period != period || v.faults.delay_ms != self.delay_ms)
            || self.delay_ms > 1_000
            || self.frames.len() != result.commands.len().div_ceil(stride)
            || self.frames.iter().enumerate().any(|(i, f)| {
                (f.at_ms - i as f64 * period).abs() > 1e-6
                    || (self.video.is_some()
                        && (f.view.is_none()
                            || f.motion.is_none()
                            || f.dropped == Some(true) && f.pose.is_some()))
                    || f.tags.len() > 10
                    || f.tags.iter().any(|t| {
                        t.corners.iter().any(|kart_core::Pixel([x, y])| {
                            !(0.0..960.0).contains(x) || !(0.0..720.0).contains(y)
                        })
                    })
            })
        {
            return Err("Invalid capture cadence or tag bounds");
        }
        let mut stop_seen = false;
        for tick in &result.commands {
            stop_seen |= self.tracking_stop_ms == Some(tick.at_ms);
            if let Some(time) = tick.detection_captured_ms {
                let Some(frame) = self.frames.get_mut((time / period).round() as usize) else {
                    return Err("Unknown accepted capture");
                };
                let available = time + f64::from(self.delay_ms);
                if frame.at_ms != time
                    || available > tick.at_ms
                    || tick.at_ms - available >= result.step_ms + 1e-6
                    || frame.pose.is_none()
                    || tick.detection_pose != frame.pose
                    || frame.accepted_at_ms.is_some()
                {
                    return Err("Inconsistent accepted pose");
                }
                frame.accepted_at_ms = Some(tick.at_ms);
            } else if tick.detection_pose.is_some() {
                return Err("Missing accepted capture timestamp");
            }
        }
        if stop_seen != self.tracking_stop_ms.is_some()
            || stop_seen != matches!(result.status, RunStatus::TrackingLost)
        {
            return Err("Invalid tracking stop");
        }
        Ok(())
    }
}

pub fn new_id() -> String {
    static NEXT: AtomicU64 = AtomicU64::new(0);
    let time = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    format!(
        "{:x}-{:x}",
        time.as_nanos(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    )
}

pub fn valid_id(id: &str) -> bool {
    (16..=64).contains(&id.len()) && id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-')
}

pub fn save(
    root: &Path,
    id: &str,
    course: &SimulationCourse,
    result: &SimulationResult,
    camera: Option<(&Observations, Course)>,
) -> io::Result<()> {
    if !valid_id(id) {
        return Err(io::Error::other("Invalid run ID"));
    }
    fs::create_dir_all(root)?;
    let dest = root.join(id);
    if dest.is_dir() {
        return Ok(());
    }
    let tmp = root.join(format!(".{}.tmp", new_id()));
    fs::create_dir(&tmp)?;
    let write = write_files(&tmp, id, course, result, camera).and_then(|_| fs::rename(&tmp, &dest));
    if write.is_err() {
        let _ = fs::remove_dir_all(&tmp);
        // A concurrent retry may have won the rename.
        if dest.is_dir() {
            return Ok(());
        }
    }
    write
}

fn table(dir: &Path, name: &str, header: &str) -> io::Result<Writer<File>> {
    let mut writer = Writer::from_path(dir.join(name))?;
    writer.write_record(header.split(','))?;
    Ok(writer)
}

fn pose_fields(p: Option<Pose>) -> [Option<f64>; 3] {
    [p.map(|v| v.x), p.map(|v| v.y), p.map(|v| v.yaw)]
}

fn write_files(
    dir: &Path,
    id: &str,
    course: &SimulationCourse,
    result: &SimulationResult,
    camera: Option<(&Observations, Course)>,
) -> io::Result<()> {
    let camera = if let Some((observations, calibration)) = camera {
        // Include rejected fixes and deliver them at the same tick as the worker.
        let fixes = observations.frames.iter().filter_map(|f| {
            Some((
                f.at_ms + f64::from(observations.delay_ms),
                kart_sim::PoseSeed {
                    at_ms: f.at_ms,
                    pose: f.pose?,
                },
            ))
        });
        let profile = format!("{}-v1", observations.source().replace('_', "-"));
        let session =
            kart_sim::camera::record_sensor_session(calibration, id, &profile, result, fixes)
                .map_err(io::Error::other)?;
        if observations.video.is_some() {
            serde_json::to_writer(File::create(dir.join("camera.json"))?, observations)?;
        }
        serde_json::to_writer(File::create(dir.join("session.json"))?, &session)?;
        Some(observations)
    } else {
        None
    };
    let perimeter = Track {
        path: &course.path,
        lane_width: course.lane_width,
        drive: &course.rig,
    }
    .perimeter()
    .map_err(io::Error::other)?;
    let metadata = json!({
        "schema_version": 1, "run_id": id,
        "source": camera.map_or("fast_preview", Observations::source),
        "initial_detection": result.initial_detection, "start_pose": result.commands[0].actual_pose,
        "course": course, "physics": result.physics, "noise_seed": result.noise_seed,
        "speed_limit_mps": course.rig.speed,
        "corner_accel_limit_g": course.rig.corner_accel_mps2 / result.physics.vehicle.gravity,
        "step_ms": result.step_ms, "detection_period_ms": result.detection_period_ms,
        "elapsed_ms": result.elapsed_ms, "status": result.status, "metrics": result.metrics,
        "position_noise_std_m": result.position_noise_std_m, "yaw_noise_std_rad": result.yaw_noise_std_rad,
    });
    serde_json::to_writer_pretty(File::create(dir.join("metadata.json"))?, &metadata)?;
    let mut samples = table(dir, "samples.csv", concat!(
        "at_ms,course_progress_m,actual_x_m,actual_y_m,actual_yaw_rad,estimated_x_m,estimated_y_m,estimated_yaw_rad,",
        "detection_x_m,detection_y_m,detection_yaw_rad,detection_captured_ms,pose_age_ms,",
        "requested_speed_mps,requested_steering_rad,requested_pwm,recovery_active,cross_track_error_m,",
        "actual_speed_mps,actual_steering_rad,left_pwm,right_pwm,ramped_pwm,left_current_a,right_current_a,",
        "left_wheel_omega_rad_s,right_wheel_omega_rad_s,left_motor_omega_rad_s,right_motor_omega_rad_s,",
        "left_torque_nm,right_torque_nm,longitudinal_accel_mps2,longitudinal_accel_g,lateral_accel_g,lateral_acceleration_warning"
    ))?;
    let mut events = table(dir, "events.csv", "at_ms,event")?;
    let mut recovery = false;
    let mut previous_pwm = 0.0;
    let mut last_motion = 0.0;
    let mut last_capture = None;
    for i in 0..=result.commands.len() {
        let tick = result.commands.get(i);
        let at = i as f64 * result.step_ms;
        let state = tick.map_or(&result.final_state, |f| &f.plant);
        let actual = tick.map_or(result.final_pose, |f| f.actual_pose);
        let progress = tick.map_or(result.metrics.completed_laps * perimeter, |f| {
            f.course_progress_m
        });
        let error = tick.map_or_else(
            || result.final_cross_track_error(course),
            |f| f.cross_track_error_m,
        );
        let captured = tick.and_then(|f| f.detection_captured_ms);
        last_capture = captured.or(last_capture);
        samples.serialize((
            at,
            progress,
            pose_fields(Some(actual)),
            pose_fields(tick.and_then(|f| f.estimated_pose)),
            pose_fields(tick.and_then(|f| f.detection_pose)),
            captured,
            last_capture.map(|t| at - t),
            (
                tick.map(|f| f.command.speed),
                tick.map(|f| f.command.steering.0),
                tick.map(|f| f.requested_pwm),
                tick.map(|f| f.recovery_active),
            ),
            error,
            (
                state.actual_speed_mps,
                state.actual_steering_rad,
                state.left_pwm,
                state.right_pwm,
                state.ramped_pwm,
                state.left_current_a,
                state.right_current_a,
                state.left_wheel_omega_rad_s,
                state.right_wheel_omega_rad_s,
                state.left_motor_omega_rad_s,
                state.right_motor_omega_rad_s,
                state.left_torque_nm,
                state.right_torque_nm,
            ),
            (
                state.longitudinal_accel_mps2,
                state.longitudinal_accel_g,
                state.lateral_accel_g,
                state.lateral_acceleration_warning,
            ),
        ))?;
        if let Some(frame) = tick {
            if recovery != frame.recovery_active {
                recovery = frame.recovery_active;
                events.serialize((
                    at,
                    if recovery {
                        "recovery_start"
                    } else {
                        "recovery_end"
                    },
                ))?;
            }
            if recovery && previous_pwm * frame.requested_pwm < 0.0 {
                events.serialize((at, "reversal_request"))?;
            }
            previous_pwm = frame.requested_pwm;
            if camera.and_then(|c| c.tracking_stop_ms) == Some(frame.at_ms) {
                events.serialize((at, "tracking_stop"))?;
            }
        }
        if last_motion * state.actual_speed_mps < 0.0 {
            events.serialize((at, "speed_zero_crossing"))?;
        }
        if state.actual_speed_mps != 0.0 {
            last_motion = state.actual_speed_mps;
        }
    }
    events.serialize((result.elapsed_ms, result.status))?;
    samples.flush()?;
    events.flush()?;
    if let Some(camera) = camera {
        let mut observations = table(
            dir,
            "observations.csv",
            "at_ms,x_m,y_m,yaw_rad,accepted,accepted_at_ms",
        )?;
        let mut tags = table(
            dir,
            "tags.csv",
            "at_ms,tag_id,x0_px,y0_px,x1_px,y1_px,x2_px,y2_px,x3_px,y3_px",
        )?;
        for frame in &camera.frames {
            observations.serialize((
                frame.at_ms,
                pose_fields(frame.pose),
                frame.accepted_at_ms.is_some(),
                frame.accepted_at_ms,
            ))?;
            for tag in &frame.tags {
                tags.serialize((frame.at_ms, tag.id, tag.corners))?;
            }
        }
        observations.flush()?;
        tags.flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use kart_sim::{simulate, SimulationOptions};

    #[test]
    fn incomplete_runs_are_published_and_failed_writes_clean_up() {
        let root = std::env::temp_dir().join(new_id());
        let mut course: SimulationCourse = serde_json::from_str(crate::DEFAULT_COURSE).unwrap();
        let initial = serde_json::from_str(crate::DEFAULT_POSE).unwrap();
        let mut trace = simulate(&course, initial, SimulationOptions { laps: 1, seed: 1 }).unwrap();
        for status in [RunStatus::TimeLimit, RunStatus::Stalled] {
            trace.status = status;
            let id = new_id();
            save(&root, &id, &course, &trace, None).unwrap();
            let events = fs::read_to_string(root.join(id).join("events.csv")).unwrap();
            assert!(events
                .trim_end()
                .ends_with(serde_json::to_value(status).unwrap().as_str().unwrap()));
        }
        let failed = new_id();
        course.path.clear();
        assert!(save(&root, &failed, &course, &trace, None).is_err());
        assert!(!root.join(failed).exists());
        assert_eq!(fs::read_dir(&root).unwrap().count(), 2);
        fs::remove_dir_all(root).unwrap();
    }
}
