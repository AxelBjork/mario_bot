# Mario Bot

Mario Bot is a hardware-free Rust simulator for testing a LEGO kart controller on a virtual track. The simulation runs the shared pose filter and trajectory planner with synthetic pose detections and encoder feedback. The hardware design targets Android Chrome and a BuWizz 3.0.

## Run the simulator

Use the repository's Rust toolchain and a native C compiler. The simulator's CLI and HTTPS UI work without OpenCV, Emscripten, camera access, or Bluetooth.

```sh
cargo run --locked
```

The bundled oval and initial pose produce a deterministic three-lap run. The CLI saves a command trace and SVG report under `runs/demo/`. Use `--course`, `--pose`, `--output-dir`, `--laps`, and `--seed` to change the scenario.

For the interactive UI, create a local certificate as described in the [technology stack guide](TECH_STACK.md) and run `cargo run --locked -- serve`. Open `https://localhost:8444/` to edit the closed track and play the resulting one-lap simulation.

Run `cargo test --locked` for simulation tests. Run `cargo build --locked && python3 scripts/smoke-sim.py target/debug/kart-sim` for CLI and HTTPS checks using Python 3 and OpenSSL. [DESIGN.md](DESIGN.md) describes the model and validation limits.

## Hardware development

The OpenCV calibration and mapping server, replay tools, and placeholder phone WASM build have their own toolchain checks in `scripts/smoke-toolchains.sh`. See the [technology stack guide](TECH_STACK.md) for setup.

The active [72037 V3 RC conversion](models/72037-rc-v3/README.md) uses fixed 3:1 independent rear drives, a direct steering linkage and donor-first procurement. Start with the [illustrated assembly](models/72037-rc-v3/construction.html), [validation report](models/72037-rc-v3/validation.json) and [commissioning checklist](models/72037-rc-v3/commissioning.md). The geometry review and inventory checks do not replace physical fit and driving tests.

The historical [V2 Technic chassis revision](models/72037-rc-v2/REVIEW.md) uses pinned beams, swappable rear reductions and a horizontal steering motor. The revised CAD package marks rack mesh and physical fit as open. The accepted prototype remains in `models/72037-rc/`.
