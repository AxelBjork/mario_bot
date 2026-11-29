# Mario Bot design draft

This draft predates the chosen Rust stack and phone-local driving loop. See [TECH_STACK.md](TECH_STACK.md) for the current architecture and build requirements.

The first milestone is to follow a simple path in simulation. The hardware milestone is low-speed path following on a flat surface with an operator who can stop the kart from the phone. The architecture below is a working proposal.

## Architecture

```mermaid
flowchart LR
    subgraph Desktop[Desktop]
        Server[HTTPS app and WebSocket server]
        Control[Pose and state estimation, planning, and control]
        Simulation[Simulation, logging, replay, and model calibration]
        Server <--> Control
        Control <--> Simulation
    end

    subgraph Phone[Android Chrome]
        Camera[Camera preview and ArUco detection in WASM]
        UI[Path editor, overlays, and manual controls]
        Gateway[Command timeout, stop control, and Web Bluetooth]
        Camera --> UI
        UI --> Gateway
    end

    Kart[BuWizz 3.0, independent rear drive, encoded steering]
    Camera -->|WSS marker IDs and corners| Server
    UI -->|WSS path edits| Server
    Server -->|WSS pose and path updates| UI
    Server -->|WSS drive commands| Gateway
    Gateway -->|WSS telemetry| Server
    Gateway <-->|BLE motor commands and telemetry| Kart
```

