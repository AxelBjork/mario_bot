use super::*;
use crate::{limits::run_limits, progress::CourseProgress};
use kart_core::Pose;

fn course() -> SimulationCourse {
    serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap()
}

fn initial_pose() -> PoseSeed {
    serde_json::from_str(include_str!("../../../examples/demo-pose.json")).unwrap()
}

#[test]
fn corner_budget_saturates_for_tiny_acceleration() {
    let mut course = course();
    course.rig.corner_accel_mps2 = 1e-40;
    let limits = run_limits(&course, initial_pose(), 1).unwrap();
    assert_eq!(limits.follow_tick_budget, limits.tick_budget);
}

#[test]
fn planner_limits_include_custom_defaults_and_use_configured_gravity() {
    let mut course = course();
    course.rig.speed = 1.70;
    course.rig.corner_accel_mps2 = 5.20;
    course.physics.as_mut().unwrap().vehicle.gravity = 8.0;

    assert!(PlannerLimits {
        speed_mps: Some(1.58),
        corner_accel_g: Some(0.66),
    }
    .apply(&mut course)
    .is_err());
    assert_eq!(course.rig.speed, 1.70);
    assert_eq!(course.rig.corner_accel_mps2, 5.20);

    PlannerLimits {
        speed_mps: Some(1.70),
        corner_accel_g: Some(0.60),
    }
    .apply(&mut course)
    .unwrap();
    assert_eq!(course.rig.speed, 1.70);
    assert_eq!(course.rig.corner_accel_mps2, 4.80);
    assert_eq!(course.physics.unwrap().vehicle.gravity, 8.0);
}

#[test]
fn simulation_completes_laps_with_bounded_commands_and_detections() {
    let course = course();
    let result = simulate(&course, initial_pose(), SimulationOptions::default()).unwrap();
    assert!(matches!(result.status, RunStatus::Completed));
    assert_eq!(result.metrics.requested_laps, 3);
    assert!(result.metrics.completed_laps >= 3.0);
    assert!(result.disturbances.is_empty());
    assert!(result.commands.iter().all(|frame| {
        (0.0..=course.rig.speed).contains(&frame.command.speed)
            && frame.command.steering.0.abs() <= course.rig.max_steer
    }));
    assert!(result
        .commands
        .iter()
        .any(|frame| frame.detection_pose.is_some()));
}

#[test]
fn compact_demo_uses_guarded_steering_without_changing_cad_defaults() {
    let course = course();
    let physics = course.physics_config().unwrap();
    assert_eq!(physics.steering.max_angle_rad, 25f64.to_radians());
    assert!((physics.minimum_radius_m() - 0.532).abs() < 0.001);
    assert_eq!(
        physics.steering.mechanical_stop_rad,
        PhysicsConfig::default().steering.mechanical_stop_rad
    );
    assert_eq!(physics.drive.max_pwm, 0.75);
    assert_eq!(course.rig.speed, 1.50);
    assert_eq!(course.rig.corner_accel_mps2, 2.943);
    assert!(course
        .path
        .iter()
        .all(|[x, y]| x.abs() <= 1.68 && y.abs() <= 0.84));
    let result = simulate(
        &course,
        initial_pose(),
        SimulationOptions { laps: 1, seed: 1 },
    )
    .expect("valid compact demo");
    assert!(matches!(result.status, RunStatus::Completed));
    assert_eq!(result.metrics.recoveries_completed, 0);
    assert!(result
        .commands
        .iter()
        .all(|frame| frame.command.speed >= 0.0 && !frame.recovery_active));

    let mut full_pace = course;
    PlannerLimits {
        speed_mps: Some(1.58),
        corner_accel_g: Some(0.60),
    }
    .apply(&mut full_pace)
    .unwrap();
    let fast = simulate(
        &full_pace,
        initial_pose(),
        SimulationOptions { laps: 1, seed: 1 },
    )
    .expect("valid full-pace compact demo");
    assert!(matches!(fast.status, RunStatus::Completed));
    assert_eq!(fast.metrics.recoveries_completed, 0);
    assert!(fast
        .commands
        .iter()
        .any(|frame| frame.plant.lateral_acceleration_warning));
}

