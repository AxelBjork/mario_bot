//! Local Linux bench tool. The HTTPS server never receives motor permissions.
mod bluez;
mod mock;
mod session;

use anyhow::{bail, ensure, Context, Result};
use bluer::Address;
use session::{Mode, Pulse};
use tokio::signal::unix::{signal, SignalKind};

const USAGE: &str = "\
kart-ble scan
kart-ble monitor ADDRESS
kart-ble pulse ADDRESS --arm PF5 PF6 PU3

Use a Bluetooth address from scan, or 'mock' for a hardware-free session.
Monitor subscribes to status until Ctrl+C. Pulse runs once for 350 ms.
PF5 and PF6 are signed raw duties (-25..25). PU3 is a motor position
(-15..15 encoder units, 0 leaves servo off). Use only on a raised bench
with the 88013 centred at encoder zero. Ctrl+C requests an early stop.";

#[derive(Debug, PartialEq)]
enum Command {
    Scan,
    Mock(Mode),
    Connect(Address, Mode),
}

fn parse(args: &[&str]) -> Result<Command> {
    let (address, mode) = match args {
        ["scan"] => return Ok(Command::Scan),
        ["monitor", address] => (address, Mode::Monitor),
        ["pulse", address, "--arm", a, b, c] => (
            address,
            Mode::Pulse(Pulse::new(a.parse()?, b.parse()?, c.parse()?)?),
        ),
        _ => bail!(USAGE),
    };
    if *address == "mock" {
        return Ok(Command::Mock(mode));
    }
    ensure!(
        address.len() == 17
            && address
                .split(':')
                .all(|pair| pair.len() == 2 && pair.bytes().all(|b| b.is_ascii_hexdigit())),
        "Expected AA:BB:CC:DD:EE:FF or mock"
    );
    Ok(Command::Connect(
        address.parse().context("Invalid Bluetooth address")?,
        mode,
    ))
}

/// Preserve both failures when a session error also prevents clean shutdown.
fn after_cleanup(result: Result<()>, cleanup: Result<()>) -> Result<()> {
    match (result, cleanup) {
        (Err(cause), Err(error)) => Err(cause.context(format!("{error:#}"))),
        (result, cleanup) => result.and(cleanup),
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.is_empty() || args == ["--help"] || args == ["-h"] {
        println!("{USAGE}");
        return Ok(());
    }
    let command = parse(&args.iter().map(String::as_str).collect::<Vec<_>>())?;
    let mut interrupt = signal(SignalKind::interrupt())?;
    let mut terminate = signal(SignalKind::terminate())?;
    let cancel = async {
        tokio::select! {
            _ = interrupt.recv() => (),
            _ = terminate.recv() => (),
        }
    };
    match command {
        Command::Mock(mode) => mock::run(mode, cancel).await,
        Command::Scan => bluez::run(None, cancel).await,
        Command::Connect(addr, mode) => bluez::run(Some((addr, mode)), cancel).await,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn motion_requires_explicit_target_arm_and_bounded_values() {
        for args in [
            vec!["pulse", "mock", "20", "0", "0"],
            vec!["pulse", "mock", "--arm", "-26", "0", "0"],
            vec!["pulse", "mock", "--arm", "0", "26", "0"],
            vec!["pulse", "mock", "--arm", "0", "0", "16"],
            vec!["pulse", "mock", "--arm", "0", "0", "0"],
            vec!["pulse", "auto", "--arm", "10", "0", "0"],
            vec!["monitor", "mock", "--arm"],
            vec!["monitor", "AA:BB:CC:DD:EE:+F"],
        ] {
            assert!(parse(&args).is_err());
        }
        assert_eq!(
            parse(&["monitor", "mock"]).unwrap(),
            Command::Mock(Mode::Monitor)
        );
        assert!(parse(&["pulse", "AA:BB:CC:DD:EE:FF", "--arm", "25", "-25", "15"]).is_ok());
    }
}
