//! Single-use bench sessions. Only an explicit pulse can reach the writer.
use anyhow::{ensure, Context, Result};
use futures_util::{Stream, StreamExt};
use kart_core::buwizz::{self, Status, BRAKE, BRAKE_ON_TIMEOUT, SIMPLE_PWM, WATCHDOG};
use std::{
    future::{ready, Future},
    pin::Pin,
    task::Poll,
    time::Duration,
};
use tokio::time::{sleep_until, timeout_at, Instant};

#[cfg(test)]
mod tests;

const PORT: u8 = 3;
const WRITE_LIMIT: Duration = Duration::from_millis(100);
const MAX_AGE: Duration = Duration::from_millis(200);
const REFRESH: Duration = Duration::from_millis(150);
const PULSE: Duration = Duration::from_millis(350);
const FIRST_REPORT: Duration = Duration::from_secs(3);
const MONITOR_GAP: Duration = Duration::from_secs(1);
// At 20 Hz the longest supervised wait normally receives four reports.
const MAX_REPORTS_PER_WAIT: usize = 16;

#[derive(Debug, PartialEq)]
pub enum Mode {
    Monitor,
    Pulse(Pulse),
}

/// Validate all inputs and build both packets before touching the hub.
#[derive(Debug, PartialEq)]
pub struct Pulse {
    motor: [u8; 21],
    servo: Option<[u8; 5]>,
}

impl Pulse {
    pub fn new(pf5: i8, pf6: i8, position: i8) -> Result<Self> {
        ensure!(
            pf5.unsigned_abs() <= 25 && pf6.unsigned_abs() <= 25,
            "PF duties must be -25..25"
        );
        ensure!(
            position.unsigned_abs() <= 15,
            "PU3 position must be -15..15"
        );
        ensure!(
            (pf5, pf6, position) != (0, 0, 0),
            "Use monitor for read-only telemetry"
        );
        let motor =
            buwizz::motor_data(PORT, position.into(), pf5, pf6).context("Invalid motor command")?;
        let servo = if position == 0 {
            None
        } else {
            Some(buwizz::position_mode(PORT).context("Invalid steering port")?)
        };
        Ok(Self { motor, servo })
    }

    fn check(&self, status: Status, phase: Phase) -> Result<()> {
        let f = status.feedback;
        ensure!(
            f.steer_type == buwizz::TECHNIC_LARGE,
            "Expected 88013 on PU3, found type {}",
            f.steer_type
        );
        ensure!(
            f.healthy,
            "Check hub errors and battery (flags {:#04x})",
            status.flags
        );
        if self.servo.is_some() {
            let limit = match phase {
                Phase::Setup => 2,
                Phase::Active => 20,
            };
            ensure!(
                f.steering.unsigned_abs() <= limit,
                "PU3 outside +/-{limit} counts: {}",
                f.steering
            );
        }
        Ok(())
    }
}

#[derive(Clone, Copy)]
enum Phase {
    Setup,
    Active,
}

pub trait Writer {
    async fn write(&mut self, data: &[u8]) -> Result<()>;
}

async fn send(writer: &mut impl Writer, data: &[u8]) -> Result<()> {
    let deadline = Instant::now() + WRITE_LIMIT;
    timeout_at(deadline, writer.write(data))
        .await
        .with_context(|| format!("0x{:02x} write timed out", data[0]))?
        .with_context(|| format!("0x{:02x} write failed", data[0]))?;
    // Tokio may poll a completed write first after the runtime was stalled.
    ensure!(
        Instant::now() < deadline,
        "0x{:02x} write timed out",
        data[0]
    );
    Ok(())
}

type Reports<'a> = Pin<&'a mut dyn Stream<Item = Vec<u8>>>;

async fn report(mut reports: Reports<'_>, deadline: Instant) -> Result<Status> {
    // Look past unrelated replies so they cannot mask an already queued fault.
    for _ in 0..MAX_REPORTS_PER_WAIT {
        let packet = timeout_at(deadline, reports.next())
            .await
            .context("Stale BuWizz telemetry")?
            .context("BuWizz disconnected")?;
        // A report and its timer can both be ready after host suspension.
        ensure!(Instant::now() < deadline, "Stale BuWizz telemetry");
        if packet.first() == Some(&buwizz::STATUS_ID) {
            return Status::decode(&packet, PORT).context("Truncated BuWizz status");
        }
    }
    anyhow::bail!("Too many unrelated replies without BuWizz status")
}

fn display(status: Status) {
    let f = status.feedback;
    println!(
        "{:.2} V  flags={:#04x}  {} C  PU3 type={} position={} healthy={}  currents={:.2?} A",
        f.volts,
        status.flags,
        status.temperature_c,
        f.steer_type,
        f.steering,
        f.healthy,
        status.currents_a
    );
}

/// The session can end normally, on a signal, or with an error. Once a write
/// starts, finish it within its original deadline before submitting another.
struct Guard<'a> {
    reports: Reports<'a>,
    cancel: Pin<&'a mut dyn Future<Output = ()>>,
    pulse: &'a Pulse,
    phase: Phase,
    last: Status,
    stale: Instant,
}

