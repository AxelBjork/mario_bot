# Technology stack and development environment

## Architecture

| Component | Technology and responsibility |
| --- | --- |
| Desktop HTTPS | Rust with Tokio, Axum, axum-server, rustls with its ring provider, and tower-http. Serves the phone app and the calibration, mapping, and printable tag endpoints over a local network. |
| Calibration and mapping | Native OpenCV 4.5.4 via `opencv-rust` 0.94.4 for planar board calibration. Rust with `nalgebra` 0.34 and `levenberg-marquardt` 0.15 initializes and refines a metric floor map from overlapping tag views. Each floor tag has an `x`, `y`, and yaw. The mapper solves for a separate 3D camera pose per view. |
| Phone vision | OpenCV 4.5.4 and opencv_contrib 4.5.4 run in an Emscripten worker. The C++ bridge detects AprilTag `36h11` and fits the camera against floor tags. Shared Rust fits the kart on the floor from calibrated rays and known tag-corner heights. The simulator exercises this path with rendered pixels. Android Chrome capture is the next source. |
| Phone app and control | Rust compiled to `wasm32-unknown-unknown` with `wasm-bindgen` and `web-sys`. HTML and CSS provide the UI. The app uses browser camera and Canvas APIs. A small JavaScript worker adapter bridges Rust and OpenCV's WASM memory. The repository's Cargo configuration enables `web_sys_unstable_apis` for Web Bluetooth. |
| Shared logic and replay | `kart-core` owns geometry and course formats, an extended Kalman pose estimator that fuses signed encoder odometry with timestamped camera poses, a turn-radius-aware receding-horizon trajectory planner, and BuWizz packet encoding. Recorded-session replay uses the same estimator and planner. The phone integration remains a placeholder. |
| Hardware-free simulation | The `kart-sim` CLI and fast HTTPS mode simulate the V3 plant, odometry and pose detections. Synthetic camera mode builds the same plant and planner for WASM, then feeds them estimates from tag pixels. Both modes use the HTTPS map and lap timeline. |
| Kart hardware | BuWizz 3.0 with an encoder-equipped Powered Up rear drive motor on PU1 and encoder-equipped Powered Up steering on PU2. The design uses the hub's speed and position modes and reads back encoder data over GATT. Motor fit, gearing, calibration, and firmware behavior require a bench test. |

The separate 72037 LDraw layout in `models/72037-buwizz-layout.mpd` explores the requested BuWizz 3.0 Pro hub and two BuWizz PF motors. Those motors do not supply encoder feedback, so the sketch does not meet the hardware assumptions in the row above and is not a drop-in replacement for the current controller. See [`ldraw/README.md`](ldraw/README.md) for the setup and design limits.

