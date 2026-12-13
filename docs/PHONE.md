# Phone setup and commissioning

Start in **Mock hub**. The app runs the camera, Rust controller and output supervisor locally. The desktop serves files, prints tags, solves calibration and mapping, and replays downloaded runs. The separate [KDE bench tool](BUWIZZ.md) can test a hub without a phone. Use only one controller at a time.

**Validation status, 2026-12-13** — Desktop Chromium passed with generated camera pixels and simulated GATT. The target Android phone, hub firmware, steering assembly, motor polarity, braking distance and radio loss behavior still need physical tests. Keep the kart secured with wheels raised for initial output checks. Keep hub power within reach. A successful write cannot establish that the kart stopped.

## Start the app

From the repository root with the [native and WASM toolchains](TECH_STACK.md) installed, use a certificate trusted by the phone. Its subject alternative names must include the desktop LAN hostname or IP you open. Keep the private key under ignored `certs/`. Use a trusted network since the server has no login.

```sh
scripts/build-web.sh
cargo run --locked -p kart-server -- serve 0.0.0.0:8443 certs/server.pem certs/server-key.pem
```

Open `https://<desktop-LAN-host>:8443/` in foreground Android Chrome. Confirm **Disarmed · Mock hub**. No Bluetooth permission is requested on startup. Start the camera and grant permission. The [camera feed](../web/camera.js) requests the rear camera at 1280 × 960 and uses the actual stream settings. Keep the same lens, orientation, zoom and crop. The app checks reported settings, which may omit optical or stabilization changes. Recalibrate if the view changes. Physical automatic mode requires a stored stream with a matching device ID and rear facing mode.

## Set up the course without motors

1. Print the board and tags from **Course setup** on A4 landscape at 100%. Measure the black square and centre pitch in metres. Defaults are 0.045 and 0.059. Keep board tags 0–11 flat. Use 12–24 for the floor and 25–26 on the kart.
2. Capture 8–100 varied board views with at least four distinct board tags per view. Include tilted views and different parts of the image. Select **Calibrate**. Check accuracy independently across the working field. Clear and repeat if the lens or board geometry changes.
3. For the first trial survey tag centres and orientations on a level floor. Paste a floor map and choose **Use map and reset path**. The following example illustrates the format for two tags one metre apart. Replace the values with your survey. Zero yaw puts the printed top edge toward +Y and the right edge toward +X. Yaw increases counterclockwise in radians.

```json
{"tag_size":0.045,"tags":{"12":{"x":0,"y":0,"yaw":0},"13":{"x":1,"y":0,"yaw":0}}}
```

4. For a separate scan experiment, enter measured floor tag size, capture 2–48 overlapping views with at least two floor tags per view and choose **Build map**. Keep the kart out of the scan. Verify positions and loop closure against independent measurements before using this map.
5. Fill **Measured rig**. Use metres for wheelbase, overall kart width and lookahead, m/s for speed, m/s² for corner acceleration and radians for maximum road-wheel angle. Each mounted tag needs four measured `[x,y,z]` corners clockwise from the decoded top left. The origin is the rear axle centre projected onto the floor, +X forward, +Y left and +Z up. Use separate IDs from the floor. The [demo](../examples/demo-course.json) is simulation data.
6. With setup open, tap the map in driving order to trace a smooth loop. The last point connects to the first. Set the lane width, choose **Apply and save course** and download a backup. The browser stores the applied course locally. Close setup to avoid editing the path while inspecting it.
7. With **Mock hub**, move a tagged surrogate by hand. Check the rear-axle overlay at surveyed points and as visible floor tags change. Arm mock automatic. Test obscuring the kart, losing the camera, hiding the page, pressing Stop and restarting. The mock consumes commands without moving anything. Record pose and yaw errors, dropped frames, frame age and command timing on the target phone.

The worker processes one frame with at most one newer frame waiting. It uses [video frame metadata](https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback) for capture time when available, otherwise presentation or callback time. The displayed age can therefore underestimate sensor-to-command delay. Measure end-to-end delay independently.

## Commission the outputs

