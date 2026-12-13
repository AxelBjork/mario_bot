# Mario Bot project review and work packages

Updated 2026-12-13 against the working tree. See the [commissioning guide and verification conditions](PHONE.md).

## Objective

Drive three consecutive low-speed laps of a rounded virtual course with a handheld Android phone and a BuWizz 3.0 kart. Use a surveyed map for the first powered run. The phone must maintain localization as the operator walks and the starting floor tags leave view. Qualify scan-built maps, short vision gaps, and tight reversing turns as separate milestones.

The design uses Rust for the controller, estimator, simulator, and Axum/rustls desktop services. OpenCV handles board calibration and AprilTag detection. During a live run the phone owns vision, planning, arming, and direct Web Bluetooth. Desktop services support setup and replay. The controller reuses the course geometry across laps and issues a short command from the latest usable pose. The two rear PF motors accept signed PWM and have no wheel encoder feedback. The Powered Up 88013 supplies steering position after calibration. [Technology stack](TECH_STACK.md) · [Design and sensor usage](../DESIGN.md#current-state-estimation-and-sensor-usage)

## Status by stage

| Stage | Evidence available | Exit gate |
| --- | --- | --- |
| **No hardware** | CLI and HTTPS simulations, editable track, speed and cornering controls, fixed and moving synthetic cameras with projected and rendered-tag tests, braking telemetry, and bounded reversing recovery. Desktop calibration and mapping endpoints, replay, and a steering status decoder exist. | Generated observations, fake GATT, expiry, stop and re-arm checks passed. Repeat after control changes. |
| **Phone only** | Shared vision worker ingests images and fits a pose against a calibrated course. Camera capture, setup, mock driving and session export are integrated and tested with generated frames in desktop Chromium. | Collect timestamped live poses against a surveyed map over handheld anchor handoffs. Run the phone-local controller to a mock actuator. |
| **BuWizz bench** | [Linux bench tool](BUWIZZ.md), shared packet codec, mock GATT checks, digital steering fixture, wiring plan, and commissioning templates. | Demonstrate signed rear drive, calibrated steering feedback, watchdog expiry, and disarmed reconnection on the actual firmware before floor operation. |
| **Fully assembled model** | The 224 mm V5 integrated design has a scoped digital review, BOM, build instructions, and a commissioning checklist. The 248 mm V3.1 prototype is a separate, simpler option. The simulator demo uses the prototype-derived profile. | Build and measure the chosen assembly, characterize stopping in its test space, then complete the surveyed-map lap trial. |

The old rack mesh and shaft support CAD blockers have been addressed in the integrated design. Its review still marks `build_ready = false` and the steering fixture marks `fixture_bench_passed = false`. There is no physical commissioning result in the reviewed records. Keep V5, V3.1, and simulation-only settings identifiable in every result. [Integrated review](../models/kart/review.md) · [Physical checklist](../models/kart/commissioning-checklist.md) · [Bench prototype](../models/prototype/README.md)

### Review evidence

- [Moving camera tests](VIDEO.md) exercise a stationary kart, moving lap, marker handoffs, source changes and local file playback. The generated inputs still need a handheld comparison under MB-4.
- The [workspace check](../scripts/check-rust.sh) passed 59 Rust tests, formatting, Clippy and both WASM configurations. The native CLI and HTTPS smoke checks completed the bundled one- and three-lap runs, exercised edited courses, and verified the desktop server could serve a generated AprilTag.
- The synthetic-camera smoke check completed the default lap in 6.52 s simulated with rendered pixels and a 2.7 cm modeled clearance bound. The projected-corner editor lap took 6.50 s simulated. The smoke check covers a delayed start, a kart-tag blackout, leaving camera view, restart at a selected pose, and rolling entry into tight edited bends at both slider settings. [Simulator smoke check](../scripts/smoke-sim.py) · [Camera smoke check](../scripts/smoke-camera.mjs)
- Both reproduced edited-track regressions now complete. The [camera check](../scripts/smoke-camera.mjs) passed all 320 generated edits at default pace with projected feedback and footprint scoring disabled. [Comparison and conditions](../DESIGN.md#synthetic-camera-trials)
- The [phone browser check](../scripts/smoke-phone.mjs) passed with synthetic pixels, native replay and fake GATT, including release, blackout, page hiding and link loss.
- An earlier local HTTPS experiment used ideal generated corners. It recovered intrinsics from 12 board views within 0.001 px and positions of five tags from three overlapping views within 0.1 mm. A disconnected scan returned HTTP 422. The [repeatable HTTPS fixtures](../scripts/smoke-native.py) now check 12 tags in two overlapping views and reject degenerate calibration inputs. Target-phone timings, physical survey errors, and motor response remain open. [Calibration and mapping implementation](../crates/server/src/geometry.rs)

## Backlog

P0 gates the first surveyed-map autonomous lap. P1 extends coverage or provides additional engineering evidence. Dependencies gate acceptance. Implementation and fixture preparation can proceed in parallel where their inputs are available. Ticket IDs MB-1 through MB-12 remain in use. MB-13 through MB-21 separate milestones or evidence that used to share a ticket.

### 1. No hardware

Use the development container and desktop browser. This stage can build the actual control path with generated observations and a fake motor output.

| ID | Work package | Priority | Status | Depends on | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| **MB-13** | Establish the fixed-camera simulator baseline | P0 | **Verified in simulation** | — | Repeatable pixel and projected-corner laps, CLI and HTTPS fallback, editable course and limits, playback, telemetry, reverse recovery, and a latched tracking-loss stop. |
| **MB-21** | Prepare the V5 digital build and procurement package | P0 for V5 | **Documented digitally** | — | Confirm the scoped review, fixture and integrated BOMs, assembly sequence, and physical commissioning templates are available. Use a separately filled record for physical acceptance. |
| **MB-1** | Define the phone-local runtime and replay contract | P0 | **Verified offline** | — | Align the architecture diagram with phone-local control. Round-trip a versioned fixture with course and profile IDs, units, pose quality, capture and command timestamps, steering feedback, stop events, and optional write results. Retain compatibility with existing fixtures. |
| **MB-5** | Exercise the shared live controller in simulation and replay | P0 | **Verified in simulation and replay** | MB-1 | Feed observations to the same entry point intended for the phone and drive a simulated plant or fake output. Verify bounded signed commands, ordinary corner slowing, seam progress, and stale-input behavior. Keep playback deterministic for fixed recordings. |
| **MB-6** | Implement arming and stop supervision with a fake motor sink | P0 | **Verified with fake output** | MB-1 | Test disarmed startup, hold-to-run release, stop button, stale pose or command, hidden tab, failed or stalled write, disconnect, and explicit re-arming. Give a stop priority over queued drive and reject late results. |
| **MB-7** | Implement BuWizz packets and the browser Bluetooth adapter | P0 | **Verified with fake GATT** | MB-1 | Verify per-side signed PF targets, PU steering and status, neutral, timeout configuration, watchdog refresh, chooser flow, and disconnect handling against protocol fixtures and mock GATT. Serialize writes and replace stale pending drive commands. |
| **MB-14** | Turn edited-course failures into planner regressions | P1 | **Reproduced cases fixed** | MB-13 | Save both regressing anchor edits as fixtures. Diagnose the stall after rejoin and missed lap completion. Verify feasible edits complete and infeasible ones yield an explicit bounded failure. Preserve rolling entry on the edited bend and mirrored sharp laps. |
| **MB-15** | Automate calibration and mapping endpoint checks | P1 | **Verified with synthetic views** | — | Run known-intrinsics calibration, an overlapping metric scan, and a disconnected scan against temporary HTTPS. Check reprojection and survey-relative error on generated geometry and assert an actionable failure response. |

MB-5 can inject pose delays and outages of 100, 200, 300, and 500 ms on straights and bends. Record command age, error, and time to neutral. Recorded observations are useful for deterministic controller and fault checks. A plant that responds to newly computed commands is needed to evaluate a different controller in closed loop. [Pose tracker and session types](../crates/core/src/control.rs) · [Desktop replay](../crates/server/src/main.rs)

For MB-6 and MB-7, measure from fault detection to the stop request and distinguish the simulated write outcome. MB-9 measures the physical hub response if the last command channel is lost. [Steering status decoder](../crates/core/src/buwizz.rs) · [BuWizz 3.0 API 3.22](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

### 2. Phone only

Use the target Android phone, desktop HTTPS, printed tags, a tape measure, and a rigid surrogate with measured tag offsets. Bring the surveyed map up before validating a scan-built map.

| ID | Work package | Priority | Status | Depends on | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| **MB-2** | Connect Android Chrome camera capture to the vision worker | P0 | **Integrated, Android trial open** | — | Start and restart the rear camera over trusted LAN HTTPS. Overlay detections in source-image coordinates. Keep only the newest waiting frame and invalidate pending work on stream change or page hide. Measure capture or earliest observable delivery time, pose availability, processing time, and drops on the target phone. |
| **MB-3** | Calibrate the actual stream and load a surveyed map | P0 | **Setup integrated, survey open** | MB-2 | Collect real board views, save lens and frame size and crop, and reject incompatible settings. Import a metric surveyed map and round-trip the course with the same scale, origin, and tag IDs. |
| **MB-4** | Qualify handheld pose on a tagged surrogate | P0 | **Awaiting phone trial** | MB-3 | Walk the phone around a stationary and moving surrogate with measured top and side tags. Compare across marked positions and headings, including anchor handoffs after the starting tags leave view. Report pose errors, age percentiles, valid rate, dropouts, jumps, and rejection reasons. |
| **MB-16** | Run phone-local feedback with a mock actuator | P0 | **Chromium passed, phone trial open** | MB-4, MB-5, MB-6 | Use current live pose to issue signed mock commands while moving the surrogate around the route. Show clean stopping on camera loss or page hide, explicit restart, and capture-to-command timing. Save a replayable session without rear encoder data. |
| **MB-17** | Qualify a scan-built floor map | P1 | **Mapper exists** | MB-3 | Capture overlapping views of a course larger than one frame. Compare against independently surveyed positions, distances and loop closure. Repeat the MB-4 handoff checks on the rebuilt map and document view overlap, usable angles, and rescan guidance. |

For MB-4, set the useful viewing envelope from measured pose error, yaw error, usable pose age and the lane margin. Confirm the final speed and pose deadline against the chassis stop distances from MB-19. For MB-17, use the existing mapper limits of 48 views and 64 distinct tags as the first test envelope. [Phone app](../web/index.html) · [Image worker](../web/worker.js) · [Mapper limits](../crates/server/src/geometry.rs)

### 3. BuWizz bench

Use the target phone, hub and loose motors mounted for bench testing. The V5 steering fixture adds a small mechanical build. The full kart can stay unassembled during this stage.

| ID | Work package | Priority | Status | Depends on | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| **MB-9** | Commission the actual hub, rear motors and steering port | P0 | **Awaiting hub and motors** | MB-6, MB-7 | Log firmware, connector and port mapping, rear output socket and directions, steering feedback and sign, command-to-response latency, and low-duty reversal. Verify operator stop, browser suspension, write stall, deliberate link loss and watchdog expiry. Reconnection stays disarmed. |
| **MB-18** | Build and bench-test the standalone V5 steering fixture | P0 for V5 | **Digital fixture available** | MB-21 | Before full V5 disassembly, measure physical centre, polarity, endpoints, backlash, loaded repeatability, and clearance against the fixture worksheet. Confirm the keyed hard stop carries calibration load without skip or toggle. Record results in a filled fixture record. |

MB-18 can use a verified manual bench interface for its physical checks. MB-9 validates the project’s own Bluetooth stack. Record both stop paths separately. A phone-issued neutral while writes work differs from the hub’s timeout after writes cease. Chassis stopping distance belongs to MB-19. [Fixture procedure and acceptance bands](../models/kart/steering-fixture/fixture-commissioning.md) · [Fixture record template](../models/kart/steering-fixture/fixture-commissioning-record.template.json)

### 4. Fully assembled model

Use the chosen chassis, its measured tag rig, and a closed floor test area. Apply the corresponding V5 or V3.1 commissioning procedure.

| ID | Work package | Priority | Status | Depends on | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| **MB-8** | Build and measure the selected full kart | P0 | **Awaiting parts and build** | MB-18 for V5 | Inspect retention, gearing, hard stops, cable routing, service access, tyres and figure fit. Record physical mass, wheelbase, rear track, swept footprint and measured tag transforms. Save a named chassis profile and a commissioning record. |
| **MB-19** | Commission the assembled chassis and measure safe limits | P0 | **Awaiting assembled kart** | MB-8, MB-9 | Begin with wheels raised, then run low-speed manual straights and turns. Measure steering transfer and minimum turning radii, start and reversal behavior, brake versus coast, and stop distance after both an explicit stop and a link interruption. Record surface, charge state, firmware, timing, repeatability and the approved commands, speed and pose-age limits. |
| **MB-10** | Complete the first repeatable surveyed-map autonomous lap | P0 | **Open** | MB-16, MB-19 | Complete three consecutive laps from one arming on a rounded, surveyed course with continuous coverage through anchor handoffs. Record path and heading error, pose age, interventions and footprint clearance. In a separate low-speed trial, verify an occlusion stop within the measured margin and explicit re-arming. |
| **MB-20** | Repeat the autonomous lap on a scan-built map | P1 | **Open** | MB-10, MB-17 | Repeat the three laps using a separately built and validated map larger than one camera view. Include anchor handoffs after all starting anchors leave the frame. Compare path error, pose age, rejected fits and stop margin with the surveyed baseline. |
| **MB-11** | Qualify bounded gaps in vision | P1 | **Open** | MB-10 | Withhold observations during replay and simulation, then measure prediction and reacquisition in controlled runs. Set approved speed and gap duration from worst observed pose error plus stopping travel. Verify expiry causes a stop. |
| **MB-12** | Qualify physical three-point turns in measured clearance | P1 | **Verified fixtures in simulation** | MB-10, MB-14 | Run mirrored tight turns with uninterrupted visibility, a surveyed clear zone, and measured reversal response. Verify continuous rolling entry where feasible, a single speed crossing per reversal, a checked rejoin, and safe aborts. Log minimum swept-body clearance. |

Transfer measured steering and motor response into the matching simulation profile during MB-19. The desktop chassis benchmark compares braking and turn strategies under simulation assumptions. Choose floor speed limits from the worse measured stop path and the available clearance. [Chassis benchmark](../DESIGN.md#chassis-performance-benchmark) · [V5 commissioning](../models/kart/commissioning-checklist.md) · [V3.1 commissioning](../models/prototype/commissioning.md)

## Next trials

1. **Check the target phone with MB-2.** Run the [phone setup](PHONE.md) over trusted LAN HTTPS. Measure rear-camera capture and worker timings on the actual device.
2. **Run MB-3 and MB-4 on a surveyed layout, then MB-16 with mock output.** Record handoffs, pose error, stop timing and replay. Qualify scan-built maps separately under MB-17.
3. **Use the first available hub session for MB-9.** If the first build is V5, qualify MB-18 before full conversion. Use MB-19 to set floor limits before MB-10.
