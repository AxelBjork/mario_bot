# Mario Bot

Mario Bot is a hardware-free Rust simulator for testing a LEGO kart controller on a virtual track. The CLI and fast HTTPS preview use the plant’s absolute pose and signed speed. The browser camera trial estimates motion from AprilTag pose observations. Both paths use the same prototype-derived plant and trajectory planner. The hardware design targets Android Chrome and a BuWizz 3.0. [Plant model](DESIGN.md#plant-states-and-dynamics) · [Estimator and sensors](DESIGN.md#current-state-estimation-and-sensor-usage)

See the [project review and work packages](docs/WORK_PACKAGES.md) for what works today and the acceptance gates for a handheld autonomous lap. Browse the [documentation index](docs/README.md) for the development guide and documentation attached to the CAD and model packages.

## Run the simulator

Use the repository's Rust toolchain and a native C compiler. The CLI and fast HTTPS simulation work without OpenCV, Emscripten, camera access, or Bluetooth.

```sh
cargo run --locked
```

The bundled compact loop has eight editable anchors and a shallow S-bend. The CLI drives its sampled centerline for a deterministic three-lap run with a ±25° steering limit, 75% PWM cap, 1.50 m/s speed target, and 0.30 g cornering target. It saves commanded and applied motion, motor telemetry, and an SVG report under `runs/demo/`. Use `--course`, `--pose`, `--output-dir`, `--laps`, and `--seed` to change the scenario.

For the interactive UI, create a local certificate as described in the [technology stack guide](docs/TECH_STACK.md) and run `cargo run --locked -- serve`. Open `https://localhost:8444/` to edit the closed track and play the resulting one-lap simulation.

Run `scripts/build-web.sh` to enable camera feedback in the HTTPS simulator. The overhead editor shows the fixed camera footprint, visible floor tags, and estimated kart pose. Speed, steering, lateral acceleration, and lap progress appear beside the track. Drag an anchor to preview a ghost course or adjust the speed and cornering sliders. The playback button beside **Reset track** reads **Run track** when there are edits to apply. Scrub the lap speed trace with the timeline and choose **Run from here** to start at that pose with the current limits. If the browser vision assets are missing, the editor labels the fast preview.

Run `cargo test --locked` for simulation tests. Run `cargo build --locked && python3 scripts/smoke-sim.py target/debug/kart-sim` for CLI and HTTPS checks using Python 3 and OpenSSL. [DESIGN.md](DESIGN.md) describes the model and validation limits.

## Hardware development

Run the chassis benchmark with a physics profile to compare full-PWM response, steering, swept width, and forward versus reversing turns. The report includes a separate lap with the existing planner.

```sh
cargo run --locked -- benchmark \
  models/kart/physics-config.json runs/benchmark/kart.json \
  --course models/kart/tight-course.json \
  --pose models/kart/tight-course-start.json
```

Use the same course and turn fixtures when comparing profiles. [Benchmark inputs and results](DESIGN.md#chassis-performance-benchmark)

The OpenCV calibration and mapping server, browser vision worker, and synthetic camera trials have toolchain checks in `scripts/smoke-toolchains.sh`. See the [technology stack guide](docs/TECH_STACK.md) for setup.

The [model index](models/README.md) lists the two CAD packages. Use the [bench prototype](models/prototype/README.md) for a simpler chassis with optional bodywork and a reconciled purchase list. The [Integrated design](models/kart/review.md) is the active bodywork and steering development model. Earlier models are available through Git history.

The [ordered parts inventory](docs/README.md#ordered-parts-inventory) provides a machine-readable list and an illustrated parts guide for hardware builds.