1. Complete the [mechanical checks](../models/kart/commissioning-checklist.md) appropriate to the build. Follow the [bench guide](BUWIZZ.md) for wiring and passive telemetry. Record hub firmware, battery, socket mapping, encoder sign, physical centre, backlash, travel and clearances. Use an unloaded motor for initial PU3 tests. Small position commands do not limit servo torque.
2. Close the desktop tool. Choose **Connect BuWizz** and select the intended hub in [Chrome's Bluetooth chooser](https://developer.chrome.com/docs/capabilities/bluetooth). Connection subscribes to status without sending motor commands. Inspect voltage and PU3. Every arm requires a new physical test confirmation and recent healthy status including the expected 88013 on PU3.
3. On the secured bench, hold one pulse button at a time. PF5 and PF6 use ±10 raw duty, PU3 uses ±5 counts. Release requests a stop, with a 350 ms software limit after arming. Servo tests require encoder zero within ±2 counts and stop outside ±20. The app assumes zero is mechanical centre and does no homing. Verify actual motion and stop before the next test. **Disconnect** returns to mock.
4. Verify release, operator stop, browser suspension, stalled writes, link loss, watchdog expiry and disarmed reconnection on the secured rig. Measure time to actual rest. Use the [work packages](WORK_PACKAGES.md) to record MB-9 hub results, MB-18 steering results for V5 and MB-19 chassis results. Establish stopping clearance and the loaded response in a controlled test fixture before allowing floor motion.
5. Only after these checks, enter the measured profile below. Replace every null. Use a unique nonempty ID other than `mock`. Retain the calibration with your test notes. The app cannot verify the measurements.

```json
{
  "id": "",
  "speed_mps": null,
  "pf5": null,
  "pf6": null,
  "angle_rad": null,
  "left_counts": null,
  "right_counts": null,
  "command_delay_ms": null
}
```

Use the signed PF duties that together produce the measured forward speed. Each magnitude must be 1–25 on the raw ±127 scale. The reference speed must cover the course speed and be at most 0.5 m/s. Measure opposite-signed PU3 endpoints of magnitude 1–15 at the same left and right wheel angle. The angle must cover `max_steer` and be at most 1.5 rad. Enter measured command delay from 0 to 500 ms. If measurements do not fit, leave automatic output off.

The [Rust mapping](../crates/phone/src/live.rs) scales duties and each side of the steering range linearly from zero. The speed setting limits the requested target. Ground speed depends on load, voltage and grip. PU3 position control runs on the hub. The app monitors encoder bounds and health. It cannot detect every jam or wrong sign. Automatic driving is forward only. Reversing recovery and assumed clear space belong to the simulator.

## Supervise a run

**Arm physical automatic** can move the kart. Use a clear, surveyed, rounded loop with measured stopping margin and an operator at the power control. Arming requires a pose under 150 ms old with at least two distinct mapped floor tags and a valid kart fit. Drive waits for two accepted post-arm fixes. A run ends on Stop, loss of focus, page hide, a fault, an infeasible forward target or the two-minute limit. Reacquisition never re-arms.

The [supervisor](../web/motor.js) uses a 40 ms command interval, one outstanding write and one replaceable pending command. It checks 100 ms command and write deadlines, 200 ms status freshness and 250 ms pose freshness. It requests brake-on-timeout and a one-second hub watchdog, refreshed every 200 ms. Stop discards queued drive, requests PWM mode and then zero with braking. A stalled GATT write cannot be cancelled reliably. On timeout it disconnects and reports an unconfirmed stop. Browser timers can stall or be suspended. Verify the [BuWizz protocol assumptions](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf#page=6) on the installed firmware.

After stopping, download the last automatic run before starting another or reloading. Save it under ignored `recordings/`. It contains course and profile identifiers, poses, controller ticks, feedback, drive write outcomes and stop events. Bench pulses and physical braking are outside this recording. Replay recomputes targets offline without a radio.

```sh
cargo run --locked -p kart-server -- replay recordings/kart-session.json
```

## Repeat the hardware-free checks

With Playwright and its Chromium installed, set `MARIO_PLAYWRIGHT_MODULE` to the resolvable module name or absolute module directory. Without this variable the phone browser test is skipped.

```sh
MARIO_PLAYWRIGHT_MODULE=playwright BLE_PYTHON=/usr/bin/python3 KART_SWEEP=1 scripts/smoke-toolchains.sh
```

On 2026-12-13 the x86-64 Ubuntu development container passed 57 Rust tests, formatting, Clippy, both Rust WASM builds, private D-Bus tests, native HTTPS geometry and replay, simulator and camera checks. Rust was 1.100.1 and Node was 22.23.2. The run reused existing OpenCV browser assets with `REUSE_VISION_WASM=1`. The [Chromium test](../scripts/smoke-phone.mjs) used a 390 × 844 viewport, a 960 × 720 synthetic media stream, real tag detection, fake GATT in both write modes and native replay. It exercised blackout, reacquisition, operator stop, camera setting changes, page hide, pulse release and link loss. [Fault injection](../scripts/smoke-motor.mjs) covered expiry, serialization, coalescing, write rejection, stalls and watchdog refresh. These checks do not measure phone latency or motor behavior.
