# Mario Bot

**An autonomous LEGO Mario & Standard Kart (72037) driven by a Rust controller, browser computer vision, and a handheld Android phone over Web Bluetooth.**

<p align="center">
  <img src="docs/images/hero-banner.png" alt="Motorized LEGO 72037 V5 Mario Kart beside the Kart Lab 3D simulator" width="100%">
</p>

<p align="center">
  <a href="#software"><strong>Software</strong></a> ·
  <a href="#hardware"><strong>Hardware</strong></a> ·
  <a href="DESIGN.md"><strong>Design &amp; Dynamics</strong></a> ·
  <a href="docs/WORK_PACKAGES.md"><strong>Work Packages</strong></a> ·
  <a href="docs/README.md"><strong>Documentation Index</strong></a>
</p>

Mario Bot pairs a custom motorized conversion of LEGO 72037 with a single shared Rust control stack (`kart-core`). An Android phone looks down at printed AprilTags on the floor and kart, estimates rear-axle pose and speed in real time via OpenCV + Rust WASM, plans bounded-curvature trajectories, and streams drive and steering commands directly to a BuWizz 3.0 Pro hub over Web Bluetooth.

> **Validation status:** Simulation, synthetic AprilTag vision, offline replay, and fake-GATT Bluetooth supervision pass automated checks (including desktop Chromium). Physical hardware assembly, Android phone latency, motor polarity, steering calibration, and floor stopping distances remain open—see [work packages](docs/WORK_PACKAGES.md) for acceptance gates.

---

## Software

One shared Rust controller powers every runtime—from deterministic CLI runs and the interactive **Kart Lab** 3D browser simulator to the live Android Chrome driving app and offline session replay.

```mermaid
flowchart LR
    subgraph Desktop["Desktop (Rust / Axum / CLI)"]
        Sim["Kart Lab 3D Simulator & CLI"]
        Setup["HTTPS Calibration & Floor Mapping"]
        Replay["Offline Session Replay"]
        Bench["Linux BlueZ Bench Tool"]
        Sim -->|session.json| Replay
    end
    subgraph Phone["Phone (Android Chrome)"]
        Cam["Rear Camera + OpenCV AprilTags"]
        Ctrl["Pose Tracker & Pure-Pursuit (Rust WASM)"]
        BLE["Supervised Web Bluetooth"]
        Cam --> Ctrl --> BLE
    end
    Setup <-->|HTTPS course & calibration| Phone
    BLE <-->|Live BLE| Hub["BuWizz 3.0 Pro"]
    Bench -.->|Separate bench session| Hub
```

### Kart Lab — 3D Simulator & Vision Sandbox

Kart Lab runs the full 8-state vehicle plant (motor back-EMF, current limits, traction caps, actuator lag, and 80 ms transport delay) alongside an interactive track editor, a Three.js view of the V5 kart, and a live synthetic camera feeding the same OpenCV AprilTag detector and Rust WASM pose tracker used on the phone.

<p align="center">
  <img src="docs/images/kart-lab-simulator.png" alt="Kart Lab 3D simulator showing editable track, synthetic handheld camera with AprilTag detections, lap playback chart, and motor telemetry" width="100%">
</p>