#[test]
fn recovery_credits_only_a_reachable_station_at_verified_rejoin() {
    let path = [[-1.0, 0.0], [1.0, 0.0], [1.0, 1.0], [-1.0, 1.0]];
    let path: Vec<_> = kart_core::closed_segments(&path).collect();
    let mut progress = CourseProgress::new(1.8, 6.0);
    let rejoined = Pose {
        x: 1.0,
        y: 0.2,
        yaw: PI * 0.5,
    };
    progress.advance(rejoined, &path, 0.5, 0.18, true);
    assert_eq!(progress.distance_m, 0.0);
    progress.rejoin(rejoined, &path, 0.42, 2.2);
    assert!((progress.distance_m - 0.4).abs() < 1e-12);
    assert_eq!(progress.recoveries_completed, 1);

    let distant = Pose {
        x: -0.5,
        y: 1.0,
        yaw: PI,
    };
    progress.advance(distant, &path, 0.2, 0.18, true);
    progress.rejoin(distant, &path, 0.42, 4.5);
    assert!((progress.distance_m - 0.4).abs() < 1e-12);
}

#[test]
fn trace_keeps_pose_continuous_across_detection_frames() {
    let course = course();
    let result = simulate(
        &course,
        initial_pose(),
        SimulationOptions { laps: 1, seed: 1 },
    )
    .unwrap();
    assert!(result.disturbances.is_empty());
    for pair in result.commands.windows(2) {
        let [a, b] = pair else { unreachable!() };
        let distance = (b.actual_pose.x - a.actual_pose.x).hypot(b.actual_pose.y - a.actual_pose.y);
        // The true pose advances at the physical speed, including on detection ticks.
        let speed_bound = a
            .plant
            .actual_speed_mps
            .abs()
            .max(b.plant.actual_speed_mps.abs());
        assert!(
            distance <= (speed_bound + 0.005) * 0.020,
            "{distance} m between frames"
        );
    }
}

#[test]
fn reverse_recovery_requests_forward_drive_before_the_plant_stops() {
    // Keep the misaligned start tied to its known recovery course.
    let mut recovery_course = course();
    let radius = 0.62;
    recovery_course.lane_width = 0.52;
    recovery_course.anchors = None;
    recovery_course.path = vec![[0.0, -radius], [0.41, -radius]];
    for side in [1.0, -1.0] {
        for step in 0..=16 {
            let angle = -PI / 2.0 + f64::from(step) * PI / 16.0;
            let round = |value: f64| (value * 1e6).round() / 1e6;
            recovery_course.path.push([
                round(side * (0.82 + radius * angle.cos())),
                round(side * radius * angle.sin()),
            ]);
        }
        recovery_course.path.extend([
            [0.41 * side, radius * side],
            [0.0, radius * side],
            [-0.41 * side, radius * side],
        ]);
    }
    recovery_course
        .path
        .truncate(recovery_course.path.len() - 2);
    let initial = PoseSeed {
        at_ms: 0.0,
        pose: Pose {
            x: 0.80,
            y: -0.62,
            yaw: -0.55,
        },
    };
    let result = simulate(
        &recovery_course,
        initial,
        SimulationOptions { laps: 1, seed: 1 },
    )
    .expect("valid recovery scenario");
    assert!(matches!(result.status, RunStatus::Completed));
    let reverse = result
        .commands
        .iter()
        .position(|frame| frame.command.speed < 0.0)
        .expect("recoverable start needs reverse");
    let forward = result.commands[reverse..]
        .iter()
        .position(|frame| frame.command.speed > 0.0)
        .map(|index| reverse + index)
        .expect("recovery eventually resumes forward drive");
    assert!(result.commands[reverse..forward]
        .iter()
        .all(|frame| frame.requested_pwm < 0.0));
    assert!(result.commands[forward].requested_pwm > 0.0);
    assert!(result.commands[forward].plant.actual_speed_mps < -0.02);
    assert!(result.commands[forward..]
        .iter()
        .all(|frame| frame.command.speed >= 0.0));
}

