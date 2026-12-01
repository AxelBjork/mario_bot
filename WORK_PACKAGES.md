# Mario Bot project review and work packages

Reviewed 2026-12-01 against the current working tree.

## Target

Drive repeatable low-speed laps of a virtual course using a handheld Android phone and a BuWizz 3.0 kart. The phone must stay localized while the operator walks and pans, including when every starting anchor leaves the frame. The course can be larger than any one camera view. Use a surveyed map for the first powered trial and qualify the handheld scan-built map against it. The first lap uses a rounded course with continuous coverage of the kart and some mapped floor tags. Planned blind sections and off-lane three-point turns are later milestones.

## Current status

| Area | Stack and what exists | Remaining gap |
| --- | --- | --- |
| Desktop services | Rust, Tokio, Axum and rustls serve the camera app and the HTTPS calibration, floor-map and printable AprilTag endpoints. Native OpenCV handles planar board calibration. Rust with nalgebra and Levenberg–Marquardt fits floor tags in a single metric map across overlapping 3D camera views. | Phone setup workflow, scan quality feedback, and measured map accuracy across a full handheld walk. [Server](crates/server/src/main.rs) · [Calibration and mapping](crates/server/src/geometry.rs) |
| Phone vision | Android Chrome is the target. The shared browser vision worker detects AprilTag 36h11 in generated pixels. It fits the camera against floor anchors and solves the rear-axle pose on the floor using measured tag-corner heights. | Live camera capture and calibration workflow, and measurements of usable pose rate and accuracy on the target phone. [Vision bridge](vision/bridge.cpp) · [Shared vision](crates/core/src/vision.rs) · [Phone entry points](crates/phone/src/lib.rs) |
| Planning and state | Shared Rust has a closed-course planner with curvature-aware speed, local progress tracking, and bounded simulated three-point recovery. The pose filter and replay consume signed rear encoder data and steering feedback. | Pose, signed speed and freshness handling for the actual unencoded rear drivetrain. Wire the planner into a short phone-local feedback loop and reproduce it in replay. [Planner](crates/core/src/planner.rs) · [Estimator and session types](crates/core/src/control.rs) |
| Simulator | Rust CLI and the HTTPS web UI use the same plant and planner. The browser has a fast lap and a synthetic camera trial that drives the plant from tag detections without rear encoders. Camera settings and scripted observation faults are available in the UI. | Sweep delay and dropout cases, then transfer the selected chassis profile and measured actuator response into the model. [Simulator](crates/sim/src/lib.rs) · [Camera trial](crates/sim/src/camera.rs) |
| Bluetooth and motor output | Rust packet helpers target an older PU1 speed-servo drive and PU2 steering layout. The phone page has controls for connecting, arming and stopping. | Implement and bench-verify direct Web Bluetooth GATT for two independent PF rear outputs and one position-controlled Powered Up 88013 steering motor. Rear PF motors provide no wheel encoder feedback. Implement phone safety, a hub watchdog and measured stop behavior. [Existing packet helpers](crates/core/src/buwizz.rs) · [Phone page](web/index.html) |
| Mechanical | V3.1 has construction and procurement material with a 248 mm wheelbase and a ±22° CAD command range. V4 Track Edition Milestone C has a 224 mm integrated CAD chassis, a nonlinear steering map and a guarded ±25° equivalent operating target. The early V4 axle samples approximately ±30° with reduced stop reserve on one side. | Select the physical trial chassis, dry-fit and commission it around ±15°, then measure each steering endpoint and stopping behavior. V4 C still has open exact figure fit, cable retention, physical assembly and driving checks. The simulator demo’s ±30° is a separate experimental V3 fixture. [V3.1](models/72037-rc-v3.1/README.md) · [V4 C](models/72037-rc-v4-c/README.md) · [Steering review](models/72037-rc-v4-c/engineering-review.md) |

### Verified in this review

