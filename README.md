# Mario Bot

Mario Bot is a LEGO kart controlled from Android Chrome. The phone uses its camera to localize the kart on a virtual course and sends commands directly to a BuWizz 3.0 over BLE. A desktop serves the app over HTTPS, calibrates the camera, and builds a floor map from overlapping views of printed tags.

The [technology stack and environment guide](TECH_STACK.md) records the selected architecture, toolchain versions, build instructions, and current validation status. [The original design draft](DESIGN.md) records earlier experiments and hardware assumptions.

The project is still an early scaffold. Run `scripts/smoke-toolchains.sh` to check native Rust/OpenCV, Rust-to-WASM, and Emscripten/OpenCV without hardware. The phone camera, tracking, and BuWizz controls are placeholders.

Run `cargo run --locked -p kart-sim` to simulate the cart around a seeded oval course. It reads one initial pose detection, generates later noisy detections and disturbances, and writes driving commands to `runs/demo/result.json` with a matching `runs/demo/result.svg` plot. See [DESIGN.md](DESIGN.md) for no-hardware vision data options.

The same binary can serve an interactive HTTPS simulation page. Create a local certificate, then run `cargo run --locked -p kart-sim -- serve`. Open `https://localhost:8444/`, scrub the command timeline, drag numbered course points to reshape the track, drag the map to pan, or Shift-drag to translate the whole path. Track edits recalculate the full trajectory through the Rust controller. See [TECH_STACK.md](TECH_STACK.md) for certificate and server options.

The shared core now uses an extended Kalman pose filter for encoder odometry and camera pose updates, plus a bounded-curvature planner that can stop and reverse for local recovery. Track edits update the planner's course input; they do not change the estimated kart pose. See [TECH_STACK.md](TECH_STACK.md) for its assumptions and validation limits.
