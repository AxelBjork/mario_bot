# Technology stack and development environment

## Architecture

| Component | Technology and responsibility |
| --- | --- |
| Desktop HTTPS | Rust with Tokio, Axum, axum-server, rustls with its ring provider, and tower-http. Serves the phone app and the calibration, mapping, and printable tag endpoints over a local network. |
| Calibration and mapping | Native OpenCV 4.5.4 via `opencv-rust` 0.94.4 for planar board calibration. Rust with `nalgebra` 0.34 and `levenberg-marquardt` 0.15 initializes and refines a metric floor map from overlapping tag views. Each floor tag has an `x`, `y`, and yaw. The mapper solves for a separate 3D camera pose per view. |
| Phone vision | OpenCV 4.5.4 and opencv_contrib 4.5.4 run in an Emscripten worker. The C++ bridge detects AprilTag `36h11` and fits the camera against floor tags. Shared Rust fits the kart on the floor from calibrated rays and known tag-corner heights. The simulator exercises this path with rendered pixels. The live app feeds the worker from a rear camera stream. |
| Phone app and control | Rust compiled to `wasm32-unknown-unknown` with `wasm-bindgen` and `web-sys`. A JavaScript worker bridges camera frames, Rust and OpenCV. The [phone app](PHONE.md) runs the shared controller locally with a serialized mock or Web Bluetooth writer. |
| Shared logic and replay | `kart-core` owns geometry, course formats, the turn-radius-aware planner, and the absolute-pose tracker. Its [controller](../crates/core/src/control.rs) owns arming, tracking deadlines and planning for both simulation modes and [offline replay](../DESIGN.md#controller-replay). The crate also decodes Powered Up steering feedback. |
| Hardware-free simulation | The HTTPS simulator builds the shared plant and planner for WASM. Choose projected corners or detected pixels in the [video panel](VIDEO.md). The CLI and labeled browser fallback use absolute plant pose and speed. Automated tests also exercise tag rasterization and detection. |
| Linux bench | [kart-ble](BUWIZZ.md) uses BlueR and the BlueZ system D-Bus service for local scan, telemetry and bounded pulse tests. |
| Kart hardware target | BuWizz 3.0 Pro, two independently driven unencoded PF rear motors, and an encoder-equipped Powered Up 88013 for steering. The live design relies on visual pose and speed, with provision for steering angle feedback once calibrated. |

The phone workflow sends tag observations to the desktop for setup, then loads the resulting map and virtual path. During a run, vision and steering run on the phone. Chrome opens the BLE device chooser from a user gesture, subscribes to the BuWizz application characteristic, and sends motor targets directly to the hub. The phone driver owns arming, stale-command stops, and the hub watchdog. [Chrome Web Bluetooth](https://developer.chrome.com/docs/capabilities/bluetooth) · [BuWizz 3.0 API 3.22](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

See the design notes for the vision-only estimator, the current status of the steering encoder and hub accelerometer, and the shared eight-state simulator plant. [Estimator and sensor usage](../DESIGN.md#current-state-estimation-and-sensor-usage) · [Plant states and dynamics](../DESIGN.md#plant-states-and-dynamics)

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
| Phone | Android Chrome in the foreground, a rear camera, and BLE. The phone must reach the desktop over the local network and trust its HTTPS certificate. The phone workflow requires no desktop BLE adapter. The optional Linux bench tool uses the desktop adapter. |

From the repository root, run `scripts/setup-dev.sh` in the Ubuntu 22.04 x86-64 container. It installs any missing system packages with `sudo` (or directly when run as root), then installs Rust 1.100.1, the matching wasm-bindgen CLI, and emsdk 3.1.64 for the current developer user. `rust-toolchain.toml` selects the pinned Rust version whenever commands run in this workspace. Setup is safe to rerun. This works with the existing Balancer Bot base image and does not require its GUI launcher or a new devcontainer.

The script installs emsdk at `$HOME/.local/share/mario-bot/emsdk` by default. `scripts/build-web.sh` activates that SDK automatically. To use `emcc` or `emcmake` directly in an interactive shell, source `"${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}/emsdk_env.sh"`. The emsdk installer supplies its own Node runtime; installing Ubuntu's `emscripten` package in the existing image ran into a Node package conflict.

## Build and run

From the repository root, with Cargo and the matching wasm-bindgen CLI on `PATH`:

```sh
cargo build --locked -p kart-server
scripts/build-web.sh
```

`scripts/build-web.sh` looks for emsdk under `MARIO_EMSDK` or `$HOME/.local/share/mario-bot/emsdk`. It also accepts an activated SDK on `PATH`. The script builds `web/vision.js` and `web/vision.wasm`, the phone Rust module in `web/pkg/`, and a separate build with the simulated plant in `web/sim-pkg/`.

For the simulator map and live camera buffer, run `npm --prefix web ci` and `npm --prefix web run build` with Node 22 and npm. esbuild bundles Three.js, the GLB loader and Meshopt decoder into the ignored `web/sim-3d.js`. The same command bundles the WebCodecs worker with Mediabunny into the ignored `web/clip-worker.js`. The simulator serves all assets locally. The checked-in `web/kart-v5.glb` can be regenerated after [exporting the CAD model](../ldraw/README.md) with `scripts/kart 3d` and running `npm --prefix web run model`. Only CAD changes require this step.

Run `scripts/check-rust.sh` for rustfmt, all workspace tests, strict Clippy and both Rust WASM feature configurations. The workspace includes the Linux BlueZ bench tool and native OpenCV server. Set `CARGO_TARGET_DIR` to redirect build output.

Run `scripts/smoke-toolchains.sh` to validate the native and browser toolchains, the pixel and projected-corner camera trials, and the simulator CLI and HTTPS API. It includes the Rust checks and private D-Bus BLE tests. Set `BLE_PYTHON=/usr/bin/python3` if the default interpreter lacks the system D-Bus bindings. For a Rust-only change with existing browser OpenCV assets, `REUSE_VISION_WASM=1` skips the C++ rebuild. The check runs without a phone or kart. With Playwright and its Chromium installed, run `node scripts/smoke-camera-browser.mjs https://localhost:8444/` to exercise editing, camera coverage, the timeline, and fallback. Set `MARIO_TEST_3D=1` to require WebGL and the bundled scene, and `MARIO_SIM_LOG_ROOT=runs/sim-server` to verify the local server's CSV and session output against the browser result. Also set `MARIO_REPLAY_SERVER=target/debug/kart-server` to compare each projected target with native replay.

Run `cargo run --locked` from the repository root for the hardware-free baseline. The binary bundles `examples/demo-course.json` and the timestamped map-frame pose in `examples/demo-pose.json`. It follows the compact loop for three laps and writes `runs/demo/result.json` and `runs/demo/result.svg`. The optional course `anchors` field supplies the handles for the browser editor. The `path` field supplies the sampled centerline for the simulator. The demo uses ±25° steering, a 1.50 m/s speed target, a 0.30 g (2.943 m/s²) cornering target, and a 75% PWM cap. Override the inputs, output directory, lap count, or deterministic noise seed with `--course`, `--pose`, `--output-dir`, `--laps`, and `--seed`. The JSON contains the effective physics config, requested and applied motion, motor telemetry, simulated poses, recovery status and the number of verified rejoins. The SVG charts requested and applied speed and steering.

The same binary serves the interactive simulation UI over HTTPS. For a local-only self-signed certificate, create the ignored `certs/` directory and certificate/key pair:

```sh
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout certs/server-key.pem -out certs/server.pem \
  -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'
cargo run --locked -p kart-sim -- serve
```

Open `https://localhost:8444/` and trust or accept the local certificate in the browser. The server defaults to the demo course, pose, one lap, and seed 1. Set `--address`, `--cert`, `--key`, `--course`, `--pose`, `--laps`, or `--seed` after `serve` to override them. The browser previews edits as a ghost course and computes a new lap when the user chooses **Run track**. The map and camera stay fixed in world coordinates.

The simulator API serves the bundled scenario, camera footprint, planner limit ranges, and fallback trace at `GET /api/demo`. Use `POST /api/simulate` with JSON containing `path` and `lane_width` in metres. An optional `start` pose has `x` and `y` in metres and `yaw` in radians. The path closes from its last point back to its first. Vehicle settings, lap count, and seed come from server startup. By default the starting pose follows edits to the first segment and preserves its offset and heading relative to that segment. Each simulation request can contain at most 1 MiB, and one simulation runs at a time. Invalid course geometry or planner limits return HTTP 422. A busy server returns HTTP 503. The simulation caps each trace at 30,000 control samples and 600,000 integration steps, with a tighter control budget for paths with many segments.

The simulator accepts [selected video files](VIDEO.md#keep-a-copy-of-a-selected-video) at `POST /api/recordings` with `X-Save-Recording: 1` and a known content length. It streams one original at a time to a private temporary file, verifies the on-disk SHA-256 against the received bytes, then publishes a hard link named by the digest and container extension. The destination filesystem must support hard links. Retries verify any existing copy before reporting success. This route has a separate 4 GiB limit and requires no camera calibration.

[Recent live clips](VIDEO.md#save-recent-live-footage) use the same endpoint with the additional header `X-Recording-Source: live`. MP4 and WebM clips can be up to 52 MiB including the container. The receipt includes a relative `live/` path. `GET /api/recordings/live` returns the aggregate `used` and `limit` in bytes. No recording is served by either endpoint. Use one simulator process per recording directory. Uploads and rotation share a single permit.

The browser posts accepted camera traces as JSON to `POST /api/runs` with a 64 MiB request limit. A submission contains `run_id` and `projected` with the sampled path, optional anchors, planner limits, result and camera captures. An ID alone records the cached native demo. Server recalculations write their own logs. The endpoint returns 204 after writing or recognizing a retry. The simulator does not serve the [recordings](../DESIGN.md#server-side-run-logs). Anyone with access to the simulator can trigger writes, so keep it on a trusted network and monitor free disk space.

The optional `planner_limits` object accepts `speed_mps` from 0.15 up to the loaded physics profile's rounded steady-state speed (1.58 m/s at 75% PWM on the bundled chassis) and `corner_accel_g` from 0.015 to 0.600. Omitted values inherit the loaded course settings. A custom course default outside a range extends that range to include itself. The browser camera worker and HTTPS fallback use the same Rust limits. They constrain the planner's targets, while telemetry reports the plant's actual response to those commands.

Course JSON optionally accepts a `physics` object with `vehicle`, `drive`, `steering` and `simulation` groups. Omitted values within those groups use the bench prototype defaults in [the physics configuration](../crates/sim/src/physics/config.rs). For explicit physics, `vehicle.wheelbase_m` and `steering.max_angle_rad` must match `rig.wheelbase` and `rig.max_steer`. Legacy courses that omit `physics` keep those two geometry values from their rig and scale the default front and rear CG distances proportionally. `drive.neutral_mode` accepts `coast` or `active_brake`. The command delay and output cadence must be integer multiples of the physics step, and the 100 ms synthetic detection period must be an integer multiple of the output cadence.

Supply a TLS certificate and private key as PEM files under the ignored `certs/` directory. The certificate must include the LAN hostname or IP used in the phone's URL as a subject alternative name. For a local CA, install its public root certificate on the test phone and ensure Chrome trusts the page before using camera or Bluetooth. Start the phone server from the repo root so it can find `web/`.

```sh
cargo run --locked -p kart-server -- serve 0.0.0.0:8443 certs/server.pem certs/server-key.pem
cargo run --locked -p kart-server -- replay recordings/session.json
```

Use `https://<desktop-LAN-host>:8443/` on the phone. Keep TLS credentials and raw session recordings out of Git.

## Validation status

- **Shared controller and runner, 2026-12-12.** Linux x86-64, Rust 1.100.1, native OpenCV 4.5.4, wasm-bindgen 0.2.105 and Node 22.23.2. The workspace passed 55 tests, rustfmt, strict Clippy and both WASM checks. The smoke suite rebuilt Rust WASM and reused the installed browser OpenCV assets. Chromium verified the local HTTPS archive and native replay within 1e-9 per target component. The three-lap JSON, SVG and tight-course chassis benchmark matched the pre-refactor files byte for byte. BLE checks used a private mock D-Bus service. No real phone or hub was tested.
- **Projected-camera timing.** Compared the previous local synthetic WASM package with the rebuilt release package in the same Node process. For each configuration, warm up twice and time nine alternating pairs of full default demo laps, from trial construction through result parsing. Median elapsed time with footprint scoring went from 195 to 27 ms after caching segment geometry and comparing squared distances. Without scoring it went from 21 to 19 ms. Both packages produced the same command count and agreed within 1e-8 on targets and clearance. These desktop measurements do not establish phone timing.

- **Environment setup verified:** `scripts/setup-dev.sh` completed successfully as `vscode` in the Ubuntu 22.04 x86-64 Balancer Bot based container on 2026-11-29. It confirmed Rust 1.100.1, wasm-bindgen CLI 0.2.105, emsdk 3.1.64, and OpenCV 4.5.4. This validates setup only; the web build was not rerun as part of setup.
- **Smoke build verified before the estimator/planner update:** `scripts/smoke-toolchains.sh` passed in this container. Native Rust/OpenCV served a temporary-TLS AprilTag 23 BMP, the Rust phone WASM initialized and processed dummy observations, and Emscripten OpenCV WASM detected AprilTag 23 and fit a synthetic planar pose at the expected 0.500 m depth. This verifies the toolchain boundary, not tracking accuracy.
- **Prototype simulation baseline verified:** On Ubuntu 22.04 x86-64 with Rust 1.100.1, the eight-anchor demo with seed 1 (75% PWM, `μ = 1.0`, 1.50 m/s speed limit, 0.30 g cornering limit) completed three laps in 18.24 s and one lap in 6.34 s. The one-lap result had 19.8 mm cross-track RMS and zero reverse commands; full-pace 1.58 m/s and 0.60 g completed one lap in 5.62 s (22.3 mm RMS). The HTTPS smoke check verifies matching CLI and fallback traces, explicit recalculation requests, the 80 ms initial delay, motor limits, and completion of sharp rectangle laps clockwise and counterclockwise. These are synthetic simulation results.
- **Application status:** The [phone integration test](../scripts/smoke-phone.mjs) passed with synthetic pixels and mock GATT in desktop Chromium. Set `MARIO_PLAYWRIGHT_MODULE=playwright` when running the toolchain smoke checks to include it and the video panel tests. Set `MARIO_TEST_3D=1` after the npm build to include the pixel-driven 3D lap. Add `KART_SWEEP=1` for 320 projected track edits. Android and physical motor tests remain open.
- **Hardware validation:** With wheels raised, verify BLE discovery, drive output and steering encoder behavior, stopping, watchdog expiry, and disarmed reconnect. Then compare handheld tracking against a measured floor map and a scan-built map. Evaluate brief blind turns from measured pose prediction error and stopping distance against the available clearance.
