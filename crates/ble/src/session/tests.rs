use super::*;
use crate::mock::{fixture, mock_reports, Mock};
use anyhow::bail;
use futures_util::stream;
use std::future::pending;
use tokio::time::sleep;

fn pulse() -> Mode {
    Mode::Pulse(Pulse::new(10, -20, -12).unwrap())
}

#[tokio::test(start_paused = true)]
async fn one_command_then_release_servo_and_brake() {
    let mut writer = Mock::default();
    let start = Instant::now();
    run(&mut writer, mock_reports(), pulse(), pending())
        .await
        .unwrap();
    assert_eq!(start.elapsed(), Duration::from_millis(100) + PULSE);
    assert_eq!(
        writer.0,
        vec![
            BRAKE_ON_TIMEOUT.to_vec(),
            WATCHDOG.to_vec(),
            SIMPLE_PWM.to_vec(),
            BRAKE.to_vec(),
            vec![0x50, 16, 16, 21, 16],
            WATCHDOG.to_vec(),
            buwizz::motor_data(3, -12, 10, -20).unwrap().to_vec(),
            WATCHDOG.to_vec(),
            SIMPLE_PWM.to_vec(),
            BRAKE.to_vec(),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn monitor_and_reconnect_never_write() {
    let mut writer = Mock::default();
    for _ in 0..2 {
        run(&mut writer, mock_reports(), Mode::Monitor, sleep(MAX_AGE))
            .await
            .unwrap();
    }
    assert!(writer.0.is_empty());
}

#[tokio::test(start_paused = true)]
async fn bad_initial_data_prevents_arming() {
    for (index, value) in [(1, 0x19), (1, 0), (38, 0), (38, 255), (42, 3)] {
        let mut writer = Mock::default();
        let mut bad = fixture();
        bad[index] = value;
        assert!(run(&mut writer, stream::iter([bad]), pulse(), pending())
            .await
            .is_err());
        assert!(writer.0.is_empty());
    }
}

#[tokio::test(start_paused = true)]
async fn configuration_time_counts_towards_the_status_deadline() {
    #[derive(Default)]
    struct Slow(Mock);
    impl Writer for Slow {
        async fn write(&mut self, data: &[u8]) -> Result<()> {
            sleep(Duration::from_millis(25)).await;
            self.0.write(data).await
        }
    }
    let mut writer = Slow::default();
    let late = stream::once(async {
        sleep(Duration::from_millis(250)).await;
        fixture()
    });
    let reports = stream::iter([fixture()]).chain(late).chain(mock_reports());
    let err = run(&mut writer, reports, pulse(), pending())
        .await
        .unwrap_err();
    assert!(err.to_string().contains("Stale"));
    let Slow(Mock(log)) = writer;
    assert!(!log.iter().any(|p| p[0] == 0x31));
    assert!(log.ends_with(&[SIMPLE_PWM.to_vec(), BRAKE.to_vec()]));
}

#[tokio::test(start_paused = true)]
async fn stop_signal_preempts_watchdog_and_disarms() {
    let mut writer = Mock::default();
    let cancel = sleep(Duration::from_millis(140));
    run(
        &mut writer,
        mock_reports(),
        Mode::Pulse(Pulse::new(5, 0, 0).unwrap()),
        cancel,
    )
    .await
    .unwrap();
    assert!(writer.0.ends_with(&[
        buwizz::motor_data(3, 0, 5, 0).unwrap().to_vec(),
        BRAKE.to_vec()
    ]));
}

#[tokio::test(start_paused = true)]
async fn stale_disconnected_or_invalid_reports_stop_motion() {
    for fault in [None, Some(vec![1]), Some(vec![1; 54]), Some(vec![0x23])] {
        let mut writer = Mock::default();
        let reports = mock_reports().take(2).chain(
            stream::once(async {
                sleep(Duration::from_millis(20)).await;
                fault.clone()
            })
            .filter_map(std::future::ready),
        );
        let stale = fault == Some(vec![0x23]);
        let reports = reports.chain(stream::pending().take(usize::from(stale)));
        let err = run(&mut writer, reports, pulse(), pending())
            .await
            .unwrap_err();
        if stale {
            assert!(err.to_string().contains("Stale"));
        }
        assert_eq!(writer.0.iter().filter(|p| p[0] == 0x31).count(), 1);
        assert!(writer.0.ends_with(&[SIMPLE_PWM.to_vec(), BRAKE.to_vec()]));
    }
}

#[tokio::test(start_paused = true)]
async fn failed_and_stalled_writes_do_not_retry_motion() {
    struct Fail(Mock, bool);
    impl Writer for Fail {
        async fn write(&mut self, data: &[u8]) -> Result<()> {
            self.0.write(data).await?;
            if data[0] == 0x31 {
                if self.1 {
                    pending::<()>().await
                }
                bail!("GATT failure");
            }
            Ok(())
        }
    }
    for stalled in [true, false] {
        let mut writer = Fail(Mock::default(), stalled);
        let err = run(&mut writer, mock_reports(), pulse(), pending())
            .await
            .unwrap_err();
        assert_eq!(err.to_string().contains("timed out"), stalled);
        let Fail(Mock(log), _) = writer;
        assert!(log.ends_with(&[
            buwizz::motor_data(3, -12, 10, -20).unwrap().to_vec(),
            SIMPLE_PWM.to_vec(),
            BRAKE.to_vec()
        ]));
        assert_eq!(log.iter().filter(|p| p[0] == 0x31).count(), 1);
    }
}

#[derive(Default)]
struct DelayedMotor {
    completed: Mock,
}

impl Writer for DelayedMotor {
    async fn write(&mut self, data: &[u8]) -> Result<()> {
        if data[0] == 0x31 {
            sleep(Duration::from_millis(75)).await;
        }
        self.completed.write(data).await
    }
}

#[tokio::test(start_paused = true)]
async fn interrupt_during_motor_write_finishes_it_before_braking() {
    let mut writer = DelayedMotor::default();
    let start = Instant::now();
    run(
        &mut writer,
        mock_reports(),
        pulse(),
        sleep(Duration::from_millis(120)),
    )
    .await
    .unwrap();
    assert_eq!(start.elapsed(), Duration::from_millis(175));
    assert!(writer.completed.0.ends_with(&[
        buwizz::motor_data(3, -12, 10, -20).unwrap().to_vec(),
        SIMPLE_PWM.to_vec(),
        BRAKE.to_vec(),
    ]));
}

#[tokio::test(start_paused = true)]
async fn cancellation_at_readiness_never_submits_motion() {
    let mut writer = Mock::default();
    run(
        &mut writer,
        mock_reports(),
        pulse(),
        sleep(Duration::from_millis(100)),
    )
    .await
    .unwrap();
    assert!(!writer.0.iter().any(|packet| packet[0] == 0x31));
    assert!(writer.0.ends_with(&[SIMPLE_PWM.to_vec(), BRAKE.to_vec()]));
}

#[tokio::test(start_paused = true)]
async fn steering_can_move_before_write_ack_but_excess_travel_stops_the_pulse() {
    for travel in [-12_i32, -21] {
        let mut writer = DelayedMotor::default();
        let reports = mock_reports().enumerate().map(|(i, mut bytes)| {
            if i >= 2 {
                bytes[42..46].copy_from_slice(&travel.to_le_bytes());
            }
            bytes
        });
        let result = run(&mut writer, reports, pulse(), pending()).await;
        if travel == -12 {
            result.unwrap();
        } else {
            assert!(result.unwrap_err().to_string().contains("outside +/-20"));
            assert!(writer.completed.0.ends_with(&[
                buwizz::motor_data(3, -12, 10, -20).unwrap().to_vec(),
                SIMPLE_PWM.to_vec(),
                BRAKE.to_vec(),
            ]));
        }
    }
}

#[tokio::test(start_paused = true)]
async fn status_flood_cannot_starve_braking() {
    let mut writer = Mock::default();
    let flood = stream::once(async {
        sleep(Duration::from_millis(5)).await;
        fixture()
    })
    .chain(stream::repeat(fixture()));
    let reports = mock_reports().take(2).chain(flood);
    let error = run(&mut writer, reports, pulse(), pending())
        .await
        .unwrap_err();
    assert!(error.to_string().contains("backlog"));
    assert!(writer.0.ends_with(&[SIMPLE_PWM.to_vec(), BRAKE.to_vec()]));
}

#[tokio::test(start_paused = true)]
async fn setup_fault_and_both_stop_errors_are_reported() {
    #[derive(Default)]
    struct Broken(Mock);
    impl Writer for Broken {
        async fn write(&mut self, data: &[u8]) -> Result<()> {
            self.0.write(data).await?;
            bail!("link error on {:02x}", data[0])
        }
    }
    let mut writer = Broken::default();
    let error = run(&mut writer, mock_reports(), pulse(), pending())
        .await
        .unwrap_err();
    let detail = format!("{error:#}");
    for reason in [
        "Stop unconfirmed",
        "link error on 34",
        "link error on 50",
        "link error on 30",
    ] {
        assert!(detail.contains(reason), "{detail}");
    }
    let Broken(Mock(log)) = writer;
    assert_eq!(
        log,
        [
            BRAKE_ON_TIMEOUT.to_vec(),
            SIMPLE_PWM.to_vec(),
            BRAKE.to_vec()
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn unrelated_response_cannot_hide_a_queued_fault_before_motion() {
    let mut writer = Mock::default();
    let mut fault = fixture();
    fault[1] |= 1;
    let reports = mock_reports()
        .take(2)
        .chain(stream::iter([vec![0x23], fault]));
    let error = run(&mut writer, reports, pulse(), pending())
        .await
        .unwrap_err();
    assert!(error.to_string().contains("hub errors"));
    assert!(!writer.0.iter().any(|packet| packet[0] == 0x31));
    assert!(writer.0.ends_with(&[SIMPLE_PWM.to_vec(), BRAKE.to_vec()]));
}

#[tokio::test(start_paused = true)]
async fn acknowledgement_at_the_deadline_cannot_advance_setup() {
    #[derive(Default)]
    struct Late(Mock);
    impl Writer for Late {
        async fn write(&mut self, data: &[u8]) -> Result<()> {
            self.0.write(data).await?;
            if data == BRAKE_ON_TIMEOUT {
                sleep(WRITE_LIMIT).await;
            }
            Ok(())
        }
    }
    let mut writer = Late::default();
    let error = run(&mut writer, mock_reports(), pulse(), pending())
        .await
        .unwrap_err();
    assert!(error.to_string().contains("0x34 write timed out"));
    let Late(Mock(log)) = writer;
    assert_eq!(
        log,
        [
            BRAKE_ON_TIMEOUT.to_vec(),
            SIMPLE_PWM.to_vec(),
            BRAKE.to_vec()
        ]
    );
}