- `cargo test --locked --workspace` passed 23 tests in the development container. Three cover the shared planner and 20 cover the simulator. The phone stub still emits two unused-dependency warnings.
- `scripts/smoke-toolchains.sh` passed. Native HTTPS generated AprilTag 23. The Emscripten module detected it and recovered a 0.500 m synthetic planar depth. The Rust/WASM stub initialized and handled dummy observations. The simulator completed its one- and three-lap fixtures and passed the HTTPS edited-track check.
- A separate local HTTPS check used ideal generated corners. Calibration recovered the supplied intrinsics from 12 board views within 0.001 px. The mapper recovered five tags from three overlapping views within 0.1 mm of the supplied positions and returned HTTP 422 for a disconnected scan. MB-3 adds repeatable endpoint coverage and validates real images.
- The code and smoke results establish the simulator and build baseline. Live phone camera performance, survey-relative map accuracy, actual motor behavior, and physical laps remain unverified. CAD clearances and synthetic path errors are recorded under their own conditions.
- The eight-anchor synthetic-camera fixture completed an 18.60 s lap with a 2.1 cm conservative modeled clearance bound. The same fixture verified a neutral stop on a kart-tag blackout, no motion with 300 ms of observation delay, and a fresh lap from a selected pose with the camera panned. [Camera smoke check](scripts/smoke-camera.mjs)

### Design review

