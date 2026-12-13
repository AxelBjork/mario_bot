# BuWizz 3.0 bench tool for Linux

Run `kart-ble` in a terminal on the KDE host. It uses [BlueR](https://docs.rs/bluer/0.17.4/bluer/) to communicate with BlueZ over the system D-Bus. It needs no OpenCV, browser, HTTPS server or TLS credentials. The simulator remains the default Cargo binary.

## Before the hardware arrives

Build with the repository Rust toolchain, a native compiler, pkg-config and D-Bus development headers (`dbus-devel` on Fedora or `libdbus-1-dev` on Ubuntu). These commands use no radio.

```sh
cargo build --locked -p kart-ble
cargo test --locked -p kart-ble -p kart-core
target/debug/kart-ble pulse mock --arm 10 -10 0
target/debug/kart-ble monitor mock
```

Press Ctrl+C to leave the monitor. The mock returns fixed 20 Hz reports and prints the outgoing bytes after a pulse. Its encoder stays at zero. It exercises communication logic without simulating motor physics.

For an integration test, run `/usr/bin/python3 scripts/smoke-ble.py target/debug/kart-ble` with dbus-run-session, dbus-python and PyGObject installed. The script starts a private bus and substitutes a fake BlueZ service for the real adapter.

## Connect on KDE

Enable Bluetooth in System Settings. Close other BuWizz controllers and power on the hub. From a normal desktop terminal in the repository root, run the following commands. Replace the example address with the one from the eight-second scan.

```sh
busctl --system status org.bluez
target/debug/kart-ble scan
target/debug/kart-ble monitor AA:BB:CC:DD:EE:FF
```

If the system bus socket is missing in a container, run the binary on the Linux host. Seeing `hci0` under `/sys` alone does not provide BlueZ access. The tool uses the default adapter, preferring `hci0`. It filters by the BuWizz service UUID, checks for a signal reading and connects only to the requested address. It refuses to take over an existing connection.

Monitor subscribes to the application characteristic without sending motor or configuration commands. It displays voltage, flags, temperature, PU3 motor type and position, health and currents in port order. Check that the encoder responds as expected. Exit with Ctrl+C before starting another command.

## One bench pulse

**Use only with secured, unloaded motors or raised wheels and a reachable hub power button.** Verify motor wiring, steering zero and clearance first. Use an unloaded motor for initial steering tests. The default hub servo gains and output limit are unverified. A small position target does not cap steering torque.

```text
kart-ble pulse ADDRESS --arm PF5 PF6 PU3
```

For example, `target/debug/kart-ble pulse mock --arm 10 0 0` exercises the PF5 packet. Substituting a hub address commands physical motion. Use one output at a time for initial checks.

- PF5 and PF6 are signed raw duties from −25 to 25 on the hub's ±127 scale. The command bypasses both PF lookup tables. Left/right mapping and polarity are uncalibrated.
- PU3 is a motor position target from −15 to 15 encoder counts. Zero leaves the servo off. Nonzero targets require an initial encoder reading within ±2 counts and abort beyond ±20 counts. The tool neither finds mechanical centre nor returns to centre on exit.
- Every pulse requires a nonempty battery flag, no reported hub error and the [88013 motor type 46](https://github.com/pybricks/technical-info/blob/master/assigned-numbers.md) on PU3, as assumed by the [steering fixture](../models/kart/steering-fixture/fixture-commissioning.md). Other PU ports are set to simple PWM with zero output.

The client requests brake-on-timeout and a one-second connection watchdog, initializes PWM at zero, optionally selects the PU3 position servo and waits for another healthy status. It sends one combined 21-byte motor command, refreshes the watchdog during the pulse and requests a stop after 350 ms. Ctrl+C or SIGTERM requests an earlier stop. There is no command backlog, automatic reconnect or automatic re-arm.

The software limits each write to 100 ms and watches for 200 ms gaps in status during operation. At the expected 20 Hz it sees about four reports during a 200 ms wait. As a precaution, 16 reports during one supervised wait or 16 consecutive unrelated replies trigger a stop so queued notifications cannot indefinitely postpone braking. These limits are provisional.

A stop cancels unsent commands. If a write has already started, the client waits only for the remainder of its 100 ms deadline before attempting to release the servo, write zero duty with braking and disconnect. A timed-out D-Bus request may still be in flight. Failed cleanup steps appear alongside the original error. A successful GATT write does not confirm mechanical stopping. See [BuWizz API v3.22, pages 6–12](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf#page=6).

## Verification status

On 2026-12-12 in the Ubuntu 22.04 x86-64 development container with Rust 1.100.1, the Rust tests exercised synthetic packets, timing, arming, stale and invalid status, disconnects, interrupts before and during a write, a status flood, steering motion before acknowledgement and failed or stalled writes. The private D-Bus test exercised service discovery, notification subscription, monitor interruption, GATT writes with and without response, rejection of a motor write, packet order, braking and disconnect. The container lacked the host system bus.

Physical BLE access, firmware compatibility, status cadence, servo response, motor polarity, write latency, watchdog expiry and actual stopping time remain unmeasured. Record these with the firmware version and bench configuration under [MB-9](WORK_PACKAGES.md#3-buwizz-bench) before floor trials. The [phone controller](PHONE.md) uses Web Bluetooth and has passed desktop Chromium tests with fake GATT. Its Android hardware trial is still open.