#[test]
fn sharp_rectangle_completes_in_both_directions_via_bounded_three_point_turns() {
    for side in [1.0, -1.0] {
        let mut course = course();
        course.lane_width = 0.42;
        course.path = vec![
            [0.0, 0.0],
            [0.65, 0.0],
            [1.3, 0.0],
            [1.3, 1.3 * side],
            [0.0, 1.3 * side],
            [-1.3, 1.3 * side],
            [-1.3, 0.0],
            [-0.65, 0.0],
        ];
        let result = simulate(
            &course,
            PoseSeed {
                at_ms: 0.0,
                pose: Pose::default(),
            },
            SimulationOptions { laps: 1, seed: 1 },
        )
        .expect("valid sharp rectangle");
        let allowance = (course.lane_width - course.rig.kart_width) * 0.5;
        assert!(matches!(result.status, RunStatus::Completed));
        assert!((1.0..1.02).contains(&result.metrics.completed_laps));
        assert_eq!(result.metrics.recoveries_completed, 4);
        assert!(result.metrics.cross_track_max_m > allowance);
        assert!(result.final_pose.x.hypot(result.final_pose.y) < 0.04);

        let mut previous_direction = 1.0;
        let mut gear_changes = 0;
        let mut reverse_legs_m = Vec::new();
        let mut current_reverse_m = 0.0;
        for (index, frame) in result.commands.iter().enumerate() {
            let speed = frame.command.speed;
            if speed != 0.0 && speed.signum() != previous_direction {
                assert!(frame.recovery_active);
                assert!(result.commands[index - 1].requested_pwm * previous_direction > 0.0);
                assert!(frame.requested_pwm * speed > 0.0);
                assert!(frame.plant.actual_speed_mps * previous_direction > 0.0);
                gear_changes += 1;
                previous_direction = speed.signum();
                if previous_direction > 0.0 {
                    reverse_legs_m.push(current_reverse_m);
                    current_reverse_m = 0.0;
                }
            }
            if previous_direction < 0.0 {
                current_reverse_m +=
                    (-frame.plant.actual_speed_mps).max(0.0) * result.step_ms / 1000.0;
            }
        }
        assert_eq!(gear_changes, 8);
        assert_eq!(reverse_legs_m.len(), 4);
        assert!(
            reverse_legs_m.iter().all(|distance| *distance >= 0.24),
            "reverse leg distances were {reverse_legs_m:?}"
        );
    }
}

#[test]
fn physics_overrides_require_shared_geometry_and_keep_legacy_defaults() {
    let json = include_str!("../../../examples/demo-course.json");
    let mut legacy: serde_json::Value = serde_json::from_str(json).unwrap();
    legacy.as_object_mut().unwrap().remove("physics");
    legacy["rig"]
        .as_object_mut()
        .unwrap()
        .remove("corner_accel_mps2");
    legacy["rig"]["wheelbase"] = serde_json::json!(0.16);
    legacy["rig"]["max_steer"] = serde_json::json!(0.55);
    let course: SimulationCourse = serde_json::from_value(legacy).unwrap();
    assert_eq!(course.rig.corner_accel_mps2, 0.22);
    assert!(course.physics.is_none());
    let inherited = course.physics_config().unwrap();
    assert_eq!(inherited.vehicle.wheelbase_m, 0.16);
    assert_eq!(inherited.steering.max_angle_rad, 0.55);
    inherited.validate().unwrap();

    let mut contradictory: SimulationCourse = serde_json::from_str(json).unwrap();
    contradictory
        .physics
        .as_mut()
        .unwrap()
        .steering
        .max_angle_rad = 0.37;
    let error = simulate(
        &contradictory,
        initial_pose(),
        SimulationOptions { laps: 1, seed: 1 },
    )
    .unwrap_err();
    assert!(error.contains("agree with the rig"));
}