Keep the Rust stack. Run course setup, calibration and floor mapping on the desktop with Axum/rustls. Use Android Chrome, Rust/WASM and the existing OpenCV worker for the live loop. Keep frames on the phone and send tag corners during scan setup. Once a course is loaded, run estimation, planning, command supervision and direct BLE on the phone. The existing `DESIGN.md` desktop drive-command diagram and the `TECH_STACK.md` encoded PU drive row describe earlier designs. MB-1 reconciles both with the actual target. [Design draft](DESIGN.md) · [Stack and build guide](TECH_STACK.md) · [Chrome Web Bluetooth](https://developer.chrome.com/docs/capabilities/bluetooth)

Use the closed lap to precompute course geometry, curvature and speed limits. Reuse that reference each lap. The live controller should choose the next short command from current observed progress and pose. A timed lap trace remains useful for simulation and replay. Measured actuator delay, pose error, and stale-input stopping distance determine how much lead time and speed the real kart can use.

Track the phone against the subset of fixed anchors visible in each frame. Build a scan map through overlapping views and verify it against independently surveyed points. The prototype mapper accepts up to 48 views and 64 distinct tags per scan, so measure whether view selection fits the course before scaling the solver. Determine the working camera envelope from usable pose age and error, including shallow views, turns of the phone, anchor handoffs and temporary occlusions. Track p50, p95 and worst observed pose age. [Mapper limits and initialization](crates/server/src/geometry.rs)

Separate a phone-requested stop from a stop after loss of the last command channel. A local freshness deadline can trigger a stop while GATT writes work. The documented connection watchdog uses whole seconds and drops the link on expiry. Set the first floor speed and test space from the worse measured stop distance, including interruption cases. [BuWizz API v3.22, motor timeout and connection watchdog](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

## Backlog

IDs are local references. P0 items gate the first powered lap. P1 items extend the operating envelope. Dependencies are completion gates. Work can begin earlier where the required interface or equipment is available.

| Key | Epic | Priority | Status | Depends on | Work package |
| --- | --- | --- | --- | --- | --- |
| MB-1 | Phone runtime | P0 | Ready | — | Establish the runtime and replay contract |
| MB-2 | Phone runtime | P0 | Synthetic source verified | — | Feed synthetic and Android Chrome camera frames into the vision worker |
| MB-3 | Vision and mapping | P0 | To do | MB-1, MB-2 | Calibrate the phone and qualify handheld floor mapping |
| MB-4 | Vision and mapping | P0 | To do | MB-3 | Validate handheld kart pose with a tagged surrogate |
| MB-5 | Phone runtime | P0 | Synthetic loop verified | MB-1, MB-4 | Run encoder-free feedback control and dropout replay |
| MB-6 | Phone runtime | P0 | To do | MB-1 | Implement arming and stop supervision against a fake motor sink |
| MB-7 | BuWizz commissioning | P0 | To do | MB-1 | Add PF and PU packet handling and Android Web Bluetooth |
| MB-8 | BuWizz commissioning | P0 | Needs chassis parts | — | Build and measure the first physical chassis |
| MB-9 | BuWizz commissioning | P0 | Needs hub and motors | MB-6, MB-7, MB-8 | Measure actuation and stop behavior |
| MB-10 | First autonomous lap | P0 | To do | MB-5, MB-9 | Run and repeat a low-speed handheld lap |
| MB-11 | Expanded driving | P1 | Backlog | MB-10 | Qualify bounded gaps in vision |
| MB-12 | Expanded driving | P1 | Backlog | MB-10 | Qualify three-point turns in measured clearance |

### MB-1 Establish the runtime and replay contract

Align the architecture and stack guides with phone-local control and the dual-PF plus PU-steering target. Specify course and profile identity, units and frames, monotonic observation and command timestamps, pose validity, and actuator feedback. Preserve the existing simulator scenarios with synthetic odometry.

**Acceptance criteria**

- A versioned fixture round-trips timestamped observations, optional steering feedback, and expected drive and stop events. It handles missing rear encoders explicitly. MB-5 and MB-6 exercise it through the implemented loop and mock motor sink.
- Measurements distinguish capture or earliest observable frame time, pose availability, command issue and write completion. The session identifies phone, camera profile, course, firmware when present, and chassis config. Raw captures remain in ignored storage.

### MB-2 Feed synthetic and Android Chrome camera frames into the vision worker

Start with generated AprilTag images and the shared worker. The simulator now projects floor and kart tags into a configurable fixed view and lets the user inspect the raw frame and detected corners. Connect the rear camera, local preview and latest-frame-only processing worker next. Add recorded input for bench and desktop debugging.

**Acceptance criteria**

- The synthetic source decodes marker IDs and correctly ordered corners and fits an oblique pose without a phone or printed tags. Run this regression with `node scripts/smoke-camera.mjs` after building the web assets.
- On the target phone with trusted LAN HTTPS, choose a stream, see marker IDs and corners aligned to its preview, and collect a sustained run with frame size, processing time, dropped frames and observation age when detections become available.
- Under detector overload the worker discards old frames. Camera restart, a changed stream profile and a hidden page clear or invalidate pending observations. Live frames stay on the phone.

### MB-3 Calibrate the phone and qualify handheld floor mapping

Connect board calibration and floor scan capture to the existing server endpoints. Save calibration with its lens, resolution and image crop. Support importing a surveyed floor map and generating a map from connected handheld views. Keep floor anchors fixed in the course coordinate frame while the editable path moves.

**Acceptance criteria**

- Export and reload a course with the same calibration, map origin and scale. Detect incompatible stream settings and reject a disconnected scan with an actionable rescan message.
- Independently measure points around a loop larger than one frame. Compare their distances and loop closure to the scan-built map. Record camera angles, tag size, view overlap and errors, and establish a map-error allowance from the intended lane clearance. Save a reproducible synthetic case for the two HTTPS endpoints.

### MB-4 Validate handheld kart pose with a tagged surrogate

Measure top and side tags on a rigid box in rear-axle coordinates and call the shared floor-to-kart pose solver from the phone worker. Report pose age, visible anchor and kart tag IDs, and rejected fits. A phone, printed tags and a box are sufficient.

**Acceptance criteria**

- Against a surveyed map, test fixed and moving targets over marked positions, headings and path segments. Walk through anchor handoffs with all starting anchors out of view, then repeat against the scan-built map.
- Report position and heading error, valid pose rate, pose age, false jumps and dropout duration for useful distances, slopes and lighting. Demonstrate a viewing envelope that leaves the first course enough clearance after accounting for heading error and stopping. Reject poorly constrained views and record why they were rejected.

### MB-5 Run encoder-free feedback control and dropout replay

First exercise the forward controller in a browser trial using decoded tag pixels, timestamped vision for position and speed, and the simulated plant. The camera trial can inject observation delay or a tag blackout and start a fresh run from a scrubbed pose. Carry the loop over to live phone input and replay, with a mock actuator as its first external output. Use measured steering feedback when available.

**Acceptance criteria**

- Complete the default synthetic-camera lap with continuous progress and positive modeled footprint clearance. A blackout must trigger neutral at the pose-age limit, and restarting from a scrubbed pose must start from rest.
- In replay and simulation, complete the forward reference loop with no synthetic rear encoder data, bounded commands, slowing before bends, and continuous progress across the lap seam. Verify track edits produce a new reference and a new run from an explicit arming decision.
- Sweep pose outages of 100, 200, 300 and 500 ms and measured or representative actuation delays on straights and bends. Record path error, command age and stop timing. The visible-lap mode slows or stops as the measured margin is exhausted and detects stale observations even if BLE remains healthy.

### MB-6 Implement arming and stop supervision against a fake motor sink

Implement a phone-local authority for manual hold-to-run and automatic arming. Give stop precedence over drive writes and discard pending motion after a fault. Supply a fake GATT sink that can stall a write or disconnect.

**Acceptance criteria**

- In a browser test, start disarmed. Verify stops on manual release, operator stop, stale pose during automatic motion, hidden tab, expired control command, and BLE loss or write stall. Verify that late results and reconnects cannot restart motion and recovery requires explicit re-arming.
- Record the interval from fault detection to neutral-command request with a working transport. Cover the separate hub watchdog path during physical commissioning.

### MB-7 Add PF and PU packet handling and Android Web Bluetooth

Implement and test per-side signed PF targets, PU steering position and feedback, motor timeout setup and watchdog refresh. Connect through the Chrome device chooser and application GATT service. Make output mapping, signed directions and steering centre explicit in the chassis profile.

**Acceptance criteria**

- Protocol fixtures cover both PF directions, steering, neutral, status and watchdog behavior for the selected firmware API. Verify serialized writes, command replacement under backlog and explicit status on disconnect with a test GATT transport.
- The target page exposes the device chooser and handles connect, notifications and disconnect through the browser adapter. MB-9 verifies those paths with the actual hub and firmware. [BuWizz API v3.22](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

### MB-8 Build and measure the first physical chassis

Select V3.1 or V4 Milestone C according to parts and prototype goals. Use that revision’s build, dry-fit and evidence checklist. Record final vehicle and tag dimensions and initially limit steering to the commissioning range.

**Acceptance criteria**

- With power off, verify rear socket selection, 3:1 gearing, wheel retention, free rotation, straight-ahead datum, both hard stops, cable strain relief and actual figure and plug clearance.
- Export a named simulation and controller profile with measured wheelbase, rear-axle tag transforms, left and right steering maps or measured limits, and reserve at both stops. Keep the trial course inside its measured turning radius and swept footprint. [V3.1 commissioning](models/72037-rc-v3.1/commissioning.md) · [V4 C commissioning](models/72037-rc-v4-c/commissioning.md)

### MB-9 Measure actuation and stop behavior

Connect the target phone to the actual hub and verify its firmware, port modes and status notifications. Start with wheels raised and low output limits, then measure low-speed starts, turns and stops in reserved floor space. Characterize left and right drive direction and deadband, steering neutral and repeatability, current and latency, reversal, and coast versus brake.

**Acceptance criteria**

- Measure and log response to command stop, deliberate link loss and suspended or stalled browser. Verify watchdog expiry, safe reconnection, and the actual time and distance to stop across repeated trials. Include the delay between the last valid command and physical deceleration.
- Set commissioning PWM, steering, speed and pose-age limits from the measured data. Record surface, battery state, current, firmware, camera profile, and any change to the simulator parameters.

### MB-10 Run and repeat a low-speed handheld lap

Use the measured chassis profile, rounded virtual route and surveyed map. Keep a floor anchor subset and kart tags visible as the operator walks. Run the same route with a qualified scan-built map after the surveyed baseline.

**Acceptance criteria**

- Complete three consecutive laps from one arming with continuous progress, course speed limits, no interventions and no footprint leaving the measured corridor. Report cross-track error, heading error, pose age and stop margins. In a separate low-speed trial, deliberately block tracking and verify a stop inside the defined free space and explicit re-arming.
- Repeat the three laps using the scan-built map with all starting anchors leaving view. Save a replayable record, test conditions and the actual observed limits.

### MB-11 Qualify bounded gaps in vision

Use MB-10 recordings and withheld observations to measure how quickly pose uncertainty grows in short planned gaps. Test visual and command-based prediction first. Decide from measured error and clearance whether another motion sensor or a different tag layout is needed.

**Acceptance criteria**

- Set approved speed and gap-duration limits from repeated trials and compare worst observed prediction error plus stopping travel with available clearance. Stop when the validated limit expires and measure reacquisition without a pose jump.

### MB-12 Qualify three-point turns in measured clearance

Use the shared planner’s forward/reverse/forward maneuver with a declared free area, measured chassis envelope, and verified slow reversal behavior. Start with continuous visibility through the maneuver.

**Acceptance criteria**

- Replay then drive mirrored tight turns with complete stops before direction changes and a verified downstream rejoin. Log minimum measured clearance and abort behavior for localization loss, insufficient free area or a failed rejoin.

## Starting order

Start MB-1 and MB-2 now. MB-3 and MB-4 are the first substantive demonstrations of handheld feasibility. They need a phone, printed tags, a tape measure and a tagged box. Time-box the first mapping trial around a surveyed layout so camera pose and scan-map error can be diagnosed independently. MB-6 and the mock portion of MB-7 can proceed once the command interface is set. Use MB-5, MB-8 and MB-9 to converge on a measured first-lap speed before attempting MB-10.