impl Guard<'_> {
    /// Supervise one operation. None means the operator interrupted it.
    async fn watch<T>(&mut self, task: impl Future<Output = T>) -> Result<Option<T>> {
        tokio::pin!(task);
        // Even a continuously ready stream must eventually yield to the
        // write deadline or brake. A backlog this large is unusable for control.
        for _ in 0..MAX_REPORTS_PER_WAIT {
            ensure!(Instant::now() < self.stale, "Stale BuWizz telemetry");
            tokio::select! {
                biased;
                _ = &mut self.cancel => return Ok(None),
                status = report(self.reports.as_mut(), self.stale) => {
                    self.last = status?;
                    self.pulse.check(self.last, self.phase)?;
                    self.stale = Instant::now() + MAX_AGE;
                }
                result = &mut task => return Ok(Some(result)),
            }
        }
        anyhow::bail!("BuWizz status backlog during control")
    }

    async fn write(
        &mut self,
        writer: &mut impl Writer,
        packet: &[u8],
        phase: Phase,
    ) -> Result<bool> {
        // Check the signal and queued reports under the previous limits before
        // submitting anything. Only a submitted motor command permits motion.
        if self.watch(ready(())).await?.is_none() {
            return Ok(false);
        }
        let request = send(writer, packet);
        tokio::pin!(request);
        self.phase = phase;
        if let Poll::Ready(result) = futures_util::poll!(&mut request) {
            return result.map(|()| true);
        }
        match self.watch(&mut request).await {
            Ok(Some(result)) => result.map(|()| true),
            interrupted => {
                // A dropped D-Bus future cannot retract an issued write. Give
                // it the remainder of its 100 ms before writing the brake.
                crate::after_cleanup(interrupted.map(|_| ()), request.await)?;
                Ok(false)
            }
        }
    }

    async fn drive(&mut self, writer: &mut impl Writer) -> Result<()> {
        let pulse = self.pulse;
        let setup: [Option<&[u8]>; 6] = [
            Some(&BRAKE_ON_TIMEOUT),
            Some(&WATCHDOG),
            Some(&SIMPLE_PWM),
            Some(&BRAKE),
            pulse.servo.as_ref().map(|p| p.as_slice()),
            Some(&WATCHDOG),
        ];
        for packet in setup.into_iter().flatten() {
            if !self.write(writer, packet, Phase::Setup).await? {
                return Ok(());
            }
        }

        // A healthy notification after setup is required to issue the target.
        self.last = tokio::select! {
            biased;
            _ = &mut self.cancel => return Ok(()),
            status = report(self.reports.as_mut(), self.stale) => status?,
        };
        self.pulse.check(self.last, Phase::Setup)?;
        let start = Instant::now();
        self.stale = start + MAX_AGE;
        if !self.write(writer, &pulse.motor, Phase::Active).await? {
            return Ok(());
        }
        if self.watch(sleep_until(start + REFRESH)).await?.is_none() {
            return Ok(());
        }
        // Leave a full write deadline before braking.
        if Instant::now() + WRITE_LIMIT < start + PULSE
            && !self.write(writer, &WATCHDOG, Phase::Active).await?
        {
            return Ok(());
        }
        self.watch(sleep_until(start + PULSE)).await?;
        Ok(())
    }
}

async fn stop(writer: &mut impl Writer, pulse: &Pulse) -> Result<()> {
    let mode = if pulse.servo.is_some() {
        send(writer, &SIMPLE_PWM).await
    } else {
        Ok(())
    };
    // Always try braking, even if releasing the servo failed.
    let brake = send(writer, &BRAKE).await;
    crate::after_cleanup(
        mode.context("Could not release servo"),
        brake.context("Brake failed"),
    )
    .context("Stop unconfirmed")
}

pub async fn run(
    writer: &mut impl Writer,
    reports: impl Stream<Item = Vec<u8>>,
    mode: Mode,
    cancel: impl Future<Output = ()>,
) -> Result<()> {
    tokio::pin!(reports, cancel);
    let mut deadline = Instant::now() + FIRST_REPORT;
    loop {
        let last = tokio::select! {
            biased;
            _ = &mut cancel => return Ok(()),
            sample = report(reports.as_mut(), deadline) => sample?,
        };
        let received = Instant::now();
        display(last);
        let Mode::Pulse(ref pulse) = mode else {
            deadline = received + MONITOR_GAP;
            continue;
        };
        pulse.check(last, Phase::Setup)?;
        let mut guard = Guard {
            reports: reports.as_mut(),
            cancel: cancel.as_mut(),
            pulse,
            phase: Phase::Setup,
            last,
            stale: received + MAX_AGE,
        };
        let outcome = guard.drive(writer).await;
        crate::after_cleanup(outcome, stop(writer, pulse).await)?;
        println!("Last PU3 position: {}", guard.last.feedback.steering);
        println!("Brake written. Disarmed.");
        return Ok(());
    }
}