Serve the app and WebSocket from a desktop origin that the phone trusts over HTTPS. Camera access and Web Bluetooth require a secure context, and the Bluetooth device chooser must be opened from a user gesture. Keep the phone page in the foreground during driving. [W3C Media Capture and Streams](https://www.w3.org/TR/mediacapture-streams/) · [Chrome Web Bluetooth documentation](https://developer.chrome.com/docs/capabilities/bluetooth)

## Vision and control data

- **Phone to desktop.** Send frame IDs, phone timestamps, frame dimensions, marker IDs, and ordered corners in source-image pixels. Keep the live video on the phone. Allow explicitly requested calibration or debug stills.
- **Desktop estimation.** Use calibrated camera intrinsics and fixed markers with known positions to locate the phone relative to the track. Use a kart marker with a measured mounting offset to recover the kart pose in the same coordinate frame. For the first vision experiment, keep the phone fixed and evaluate how many anchors are needed for reliable tracking.
- **Desktop to phone.** Send control mode, command sequence, and bounded drive and steering targets. Send path and pose updates separately so the overlay can display them without driving the kart.
- **Timing.** Measure serialized bytes per frame, end-to-end latency, and dropped or delayed observations. Use the phone's monotonic clock for command freshness and define how commands refer to the observations or phone-issued leases that produced them before enabling motion.

## Current estimator and planner prototype

`TECH_STACK.md` is authoritative for the current implementation. `kart-core::Tracker` now predicts map-frame pose from signed drive ticks and the measured steering angle, then fuses camera-derived pose observations with an extended Kalman update and rejects large innovations. Encoder-derived speed is filtered separately for direction changes. Track edits change the course consumed by the planner; they are map updates, not vehicle-pose measurements.

`TrajectoryPlanner` searches forward along the closed course for a pure-pursuit checkpoint whose curvature respects the measured steering limit. If no forward checkpoint fits and a prior checkpoint is reachable in reverse, it commands stop, waits for low measured speed, reverses a short distance, stops, and replans. This first step is a local heuristic. It does not solve global obstacle avoidance or guarantee a complete path for arbitrary track edits. Calibrate turn radius and reverse behavior in simulation first, then measure both on the raised-wheel bench before floor use.

## Stop behavior

The phone owns arming and the final decision to send a motor command. Start disarmed and require explicit arming for manual or automatic mode. Manual control should stop when the operator releases the input. Automatic control should stop when observations or commands become stale. Stop and disarm on a user stop, a stale or lost server connection, a hidden page, or a BLE disconnect. Clear queued drive commands and require explicit re-arming after recovery.

```mermaid
stateDiagram-v2
    [*] --> Disarmed
    Disarmed --> Armed: Operator arms and required links are healthy
    Armed --> Stopped: Stop request or required input becomes unavailable
    Stopped --> Disarmed: Stop latched and inputs reset
```

The phone requests a stop over BLE while it can still write to the device. For suspension, a browser crash, or a lost BLE link, configure and refresh the hub's connection watchdog. The BuWizz protocol specifies a watchdog that drops the connection on expiry and applies the configured motor stop behavior. Verify this with the actual firmware, measure stopping time, and choose brake or coast behavior on the bench before floor trials. [BuWizz 3.0 API 3.22](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf)

## Prototype plan

| Stage | Check | Evidence to record |
| --- | --- | --- |
| Synthetic vision | Detect ArUco markers in generated images and recover known poses. | Pose error under changes in scale, angle, and visibility. |
| Phone and desktop | Open the app over HTTPS and exchange marker and mock command messages over WSS. | Camera access, detection throughput, message sizes, and latency on the phone. |
| Mock motor output and simulation | Follow a straight segment and a curve with a simple controller. Inject stale commands and lost tracking. | Path error and a latched stop that blocks delayed commands until re-arming. |
| Hardware bench | With wheels off the ground, check motor directions, steering feedback and limits, BLE reconnects, and watchdog expiry. | Measured stop time for a severed connection, hidden page, or stalled browser. |
| Low-speed floor trial | Track a marked path and record a session for replay. | Repeatable path following and stops within the bounds established on the bench. |

The current software prototype uses a kinematic model and bounded-curvature receding-horizon planner. Add model identification, full trajectory optimization, or MPC only after the simpler loop has measured limits.

## Hardware candidates

| Item | Status |
| --- | --- |
| LEGO Mario Kart 72037 and BuWizz 3.0 Ultimate Bundle | Proposed purchases |
| Powered Up steering motor with encoder | Proposed purchase. Check fit, feedback, and steering travel. |
| Technic construction parts | Available |
| Android phone, desktop, and Wi-Fi | Available |
| ArUco track anchors and kart marker | To print |

## Open decisions

| Decision | What will inform it |
| --- | --- |
| Desktop runtime, browser tooling, and ArUco WASM build | A minimal HTTPS/WSS setup and detection throughput on the target phone. |
| Camera placement, marker layout, and calibration method | Useful field of view, pose stability, visibility, and overlay accuracy. |
| Protocol shape, update rates, and command expiry | Measured Wi-Fi latency and jitter, observation age, and stop behavior. |
| Drivetrain layout and steering reference | Packaging, motor behavior, encoder zero, and linkage limits. |
| Controller and logging format | Simulation results and the data needed for reproducible replay. |

## No-hardware vision data

The in-repository smoke check renders one AprilTag 36h11 marker, validates its ID across the native OpenCV server and Emscripten OpenCV build, and checks a synthetic planar pose fit. It verifies the toolchain boundary, not detector accuracy over camera conditions.

| Source | Useful for | Limits for Mario Bot |
| --- | --- | --- |
| [NAPA AprilTag benchmark corpus](https://huggingface.co/datasets/zwatx/napa-apriltag-benchmark) | A 3,000-frame synthetic `tag36h11` corpus with exact corner labels; includes small and steep tags, blur, motion blur, noise, uneven lighting, low contrast, compression, clutter, and empty frames. Suitable for repeatable detection recall, false-ID, and corner-error scoring. | It is a set of independent rendered frames rather than a video of one camera moving around a surveyed floor map. The benchmark is GPL-3.0; check its data terms before redistributing any corpus files. |
| [MILUV dataset](https://www.decar.ca/miluv/) and its [AprilTag example](https://www.decar.ca/miluv/docs/examples/apriltag.html) | Real camera measurements with AprilTags, camera calibration, motion-capture pose truth, and an existing frame-by-frame tag detection example. The devkit allows selecting individual experiments rather than downloading all data. | The platform is a quadcopter in a motion-capture arena, not a phone looking down at floor anchors. Its Python data loader and experiment-specific setup add integration work. |
| [TUM RGB-D](https://webshare.cvg.cit.tum.de/g/rgbd/dataset/) and [EuRoC MAV](https://projects.asl.ethz.ch/datasets/euroc-mav/) | Real image sequences with camera trajectories, useful for testing frame timing, replay, camera motion, and tracking behavior once observations can be injected. | They do not provide the fixed floor-tag layout needed to score this project's AprilTag localization directly. |

For the next software-only vision milestone, use the synthetic corpus for detector regression and a small selected MILUV experiment for realistic video replay. Keep the smoke test's generated marker as the fast offline check. Do not treat processed tutorial videos with detector overlays as ground truth.

## Cart simulation demo

The `kart-sim` CLI consumes a validated course and one initial map-frame pose. It reuses the core pure-pursuit controller and tracker, while a simple bicycle model produces encoder feedback and ground-truth motion. Steering has a rate limit; two deterministic lateral/yaw disturbances are injected per three-lap run, and periodic noisy pose detections correct the estimate. Commands, poses, detections, and cross-track metrics are written to JSON; an SVG plots the cart and command traces. This exercises the control loop without claiming camera or hardware validation.

The same binary can serve an HTTPS simulation page. The page receives the bulk command sequence and scrubs it locally while showing the map, driven trail, pose detections, and selected kart pose. Track points can be dragged to reshape the course; Shift-drag translates the complete path, and either edit posts the new course to the Rust simulator for a full trajectory recalculation. Empty-map dragging pans the viewport and the wheel zooms. The page uses the synthetic pose seed and deterministic simulator only; it does not call the camera, BLE, or phone app.
