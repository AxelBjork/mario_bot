use super::*;

const RIG: DriveModel = DriveModel {
    wheelbase: 0.25,
    kart_width: 0.20,
    speed: 1.,
    corner_accel_mps2: 1.,
    max_steer: 0.5,
    lookahead: 0.25,
};

fn controller() -> Controller {
    Controller::new(
        Track {
            path: &[[-2., 0.], [2., 0.], [2., 1.], [-2., 1.]],
            lane_width: 0.6,
            drive: &RIG,
        },
        ControllerConfig::default(),
    )
    .unwrap()
}

#[test]
fn tracker_rejects_stale_out_of_order_future_and_impossible_fixes() {
    let mut tracker = PoseTracker::default();
    let pose = Pose::default();
    assert!(tracker.observe(pose, 100., 105., RIG));
    for (capture, arrival) in [(99., 110.), (100., 120.), (121., 120.), (150., 400.)] {
        assert!(!tracker.observe(pose, capture, arrival, RIG));
    }
    assert!(!tracker.observe(Pose { x: 2., ..pose }, 160., 160., RIG));
    assert_eq!(tracker.captured_ms(), Some(100.));
    assert!(tracker.observe(Pose { x: 0.1, ..pose }, 200., 205., RIG));
    assert_eq!(tracker.speed_mps(), 0.5);
    assert_eq!(tracker.observed_motion_mps(320.), Some(1.));
    assert_eq!(tracker.observed_motion_mps(321.), None);
    assert_eq!(
        tracker.estimate(300.).unwrap().x,
        tracker.estimate(449.).unwrap().x
    );
    assert!(tracker.estimate(450.).is_none());
}

#[test]
fn late_fix_cannot_hide_a_missed_deadline_without_a_tick() {
    let mut c = controller();
    let at = TimestampMs;
    let pose = Pose::default();
    assert!(!c.observe(at(0.), at(0.), pose));
    assert_eq!(c.tick(at(0.)).state, ControlState::Disarmed);
    c.arm(at(0.)).unwrap();
    assert!(c.observe(at(0.), at(0.), pose));
    assert!(c.tick(at(249.)).target.speed > 0.);
    assert!(!c.observe(at(250.), at(250.), pose));
    assert_eq!(c.tick(at(300.)).state, ControlState::TrackingLost);
    assert_eq!(c.tick(at(301.)).target, STOP);
    c.arm(at(310.)).unwrap();
    assert!(!c.observe(at(311.), at(300.), pose));
    assert_eq!(c.tick(at(311.)).target, STOP);
    assert!(c.observe(at(320.), at(320.), pose));
    assert!(c.tick(at(320.)).target.speed > 0.);
    c.stop(at(321.));
    assert!(!c.observe(at(322.), at(322.), pose));
    assert_eq!(c.tick(at(322.)).target, STOP);
}

#[test]
fn backwards_clock_faults_and_invalid_times_are_rejected() {
    for invalid in [f64::NAN, -1., f64::INFINITY] {
        assert!(TimestampMs::try_from(invalid).is_err());
    }
    let mut c = controller();
    c.arm(TimestampMs(100.)).unwrap();
    let tick = c.tick(TimestampMs(99.));
    assert_eq!(tick.state, ControlState::Fault);
    assert_eq!(tick.target, STOP);
    assert!(c.arm(TimestampMs(99.)).is_err());
}