During setup, the phone sends tag observations to the desktop and loads the resulting map and virtual path. During a run, vision and steering run on the phone. Chrome opens the BLE device chooser from a user gesture, subscribes to the BuWizz application characteristic, and sends motor targets directly to the hub. The intended phone driver owns arming, stale-command stops, and the hub watchdog. [Chrome Web Bluetooth](https://developer.chrome.com/docs/capabilities/bluetooth) · [BuWizz 3.0 API 3.22](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

The estimator is a three-state EKF over map-frame `x`, `y`, and yaw. Signed drive-encoder deltas and the measured steering encoder angle drive its bicycle-model prediction; camera-derived map-frame poses update that prediction. The initial camera noise assumption is 2 cm position standard deviation and 0.05 rad yaw standard deviation; outlier poses are rejected. Late camera observations are downweighted by capture age, but the current filter does not yet rewind and replay odometry for out-of-sequence measurements. Encoder-derived speed is separately low-pass filtered for gear changes. Course edits update the map and trajectory planner; they do not act as kart-pose measurements.

The trajectory planner projects onto the closed path and searches ahead for a checkpoint with curvature no greater than `tan(max_steer) / wheelbase`, which corresponds to minimum turn radius `wheelbase / tan(max_steer)`. On a blocked turn, the simulator can search bounded forward, reverse, and forward arcs that reach a downstream tangent inside a declared empty 1.25 m recovery radius. It checks speed and steering around the changes of direction and confirms the rejoin before resuming pursuit. `kart-sim` supplies the simulated clearance to the shared planner. Reverse motor response, actual steering limits, and stop timing need hardware calibration before floor trials.

## Environment

The reference host is the existing Ubuntu 22.04 x86-64 development container. The table gives the tool versions observed in the container or pinned for this project. `Cargo.lock` pins the Rust library versions.

| Tool | Version or requirement |
| --- | --- |
| Rust and Cargo | Rustup with Rust 1.100.1, the native host target, and `wasm32-unknown-unknown`. Rustfmt and Clippy are useful for checks. |
| wasm-bindgen CLI | Exactly **0.2.105** to match the pinned Rust crate. The corresponding `web-sys` and `js-sys` versions are **0.3.82**. |
| Emscripten | **3.1.64** through emsdk, with `emcmake` and `em++`. Use the SDK's Node runtime. |
| Native OpenCV | **4.5.4**, including development headers and ArUco from contrib. `pkg-config --modversion opencv4` should report 4.5.4. |
| Browser OpenCV | **4.5.4** for both upstream and contrib sources. The vision build script downloads and caches them under `build/vendor`. |
| System build tools | A C++17 compiler, Clang/libclang, CMake, Ninja, pkg-config, Bash, Python 3, Git, curl, CA certificates, OpenSSL, and tar/xz. The container has Clang 14, CMake 3.22.1, Ninja 1.10.1, pkg-config 0.29.2, Python 3.10, and OpenSSL 3. |
| Phone | Android Chrome in the foreground, a rear camera, and BLE. The phone must reach the desktop over the local network and trust its HTTPS certificate. The desktop needs no BLE adapter. |

From the repository root, run `scripts/setup-dev.sh` in the Ubuntu 22.04 x86-64 container. It installs any missing system packages with `sudo` (or directly when run as root), then installs Rust 1.100.1, the matching wasm-bindgen CLI, and emsdk 3.1.64 for the current developer user. `rust-toolchain.toml` selects the pinned Rust version whenever commands run in this workspace. Setup is safe to rerun. This works with the existing Balancer Bot base image and does not require its GUI launcher or a new devcontainer.

The script installs emsdk at `$HOME/.local/share/mario-bot/emsdk` by default. `scripts/build-web.sh` activates that SDK automatically. To use `emcc` or `emcmake` directly in an interactive shell, source `"${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}/emsdk_env.sh"`. The emsdk installer supplies its own Node runtime; installing Ubuntu's `emscripten` package in the existing image ran into a Node package conflict.

## Build and run

From the repository root, with Cargo and the matching wasm-bindgen CLI on `PATH`:

```sh
cargo build --locked -p kart-server
scripts/build-web.sh
```

`scripts/build-web.sh` looks for emsdk under `MARIO_EMSDK` or `$HOME/.local/share/mario-bot/emsdk`. It also accepts an activated SDK on `PATH`. The script builds `web/vision.js` and `web/vision.wasm`, the phone Rust module in `web/pkg/`, and a separate build with the simulated plant in `web/sim-pkg/`.

Run `scripts/smoke-toolchains.sh` to validate the native and browser toolchains, a synthetic camera lap, and the simulator CLI and HTTPS API. The check runs without a phone or kart. With Playwright and its Chromium installed, run `node scripts/smoke-camera-browser.mjs https://localhost:8444/` against the simulator to exercise the camera panel and timeline.

Run `cargo run --locked` from the repository root for the hardware-free baseline. The binary bundles `examples/demo-course.json` and the timestamped map-frame pose in `examples/demo-pose.json`. It follows the compact loop for three laps and writes `runs/demo/result.json` and `runs/demo/result.svg`. The optional course `anchors` field supplies the handles for the browser editor. The `path` field supplies the sampled centerline for the simulator. The demo studies ±30° available steering with hypothetical ±32° hard stops. Override the inputs, output directory, lap count, or deterministic noise seed with `--course`, `--pose`, `--output-dir`, `--laps`, and `--seed`. The JSON contains the effective physics config, requested and applied motion, motor telemetry, simulated poses, recovery status and the number of verified rejoins. The SVG charts requested and applied speed and steering.

The same binary serves the interactive simulation UI over HTTPS. For a local-only self-signed certificate, create the ignored `certs/` directory and certificate/key pair:

```sh
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout certs/server-key.pem -out certs/server.pem \
  -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'
cargo run --locked -p kart-sim -- serve
```

Open `https://localhost:8444/` and trust or accept the local certificate in the browser. The server defaults to the demo course, pose, one lap, and seed 1. Set `--address`, `--cert`, `--key`, `--course`, `--pose`, `--laps`, or `--seed` after `serve` to override them. The page receives a complete command sequence and plays it locally. Track edits submit the updated path and recalculate the trajectory. The map stays in world coordinates while you pan or zoom the view.

The simulator API serves the bundled scenario and trace at `GET /api/demo`. Use `POST /api/simulate` with JSON containing `path` in metres and `lane_width` in metres. The path closes from its last point back to its first. Vehicle settings, lap count, and seed come from server startup. If an edit moves or rotates the first segment, the starting pose follows it and preserves the configured offset and heading relative to that segment. Each request can contain at most 1 MiB, and one simulation runs at a time. Invalid course geometry returns HTTP 422. A busy server returns HTTP 503. The simulation caps each trace at 30,000 control samples and 600,000 integration steps, with a tighter control budget for paths with many segments.

Course JSON optionally accepts a `physics` object with `vehicle`, `drive`, `steering` and `simulation` groups. Omitted values within those groups use the V3 defaults in [physics.rs](crates/sim/src/physics.rs). For explicit physics, `vehicle.wheelbase_m` and `steering.max_angle_rad` must match `rig.wheelbase` and `rig.max_steer`. Legacy courses that omit `physics` keep those two geometry values from their rig and scale the default front and rear CG distances proportionally. `drive.neutral_mode` accepts `coast` or `active_brake`. The command delay and output cadence must be integer multiples of the physics step, and the 100 ms synthetic detection period must be an integer multiple of the output cadence.

Supply a TLS certificate and private key as PEM files under the ignored `certs/` directory. The certificate must include the LAN hostname or IP used in the phone's URL as a subject alternative name. For a local CA, install its public root certificate on the test phone and ensure Chrome trusts the page before using camera or Bluetooth. Start the phone server from the repo root so it can find `web/`.

```sh
cargo run --locked -p kart-server -- serve 0.0.0.0:8443 certs/server.pem certs/server-key.pem
cargo run --locked -p kart-server -- replay recordings/session.json
```

Use `https://<desktop-LAN-host>:8443/` on the phone. Keep TLS credentials and raw session recordings out of Git.

## Validation status

- **Environment setup verified:** `scripts/setup-dev.sh` completed successfully as `vscode` in the Ubuntu 22.04 x86-64 Balancer Bot based container on 2026-11-29. It confirmed Rust 1.100.1, wasm-bindgen CLI 0.2.105, emsdk 3.1.64, and OpenCV 4.5.4. This validates setup only; the web build was not rerun as part of setup.
- **Smoke build verified before the estimator/planner update:** `scripts/smoke-toolchains.sh` passed in this container. Native Rust/OpenCV served a temporary-TLS AprilTag 23 BMP, the Rust phone WASM initialized and processed dummy observations, and Emscripten OpenCV WASM detected AprilTag 23 and fit a synthetic planar pose at the expected 0.500 m depth. This verifies the toolchain boundary, not tracking accuracy.
- **V3 simulation baseline verified:** On Ubuntu 22.04 x86-64 with Rust 1.100.1, the eight-anchor demo with seed 1 completed three laps in 54.54 s and one lap in 18.42 s. The one-lap result had approximately 13 mm cross-track RMS and zero reverse commands. The HTTPS smoke check verifies matching CLI and browser traces, recalculation after track edits, the 80 ms initial delay, motor limits, and completion of sharp rectangle laps clockwise and counterclockwise. These are synthetic simulation results.
- **Application status:** The synthetic camera uses the shared browser vision worker. Live camera capture, steering, and BLE control on the phone remain to be integrated.
- **Hardware validation:** With wheels raised, verify BLE discovery, motor and encoder behavior, stopping, watchdog expiry, and disarmed reconnect. Then compare handheld tracking against a measured floor map and a scan-built map. Enable brief blind turns only after measured wheel odometry and stopping distances fit the available clearance.