- **Editable closed track & limits:** Drag track anchors to reshape the loop, tune speed (up to 1.58 m/s) and cornering limits (up to 0.60 g), scrub telemetry charts, and restart from any timestamp with **Run from here**.
- **Rolling three-point recovery:** Tight edited bends trigger bounded reversing maneuvers with continuous rolling entry and verified course rejoin.
- **Five video sources:** Switch between **Fast simulation**, **Synthetic 3D**, **Synthetic markers**, **Live camera** (with a 2-minute rolling buffer and 1 GiB rotating clip upload), and **Video file**—plus moving handheld camera presets, motion blur, lighting faults, and tag blackouts. [Video & moving-camera guide](docs/VIDEO.md)
- **Replayable logs:** Every HTTPS run writes CSV telemetry and metadata under `runs/sim-server/`, and projected/rendered camera runs export a `session.json` for deterministic offline replay. [Plant model](DESIGN.md#plant-states-and-dynamics) · [Controller replay](DESIGN.md#controller-replay)

### Phone App & BuWizz Bench Control

During physical trials, the phone runs the entire vision-to-motor loop locally in foreground Android Chrome—with disarmed startup, hold-to-run bench pulses, pose/status/write deadlines, and automatic neutral-brake latching on focus loss or link drop. A separate Linux desktop CLI (`kart-ble`) supports standalone BlueZ bench checks.

<p align="center">
  <img src="docs/images/phone-app.png" alt="Phone controller app showing AprilTag camera detections, surveyed course preview, disarmed mock hub status, arming gate, and bench pulse controls" width="84%">
</p>

- **Phone commissioning:** Covers trusted LAN HTTPS, camera calibration, surveyed and scan-built floor maps, mock driving, Web Bluetooth, measured motor profiles, and session export. [Phone commissioning guide](docs/PHONE.md)
- **Linux BuWizz bench tool:** Scans for hubs over BlueZ, streams live hub telemetry, and issues bounded explicitly armed test pulses. [BuWizz bench guide](docs/BUWIZZ.md)

### Quick Start

**1. Zero-setup CLI simulation** — Requires only the Rust toolchain and a native C compiler (no OpenCV, Emscripten, camera, or Bluetooth):

```sh
cargo run --locked
```

Drives a deterministic three-lap run on the bundled S-bend course (±25° steering limit, 75% PWM cap, 1.50 m/s target, 0.30 g cornering target) and writes telemetry and an SVG report to `runs/demo/`. Pass `--course`, `--pose`, `--output-dir`, `--laps`, or `--seed` to customize the run.

**2. Interactive 3D Kart Lab** — Build the Three.js scene and browser vision WASM, create a local TLS certificate ([stack setup](docs/TECH_STACK.md)), and launch the HTTPS simulator at `https://localhost:8444/`:

```sh
npm --prefix web ci && npm --prefix web run build
scripts/build-web.sh
cargo run --locked -- serve
```

> The SVG track editor and fast preview work even without WebGL 2 or the WASM vision assets; `scripts/build-web.sh` enables live AprilTag feedback in the browser.

**3. Bench pulse, chassis benchmark & verification**

```sh
# Hardware-free mock BLE pulse (inspect outgoing BuWizz packets)
cargo run --locked -p kart-ble -- pulse mock --arm 10 -10 0

# Compare chassis acceleration, braking, Dubins vs. Reeds-Shepp turns, and lap time
cargo run --locked -- benchmark \
  models/kart/physics-config.json runs/benchmark/kart.json \
  --course models/kart/tight-course.json \
  --pose models/kart/tight-course-start.json
```

<details>
<summary><strong>Workspace layout &amp; test commands</strong></summary>

| Component | Purpose |
| --- | --- |
| `crates/core` | Shared pose tracker, pure-pursuit & recovery planner, vision geometry, session schema, and BuWizz packet codec |
| `crates/sim` | 8-state physics plant, CLI runner, SVG report generator, chassis benchmark, and Kart Lab HTTPS server (`:8444`) |
| `crates/phone` | Rust WASM bindings compiled for the browser simulator and live phone controller |
| `crates/server` | Axum/rustls desktop server (`:8443`) for phone app hosting, OpenCV calibration, floor mapping, and offline replay |
| `crates/ble` | Standalone Linux BlueZ bench tool for BuWizz 3.0 monitoring and bounded test pulses |
| `web/` & `vision/` | Kart Lab 3D UI, Android Chrome phone app, WebCodecs clip buffer, and Emscripten OpenCV AprilTag bridge |

- `scripts/check-rust.sh` — Formatting, workspace tests, Clippy, and both phone WASM builds
- `cargo test --locked` — Simulation tests only
- `cargo build --locked && python3 scripts/smoke-sim.py target/debug/kart-sim` — CLI and HTTPS smoke checks
- `scripts/smoke-toolchains.sh` — Full native OpenCV, browser vision WASM, synthetic camera, and phone checks

</details>

---

## Hardware

The physical build converts **LEGO Mario & Standard Kart (72037)** into a motorized RC/autonomous chassis while keeping Mario's iconic silhouette intact. The active **V5 M3.1** design preserves all **795 original Mario pieces** and removable donor bodywork around a **BuWizz 3.0 Pro** hub, two **3:1 rear BuWizz motors**, and a **Powered Up 88013** front rack-and-pinion steering motor.

<p align="center">
  <img src="docs/images/kart-stock-vs-v5.png" alt="Side-by-side comparison of the original stock LEGO 72037 kart and the motorized V5 M3.1 conversion" width="100%">
</p>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/kart-exploded.png" alt="Exploded view showing quick-lift Mario seat bucket and flip-up hood for electronics access" width="100%">
      <br><sub><strong>Quick-Lift Service Access</strong> — Removable Mario seat bucket &amp; flip-up hood expose the BuWizz 3.0 Pro and USB-C charging port.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/kart-mech-core.png" alt="Bare mechanical core with dual 3:1 rear BuWizz drive cages, central BuWizz 3.0 Pro hub, and front 88013 steering" width="100%">
      <br><sub><strong>Mechanical Core</strong> — Dual 3:1 rear drive cages, central BuWizz 3.0 Pro, and forward-mounted 88013 steering motor.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/kart-steering.png" alt="Close-up of the positive-mesh rack-and-pinion steering linkage and power button actuator" width="100%">
      <br><sub><strong>Positive-Mesh Steering &amp; Power Actuator</strong> — Captured rack guides, ±25° operating lock with mechanical stops, and guided 2.4 mm hub switch.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/kart-assembly-cover.png" alt="Generated 166-step LEGO-style building instructions cover for the 2,058-piece V5 kart" width="100%">
      <br><sub><strong>Generated 166-Step Manual</strong> — Printable step-by-step building instructions covering the complete 2,058-piece conversion.</sub>
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/images/kart-swept-envelope.png" alt="3D front-wheel swept steering envelope in top, side, and three-quarter views with exclusion boxes" width="100%">
  <br><sub><strong>3D Steering Clearance Audit</strong> — Swept front-wheel envelopes across operating (±25°) and calibration (±29.1°) ranges with 10.16 mm modeled wheel-to-body clearance.</sub>
</p>

### Build Packages & Specifications

| Spec | Integrated Kart (V5 M3.1) | Bench Prototype (V3.1) |
| --- | --- | --- |
| **Role** | Active full-bodywork & steering conversion | Simpler donor-first chassis with optional bodywork |
| **Dimensions** | 224 mm wheelbase · 184 mm front / 208 mm rear track | 248 mm wheelbase · 208 mm rear track |
| **Drivetrain & Steering** | 2× BuWizz Motors (3:1 rear) · 1× PU 88013 (±25° op.) | 2× BuWizz Motors (3:1 rear) · 1× PU 88013 (±22° nom.) |
| **Electronics & Parts** | BuWizz 3.0 Pro · 72037 donor + 468 add-on pieces | BuWizz 3.0 Pro · 72037 donor + 167 add-on pieces |
| **Verification Status** | Digitally audited (zero new interferences); physical build open | Digital checks complete; physical assembly pending |

- **Model packages & reviews:** [Model index](models/README.md) · [Integrated V5 review](models/kart/review.md) · [Bench prototype guide](models/prototype/README.md)
- **Parts & commissioning:** [Ordered parts inventory (XML & illustrated PDF)](docs/README.md#ordered-parts-inventory) · [Standalone steering fixture](models/kart/steering-fixture/fixture-commissioning.md) · [Vehicle commissioning checklist](models/kart/commissioning-checklist.md)
