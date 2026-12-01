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

The [72037 V3.1 RC prototype release](models/72037-rc-v3.1/README.md) uses fixed 3:1 independent rear drives, direct steering and donor-first procurement. Start with the [illustrated assembly](models/72037-rc-v3.1/construction.html), [procurement summary](models/72037-rc-v3.1/procurement-report.md) and [commissioning checklist](models/72037-rc-v3.1/commissioning.md). The [CAD acceptance report](models/72037-rc-v3.1/validation.json) and [physical evidence template](models/72037-rc-v3.1/commissioning-record.template.json) track geometry and bench observations independently.

The [72037 V4 Track Edition review](models/72037-rc-v4/README.md) is a separate development line. It includes a standalone Ackermann steering axle and compares 208, 216 and 224 mm component layouts. Its mechanical ordering list is for the steering coupon. The [Milestone C review](models/72037-rc-v4-c/README.md) integrates the 224 mm pinned chassis, adapted exterior, steering maps, full vehicle allocation and driving simulations. Exact Mario geometry and physical acceptance remain open. The [V4 product review](models/72037-rc-v4-product/README.md) includes the 1,972-placement stock reference, explicit 795-piece Mario, styled body candidate and physical commissioning plan.

The historical [V2 Technic chassis revision](models/72037-rc-v2/REVIEW.md) uses pinned beams, swappable rear reductions and a horizontal steering motor. The revised CAD package marks rack mesh and physical fit as open. The accepted prototype remains in `models/72037-rc/`.