#[test]
fn cart_outside_track_fails_safe_and_stops() {
    let course = course();
    let seed = PoseSeed {
        at_ms: 0.0,
        pose: Pose {
            x: 10.0,
            y: 10.0,
            yaw: 0.0,
        },
    };
    let result = simulate(&course, seed, SimulationOptions { laps: 1, seed: 1 }).unwrap();
    assert!(matches!(result.status, RunStatus::Stalled));
    assert!(result
        .commands
        .iter()
        .all(|frame| frame.command.speed == 0.0));
}

#[test]
fn seeded_run_is_reproducible() {
    let course = course();
    let options = SimulationOptions { laps: 1, seed: 42 };
    let first = serde_json::to_vec(&simulate(&course, initial_pose(), options).unwrap()).unwrap();
    let second = serde_json::to_vec(&simulate(&course, initial_pose(), options).unwrap()).unwrap();
    assert_eq!(first, second);
}

#[test]
fn invalid_seed_pose_is_rejected() {
    let mut seed = initial_pose();
    seed.pose.x = f64::NAN;
    assert!(simulate(&course(), seed, SimulationOptions::default()).is_err());
}

#[test]
fn rejects_runs_that_exceed_the_tick_budget_at_nominal_speed() {
    let mut course = course();
    course.rig.speed = 0.001;
    let error = simulate(&course, initial_pose(), SimulationOptions::default()).unwrap_err();
    assert!(error.contains("simulation budget"));
}

#[test]
fn svg_contains_map_trails_and_command_charts() {
    let course = course();
    let result = simulate(
        &course,
        initial_pose(),
        SimulationOptions { laps: 1, seed: 1 },
    )
    .unwrap();
    let svg = render_svg(&course, &result);
    assert!(svg.starts_with("<svg "));
    assert!(svg.contains("actual"));
    assert!(svg.contains("Applied"));
    assert!(svg.contains("Driving commands"));
    assert!(svg.ends_with("</svg>\n"));
}

#[test]
fn versioned_replay_requires_arming_and_latches_failed_writes_and_status() {
    use kart_core::control::{ControlState, ControllerConfig, Session};
    use serde_json::json;
    let course = course();
    let calibration = camera::Scene::new(&course, &course.path, None)
        .unwrap()
        .course;
    let pose = initial_pose().pose;
    let session = Session::new(
        calibration,
        "demo".into(),
        "test".into(),
        ControllerConfig::default(),
    );
    let mut log = serde_json::to_value(session).unwrap();
    let fix =
        |at| json!({"kind":"pose","at":at,"captured":at,"pose":pose,"reprojection_rms_px":0.21});
    let tick = |at| json!({"kind":"tick","at":at});
    log["events"] = json!([
        fix(0),tick(0),{"kind":"arm","at":1},fix(2),tick(3),
        {"kind":"write","at":10,"requested_at":4,"speed":30,"steering":-20,"error":"timeout"},
        fix(11),tick(12), {"kind":"arm","at":13},fix(14),tick(15),
        {"kind":"feedback","at":16,"data":{"steering":-20,"steer_type":46,"healthy":false,"volts":10.2}},
        fix(17),tick(18), {"kind":"stop","at":19,"reason":"release"},fix(20),tick(21)
    ]);
    let replay = |json| {
        let session: Session = serde_json::from_value(json).unwrap();
        let mut states = Vec::new();
        session.replay(
            |_, _, _| None,
            |tick| {
                assert_eq!(
                    tick.computed.unwrap().speed > 0.,
                    tick.state == ControlState::Armed
                );
                states.push(tick.state);
            },
        )?;
        Ok::<_, &'static str>(states)
    };
    use ControlState::*;
    assert_eq!(
        replay(log.clone()).unwrap(),
        [Disarmed, Armed, Fault, Armed, Fault, Stopped]
    );
    log["events"][2]["at"] = json!(30);
    assert!(replay(log.clone()).is_err());
    log["events"] = json!([]);
    log["schema_version"] = json!(999);
    assert!(replay(log).is_err());
}
