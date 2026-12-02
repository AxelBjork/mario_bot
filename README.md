# Mario Bot

Mario Bot is a hardware-free Rust simulator for testing a LEGO kart controller on a virtual track. It models the V3 drivetrain and steering and runs the shared pose filter and trajectory planner with synthetic pose detections and encoder feedback. The hardware design targets Android Chrome and a BuWizz 3.0.

See the [project review and work packages](WORK_PACKAGES.md) for what works today and the acceptance gates for a handheld autonomous lap.

## Run the simulator

Use the repository's Rust toolchain and a native C compiler. The CLI and fast HTTPS simulation work without OpenCV, Emscripten, camera access, or Bluetooth.

```sh
cargo run --locked
```

The bundled compact loop has eight editable anchors and a shallow S-bend. The CLI drives its sampled centerline for a deterministic three-lap run with an experimental ±30° steering limit. It saves commanded and applied motion, motor telemetry, and an SVG report under `runs/demo/`. Use `--course`, `--pose`, `--output-dir`, `--laps`, and `--seed` to change the scenario.

For the interactive UI, create a local certificate as described in the [technology stack guide](TECH_STACK.md) and run `cargo run --locked -- serve`. Open `https://localhost:8444/` to edit the closed track and play the resulting one-lap simulation.

Run `scripts/build-web.sh` to enable **Synthetic camera** in the HTTPS simulator. The same viewport shows the course projected over the camera frame, with fixed floor tags outside the default lane. Scrub to a starting pose, adjust the camera or observation faults, then choose **Run from here**. **Edit track** switches the viewport back to the overhead editor. **Show fast lap** restores the baseline trace for comparison.

Run `cargo test --locked` for simulation tests. Run `cargo build --locked && python3 scripts/smoke-sim.py target/debug/kart-sim` for CLI and HTTPS checks using Python 3 and OpenSSL. [DESIGN.md](DESIGN.md) describes the model and validation limits.

## Hardware development

The OpenCV calibration and mapping server, browser vision worker, and synthetic camera trials have toolchain checks in `scripts/smoke-toolchains.sh`. See the [technology stack guide](TECH_STACK.md) for setup.

The [model index](models/README.md) lists the two CAD packages. Use the [V3.1 prototype](models/72037-rc-v3.1/README.md) for a simpler chassis with optional bodywork and a reconciled purchase list. The [V5 integrated design](models/72037-rc-v5-m2/milestone-2-review.md) is the active bodywork and steering development model. Earlier models are available through Git history.
