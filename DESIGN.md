# Mario Bot design draft

The simulator exercises the shared Rust controller today. The hardware milestone is low-speed path following on a flat surface with an operator who can stop the kart from the phone. See [the technology stack](docs/TECH_STACK.md) for build requirements.

## Architecture

```mermaid
flowchart LR
    subgraph Desktop
        Server[HTTPS setup, calibration and floor mapping]
        Simulation[Simulation and local logs]
        Replay[Offline replay]
        Bench[Linux BlueZ bench tool]
        Simulation -->|session.json| Replay
    end
    subgraph Phone[Android Chrome target]
        Camera[Rear camera and AprilTags]
        Control[Pose tracker and controller in Rust WASM]
        UI[Operator controls and overlays]
        Gateway[Web Bluetooth]
        Camera --> Control
        UI <-->|Arm, stop and state| Control
        Control <--> Gateway
    end
    Server <-->|HTTPS setup and course| UI
    Gateway <-->|Live BLE| Kart[BuWizz 3.0]
    Bench <-->|Separate bench session| Kart
```

The phone runs the feedback loop locally. Serve the app from a trusted HTTPS origin. Camera access and Web Bluetooth require a secure context, and the Bluetooth chooser requires a user gesture. Keep the phone page in the foreground during driving. [W3C Media Capture and Streams](https://www.w3.org/TR/mediacapture-streams/) · [Chrome Web Bluetooth documentation](https://developer.chrome.com/docs/capabilities/bluetooth)

## Vision and control data

The desktop solves setup geometry from tagged board and floor views. The browser worker uses the calibrated course and keeps one parsed, validated course per worker. The [live phone app](docs/PHONE.md) connects camera capture, the WASM controller, session export and Web Bluetooth. Desktop Chromium tests use generated pixels and fake GATT. Android and physical trials remain open. The separate Linux bench tool has no autonomous path input.

[Controller](crates/core/src/control.rs) takes an immutable track, command delay and timestamped measurements. It owns the pose tracker, planner and stop state. [The simulator runner](crates/sim/src/runner.rs) owns the plant, lap accounting, termination and trace. The camera trial queues delayed observations. Fast preview supplies plant truth directly. Only simulation and its offline replay declare the free space and reversal distances used for recovery.

### Calibration and mapping

Calibration and mapping share one blocking worker permit. A second request gets HTTP 503 while the solver is busy. Invalid geometry returns 422 and worker failures return 500. [Calibration](crates/server/src/geometry/calibration.rs) uses a homography per view. At least eight views need four distinct board IDs each. Views with all four projected outer tag centres within 3 px of an earlier view count once. Two views must differ in perspective by at least 0.01 per board pitch. These are synthetic-data heuristics. Lens distortion, motion blur and real board coverage still need testing. [Mapping](crates/server/src/geometry/mapping.rs) requires connected overlap, solver convergence and at most 3 px reprojection RMS.

The [native smoke test](scripts/smoke-native.py) uses temporary HTTPS, ideal 1280 × 960 projections, 950 px focal lengths, 60 mm tags and 80 mm pitch. With 12 varied views the four intrinsic parameters were within 0.1 px of truth. Two overlapping views recovered 12 floor positions within 1 mm per axis and yaw within 0.001 rad. Repeated frames, translation-only views, duplicate board IDs and disconnected scans returned 422.

## Current state estimation and sensor usage

The estimators report the kart's rear-axle midpoint in the floor map as `x` and `y` in metres with yaw in radians. The planner also receives signed forward speed in m/s. Each path supplies these values from different inputs.

| Runtime | Pose and speed inputs |
| --- | --- |
| Browser synthetic camera | Projected AprilTag corner observations. The estimator derives signed speed and yaw rate from successive visual poses. No encoder or accelerometer input. [Camera trial](crates/sim/src/camera.rs) |
| CLI and HTTPS fast preview | The planner reads the plant’s absolute rear-axle pose and signed speed at every control step. The trace also emits diagnostic pose samples every 100 ms with seeded noise of 5 mm per position axis and 1° in yaw. [Simulation runner](crates/sim/src/runner.rs) |
| Desktop session replay | Timestamped poses or tag corners pass through the shared controller. The CLI emits the recorded and computed target and the controller state at each tick. [Replay entry point](crates/server/src/main.rs) |
| Target kart | Two BuWizz Power Functions (PF) rear motors supply no drive encoder feedback. The Powered Up 88013 steering motor has a rotation sensor. Using it as steering feedback requires a centre reference and the selected linkage's motor-angle-to-wheel-angle conversion. The app checks PU3 position bounds and health. Steering sign, response and mechanical centre await measurement. [BuWizz API v3.22, device status](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf#page=6) · [LEGO 88013 specifications](https://www.lego.com/en-us/product/technic-large-motor-88013) · [Phone entry point](crates/phone/src/lib.rs) |

### Vision-only estimator

The shared vision code fits the camera pose from fixed floor tags, projects the observed kart tag corners onto planes at their known heights, and fits a level rear-axle pose. `kart_core::control::PoseTracker` checks capture age, time order, and whether position and heading changes are plausible under the configured speed and steering limits. It projects the position change onto the mean heading to estimate signed speed and divides the wrapped heading change by the frame interval to estimate yaw rate. Both rates are bounded and smoothed with equal weight on the previous estimate and the latest measurement. Between frames, it extrapolates along a constant-speed, constant-yaw-rate arc for at most 100 ms from the last accepted pose. At 250 ms since the last accepted capture or arming, the controller latches neutral. It checks the deadline before accepting another frame, even when no tick occurred during the gap. A new arm resets tracking and planning. [Vision geometry](crates/core/src/vision.rs) · [Pose tracker](crates/core/src/control/tracker.rs)

### Rear drive and steering control

The BuWizz 3.0 API provides a configurable 100 Hz PID servo on Powered Up ports for measured motor speed or position. The two PF rear outputs accept signed PWM commands and support current limiting. The target control loop uses camera-derived speed for rear drive feedback and can delegate steering position control to the hub on the enabled Powered Up port. [BuWizz API v3.22, motor outputs and servo modes](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf#page=8)

### Accelerometer status

The BuWizz 3.0 Pro status report documents a three-axis accelerometer and a nominal report cadence of about 20 Hz. The current Rust decoder reads position and motor type for the configured steering port, plus health flags and hub voltage. Accelerometer data from the hub and motion sensors from the handheld phone are unused in the runtime, estimator and replay format. The phone moves with the operator, so its IMU would describe camera motion. The chassis-mounted hub sensor could observe kart acceleration after mounting-axis and bias calibration and gravity compensation. Integrating its acceleration into speed would accumulate bias and gravity errors, and it gives no direct absolute position or yaw observation. [BuWizz API v3.22, device status](https://buwizz.com/BuWizz_3.0_API_3.22_web.pdf#page=6) · [Status decoder](crates/core/src/buwizz.rs)

### Planner

`TrajectoryPlanner` searches forward along the closed course for a pure-pursuit checkpoint whose curvature respects the steering limit. The hardware-free simulator also gives it a declared obstacle-free recovery envelope. When normal pursuit cannot turn onto a downstream segment, the planner can slow while rolling, plan a reversing maneuver, and verify its rejoin. A blocked or misaligned start can still require a stop before planning. The shared planner requires explicit clearance before it can leave the lane. Actual hardware steering and reverse behavior still need bench measurements.

## Linux BuWizz bench

The standalone [kart-ble](crates/ble/src/main.rs) process owns a single BlueZ connection for bench commissioning. It shares the [packet codec](crates/core/src/buwizz.rs) with the Rust workspace. Neither HTTPS server can command the motors. The temporary desktop test path operates independently of the phone driving loop.

The [bench session](crates/ble/src/session.rs) can passively monitor status or run one bounded command with explicit arming. It uses PF5 and PF6 in hub order and assumes a type-46 motor on PU3. Steering uses the hub's position mode with the initial encoder close to zero. This assumes a signed little-endian interpretation of the 32-bit position counter. The sign, zero, mechanical transfer and watchdog behavior all need physical measurements. See the [bench guide and mock test conditions](docs/BUWIZZ.md).

## Stop behavior

The [phone supervisor](web/motor.js) starts disarmed. It checks status and requires a fresh confirmation for each physical arm. Bench pulses stop on release or after 350 ms. Automatic output waits for two accepted post-arm poses. The controller runs at a requested 40 ms interval and uses a measured profile for forward-only PF duty and signed PU3 position. The mapping assumes linear response. Reverse recovery stays disabled.

The writer serializes GATT operations and keeps only the newest pending drive. The 100 ms write and command deadlines, 200 ms status deadline and 250 ms pose deadline are software checks. Stop, focus loss, hiding the page and link loss discard pending drive and require a new arm. A timed-out write may still be in flight. The supervisor disconnects and reports that stopping is unconfirmed. See [commissioning and test conditions](docs/PHONE.md).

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
| Phone and desktop | Open the app over HTTPS and run marker detection and mock control locally. | Camera access, detection throughput, message sizes, and latency on the phone. |
| Mock motor output and simulation | Follow a straight segment and a curve with a simple controller. Inject stale commands and lost tracking. | Path error and a latched stop that blocks delayed commands until re-arming. |
| Hardware bench | With wheels off the ground, check motor directions, steering feedback and limits, BLE reconnects, and watchdog expiry. | Measured stop time for a severed connection, hidden page, or stalled browser. |
| Low-speed floor trial | Track a marked path and record a session for replay. | Repeatable path following and stops within the bounds established on the bench. |

The current software prototype uses a kinematic model and bounded-curvature receding-horizon planner. Add model identification, full trajectory optimization, or MPC only after the simpler loop has measured limits.

## Hardware candidates

| Item | Status |
| --- | --- |
| LEGO Mario & Standard Kart 72037 | Donor for the original Mario figure, wheels, hubcaps and printed nose badge. |
| BuWizz 3.0 Pro (`t1116c01.dat`) and two BuWizz Motors (`t1190c01.dat`) | One motor per Power Functions port and rear wheel. These motors provide no drive encoder feedback. |
| Powered Up Technic L motor 88013 (`22169.dat`) | One vertical position-controlled output drives the single front tie bar. Center Steer calibration is open. |
| Technic construction parts | Ordered stock is documented below. [Parts inventory](#parts-inventory) |
| Android phone, desktop, and Wi-Fi | Available |
| ArUco track anchors and kart marker | To print |

### Parts inventory

Use the ordered inventory as the source for part availability whenever the
project adds or revises a build. It records 570 ordered pieces across 76 lots,
including exact colors and conditions. Reconcile each build BOM against these
quantities and the available pieces from the 72037 donor set. Build BOMs
describe what each model consumes. Account for parts already assigned to a
build when planning a second build. [Inventory XML](docs/ordered-parts.xml) ·
[Illustrated inventory](docs/ordered-parts.pdf) · [72037 donor inventory](ldraw/cad/data/stock-inventory.csv)

The BuWizz equipment and the 88013 steering motor are tracked separately in the
electronics list. [Electronics list](models/kart/provisional-electronics.csv)

### Bench prototype

The bench prototype uses a fixed 3:1 drivetrain and direct steering geometry. Four donor 6541 Technic bricks replace the upper seat-column bricks and preserve both modeled seat load paths. The mechanical purchase list drops to 167 pieces across 22 lines, with the 88013 listed separately under electronics. Official LDraw inspection and the published motor photograph agree that the selected rounded-end socket is rearward on both mounted drive units. The [digital report](models/prototype/validation.json) records the preserved ±22° command range, 10.402 mm nominal clearance and completed model checks.

Physical assembly and driving remain pending. Start with both rear wheels raised, confirm the slower output on each actual motor and verify steering at approximately ±15° before the first floor run. Complete the bare-chassis checks before the stock Mario dry-fit and the optional donor bodywork trials. Record hardware results in an independent [commissioning record](models/prototype/commissioning-record.template.json). [Bench assembly and purchasing package](models/prototype/README.md)

### Integrated design

The V5 M3.1 prototype uses two independent 3:1 rear drives and an 88013-powered front rack. The wheelbase is 224 mm, with 184 mm front and 208 mm rear track. The model preserves all 795 Mario pieces and removable donor bodywork. [Integrated kart review](models/kart/review.md) · [Historical CAD and review tags](models/README.md)

Mario's stock CAD now seats the cap on its hinge pin and axle, with the crown, rear rim and M badge corrected against the set instructions and physical build photos. The ear tiles use approximate printed artwork, and the original nose mesh uses smooth shading. The correction preserves Mario's inventory and seat mount. [Stock model sources](ldraw/cad/data/reference/SOURCES.md)

#### Independent audit closeout

The [frozen design closure](audits/closure.md) records the current placement corrections, installation order and rack pivot options. The figures below describe the earlier audit baseline.

The four audit submissions found that the earlier CAD could neither assemble nor steer as drawn. Stage 1 recorded eight assembly or operating blockers and five significant risks. Stage 2 traced how the validators missed them and found additional release problems in the fixture, BrickLink exports, and assembly instructions.

| Audit finding | Change and verification |
| --- | --- |
| The 88013 mounting pins entered solid walls. The pinion bearings floated, rack pivots collided, and the linkage reached toggle ahead of its stops. | The motor uses four genuine lower side bores with supported pinion bearings and captured rack guides. The shaft-keyed 6536 arm contacts stationary cradle pins at ±97.75° motor in the FCL model, 2.023 LDU before toggle. Operating steering is ±25° equivalent. |
| Chassis holes were double-occupied or used the wrong pin type. Front and rear wheel caps clashed with bushes or protruding axles. | Corrected the fasteners and bracing, seated all four cap stacks, and used 5.5L 32209 front spindles and 8L 3707 rear axles. The nominal clearance is 10.448 mm overall and 11.753 mm under the body and chassis. |
| The cockpit was off-grid, the backrest lacked retention, the decorative wheel faced away from Mario, and custom panels and exhaust parts overlapped. | The raised seat locates on four jumpers and dual-pinned pedestals, with the donor backrest clip-and-bar joint restored. The decorative wheel faces Mario. The modified dash, side-pod and exhaust geometry passes the assembled-pose penetration audit. |
| The hub was difficult to insert, the button lacked a reliable load path, and the plug and cable checks missed obstructions. | The revised manual fits the complete hub, forks and docks from below before closing the switch bridge. A guided two-post actuator has a nominal 0.20 mm rest gap and 2.40 mm stop travel. CAD checks reported zero wiring or drive-plug crossings. The sampled lift-and-tilt waypoints are clear, and lifting the seat module clears the modeled USB-C charging path. |
| Earlier validators accepted incompatible mates and incomplete checks. The review also treated eight inherited stock contacts near mounts as blockers. | Validators use verified motor bores, typed coaxial mates, retained underside tubes, and explicit plug envelopes. The stock audit now checks the overlap region itself. The eight flagged pod and rear-engine overlap regions are each at least 1.60 mm from the adjacent mounting geometry. The separate FCL conversion checks cover the sampled install and service paths. |
| The fixture inherited steering defects, and the wanted lists and manual contained assembly and ordering errors. | The 196-piece fixture uses the revised mechanism. The BrickLink exports consolidate lots and map the LDraw round plate to catalog ID 4032. The 468-piece add-on BOM reuses four donor half-pins and purchases the remaining 26 with flexible colors. The main manual covers all 1,263 non-Mario placements in 117 numbered steps and references the donor instructions for Mario. |

Strict digital verification covered 2,058 placements and 2,116,653 pairs at the assembled pose. It reported zero new interferences across all severity tiers and containment, one physical component, zero Category D connectivity defects, seven of seven Category C interfaces, 26 of 26 bearing checks, and three of three gear checks. Steering validation sampled 33 poses. The modeled front wheel-to-body clearance was 10.16 mm in the operating range and 9.23 mm in the calibration range. The donor reconstruction still contains internal offsets, including within Mario and the exterior shells. [Stock-reference audit](models/kart/stock-reference-audit.md) · [Conversion checks](models/kart/conversion-dependencies.json)

The audit baseline at `544ed2d` passed the strict check and all 44 automated tests. A clean extraction of that review bundle reproduced the CAD source hash, 19 deterministic outputs, and both instruction manuals' page counts and text.

Physical commissioning remains open. Test the standalone fixture for backlash, retention, free sweep and repeatable stops. Dry-fit original body modules and verify the hood, backrest, and wheel caps under load. Check the real plug boots, cable lengths and strain relief, button travel, cooling, drivetrain end float, and loaded clearance before low-speed operation. Keep `build_ready = false` and `fixture_bench_passed = false` until the measured results are recorded. [Fixture commissioning](models/kart/steering-fixture/fixture-commissioning.md) · [Vehicle commissioning checklist](models/kart/commissioning-checklist.md)

## Open decisions

| Decision | What will inform it |
| --- | --- |
| Desktop runtime, browser tooling, and ArUco WASM build | A minimal HTTPS setup and detection throughput on the target phone. |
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

## Hardware-free simulation baseline

`kart-sim` runs the same plant in the CLI, HTTPS fast preview, and browser WASM trial. A scenario supplies a closed path, lane width, vehicle parameters, planner limits, and an initial map-frame pose. The fast simulator also uses a lap count and a seed for diagnostic pose samples. Each path supplies pose and signed speed to the shared planner. The planner requests signed speed and equivalent steering angle. A simulated actuator adapter converts these targets to PWM and steering commands using motor back-EMF and rolling-load feedforward plus proportional speed feedback.

### Plant states and dynamics

The plant state is $[x,\ y,\ \psi,\ v,\ s,\ d,\ I_L,\ I_R]$. The rear-axle midpoint is $(x,y)$, $\psi$ is heading, $v$ is signed longitudinal speed, $s$ is steering actuator angle, $d$ is signed ramped PWM, and $I_L$ and $I_R$ are the two motor currents. The held inputs are signed PWM $p$, normalized steering $u_s$, and the selected neutral mode. Wheelbase is $L$ and total mass is $m$. Define $\operatorname{sat}_b(z)=\operatorname{clip}(z,-b,b)$ and $[z]_+=\max(z,0)$.

$$
\boxed{
\begin{bmatrix}
\dot x\\ \dot y\\ \dot\psi\\ \dot v\\ \dot s\\ \dot d\\ \dot I_L\\ \dot I_R
\end{bmatrix}
=
\begin{bmatrix}
v\cos\psi\\
v\sin\psi\\
v\tan\delta/L\\
F_{\mathrm{net}}/m\\
\operatorname{sat}_{\dot s_{\max}}(e_s/\tau_s)\\
\operatorname{sat}_{d_{\max}/T_{\mathrm{ramp}}}
\bigl((\operatorname{sat}_{d_{\max}}(p)-d_k)/\Delta t\bigr)\\
(I_L^\star-I_L)/\tau_I\\
(I_R^\star-I_R)/\tau_I
\end{bmatrix}
}
$$

**Steering.** The function $h$ maps actuator angle to equivalent bicycle steering. It is the identity in the demo and a piecewise-linear 21-point table when a linkage transfer is configured. The steering error applies half the configured backlash $b$ on each side, with direct return to centre.

$$
\delta=h(s), \qquad
s^\star=h^{-1}\!\left(\delta_{\max}\operatorname{sat}_1(u_s)\right), \qquad
e_s=
\begin{cases}
-s & s^\star=0,\\
\operatorname{sgn}(s^\star-s)\,[\,|s^\star-s|-b/2\,]_+ & s^\star\ne0.
\end{cases}
$$

**Rear motors.** With yaw rate $r=\dot\psi$, rear track $t_r$, wheel radius $R_w$, and reduction $G$, the two outer motor sockets turn at

$$
\omega_L=\frac{G}{R_w}\!\left(v-r\frac{t_r}{2}\right), \qquad
\omega_R=\frac{G}{R_w}\!\left(v+r\frac{t_r}{2}\right).
$$

For each rear motor $i$, battery voltage $V_b$, back-EMF constant $K_e$, and resistance $R_m$ give the current reference. A nonzero $p$ selects powered mode. Zero $p$ selects the configured coast or active-brake mode.

$$
I_i^\star=
\begin{cases}
\operatorname{sat}_{I_{\max}}\!\left((V_b d_i-K_e\omega_i)/R_m\right) & \text{powered},\\
0 & \text{coast},\\
\operatorname{sat}_{I_{\max}}\!\left(-K_e\omega_i/R_m\right) & \text{active brake}.
\end{cases}
$$

The demo applies $d_L=d_R=d$. With the electronic differential enabled, it uses $\rho=\operatorname{sat}_{0.95}(t_r\tan\delta/(2L))$ and $\bar d=\operatorname{sat}_{d_{\max}/(1+|\rho|)}(d)$, then sets $d_L=\bar d(1-\rho)$ and $d_R=\bar d(1+\rho)$.

**Longitudinal force.** Each motor's effective current accounts for drivetrain friction $I_0$. Wheel torque includes torque constant $K_t$ and gearbox efficiency $\eta$. The rear traction cap uses $l_f$, the distance from the centre of gravity to the front axle.

$$
\begin{aligned}
I_{i,\mathrm{eff}} &=
\begin{cases}
I_i-I_0\operatorname{sgn}(\omega_i) & |\omega_i|>10^{-7}\ \mathrm{rad/s},\\
\operatorname{sgn}(I_i)\,[\,|I_i|-I_0\,]_+ & \text{otherwise},
\end{cases}\\
T_{w,i} &= \eta G K_t I_{i,\mathrm{eff}},\\
F_0 &= \mu m g l_f/L, \qquad F_{y,r}=m|vr|l_f/L,\\
F_{x,\max} &=
\begin{cases}
\sqrt{[F_0^2-F_{y,r}^2]_+} & pv<0\ \text{and motor force opposes motion},\\
F_0 & \text{otherwise},
\end{cases}\\
F_{\mathrm{drive}} &=
  \operatorname{sat}_{F_{x,\max}}\!\left(\frac{T_{w,L}+T_{w,R}}{R_w}\right),
\qquad F_{\mathrm{roll}} = C_{\mathrm{rr}}mg,\\
F_{\mathrm{net}} &=
\begin{cases}
F_{\mathrm{drive}}-F_{\mathrm{roll}}\operatorname{sgn}(v)
  & |v|>10^{-7}\ \mathrm{m/s},\\
\operatorname{sgn}(F_{\mathrm{drive}})\,[\,|F_{\mathrm{drive}}|-F_{\mathrm{roll}}\,]_+
  & \text{at rest, powered},\\
0 & \text{at rest, coast or brake}.
\end{cases}
\end{aligned}
$$

The plant integrates with RK4 at $\Delta t=1$ ms. It holds the duty slope fixed within each substep, using $d_k$ at the start of that substep. After integration it clamps the steering actuator, duty, and currents to their configured limits. A zero-speed guard prevents drag or residual current from reversing the kart. Commands update every 20 ms and are applied after an 80 ms transport delay. [Plant implementation](crates/sim/src/physics.rs)

The prototype-derived demo uses a 1.25 kg estimated mass, 248 mm wheelbase, 208 mm rear track, 34.4 mm rear wheel radius, 3:1 reduction, 0.80 gear efficiency, `μ = 1.0` (assumed for rubber tires on a clean wood floor), and `C_rr = 0.025`. With the centre of gravity 128.7 mm behind the front axle, the static rear traction cap is 6.36 N and rolling resistance is 0.307 N.

The supply is fixed at 12 V. Motor resistance is 2.258 Ω, back-EMF constant 0.0611 V·s/rad, torque constant 0.0839 N·m/A, and friction current 0.24 A. Each motor has a 20 ms current response time and a 1.2 A cap. The demo uses coast at neutral, a 75% PWM cap (1.58 m/s steady loaded speed, 1.59 m/s no-load), and a 0.5 s ramp from zero to that cap.

The steering actuator uses a 120 ms time constant, a π rad/s rate limit, and zero backlash. The demo commands up to ±25° for a 0.532 m minimum rear-axle radius. The bench CAD gives mechanical stops at ±29.36° and a nominal ±22° command range. [Demo course](examples/demo-course.json) · [Physics defaults and tests](crates/sim/src/physics.rs)

Bench-supplied no-load and stall measurements informed the motor constants. Mass and centre of gravity are estimates. Friction, gear efficiency, voltage under load, actuator response, and transport delay need validation on the built kart. The model assumes a level surface, a fixed supply, no lateral slip and static axle loads. The physical commissioning profile starts around ±15°, with ±30° a stretch target for the hardware.

Telemetry derives lateral acceleration as $a_y/g=vr/g$. Forward g is the signed change in longitudinal speed over a control tick divided by $g$. Negative forward g means the kart is decelerating in forward travel or accelerating in reverse. The motor table shows requested PWM, applied PWM at each rear motor, and signed winding current. The plant has no battery charge model. The lateral telemetry warning threshold is 0.4 g. The demo planner uses its own 2.943 m/s² (0.30 g) cornering target, with slider limits up to 0.60 g and the loaded profile's steady 75% PWM speed (1.58 m/s).

The default 0.64 m lane follows a roughly 3.32 m × 1.60 m centerline with rounded ends and a shallow S-bend. Eight visible anchors define the sampled curve. For off-lane recovery the simulator declares a clear 1.25 m radius around the rear axle at maneuver planning time. The approach is also bounded in distance and time. The planner checks position and heading before returning to ordinary pursuit. This envelope assumes empty simulated space.

Lap progress projects the rear axle onto an arc within reach of its actual movement. During a recovery it holds the last accepted station. A verified rejoin credits only the local signed course advance reachable from the distance actually driven. Command frames report pose, plant state and recovery status at the start of each control step. The final pose, plant state and elapsed time include the last applied command.

The HTTPS UI receives the bundled scenario and fallback trace in one response. Editing the course or planner limits pauses playback. Geometry edits draw a ghost course over the active track. **Run track** applies the draft geometry and limits to a new simulation from its start line. **Run from here** starts from the selected pose with the active limits. Runs terminate on lap completion, five seconds without movement, or their time budget.

## Chassis performance benchmark

`kart-sim benchmark PHYSICS_JSON OUT_JSON [--course FILE] [--pose FILE] [--turns FILE]` is an offline comparison using the same Rust plant. Pass a `PhysicsConfig` profile and reuse the same course and turn cases across chassis. The report records the effective profile, including defaults for fields omitted from the input. All results are simulated.

| Report section | What it measures |
| --- | --- |
| `plant` | Direct commands at the profile's own PWM and steering limits. Reports forward and reverse acceleration, steady speed, coast and brake stops including command delay, a curved braking comparison, steering step response, full-lock circle tests, and inner and outer swept diameters. |
| `turns` | Standing start and stopped rejoin at shared poses. Compare forward-only Dubins paths with Reeds–Shepp paths that include reverse. Sample several feasible turn radii, reject paths that fail the rectangular footprint clearance check, and run up to 12 paths per class at four speed scales from the profile's no-load speed. |
| `planner_lap` | A separate one-lap result using the current online planner and the supplied course's speed and cornering settings. |

Custom turn inputs follow [benchmark-turns.json](examples/benchmark-turns.json). Each turn needs entry and rejoin rear-axle poses, a convex counterclockwise boundary of the available space, and an optional clearance margin. Distances are in metres and yaw is in radians. To use the chassis's measured plan-view envelope, add a top-level `footprint` with `width_m`, `front_extent_m`, and `rear_overhang_m`, with both longitudinal extents measured from the rear axle. The default uses the course width, 90 mm rear overhang and wheelbase plus 85 mm in front.

Trials count steering and braking time, including the stop before reversing. Completion requires the footprint margin throughout the simulated motion, an endpoint within 50 mm and 8° of the goal, and speed at or below 1 mm/s. The report records the fastest completed trial in each class, counts clearance failures, stop-pose misses and timeouts, and includes the winning drive traces and time spent near actuator, current and traction limits. A missing winner means the sampled search produced no valid execution for that class.

These are comparisons of local turns with a bounded path and speed search. The plant's level surface, constant voltage and kinematic lateral motion make tight geometry and actuator comparisons repeatable. High-speed cornering, tyre scrub, and hardware thermal or battery limits need bench or driving measurements before using absolute results as design targets. [Benchmark implementation](crates/sim/src/benchmark.rs) · [Turn comparison](crates/sim/src/benchmark/turns.rs)

With the integrated kart profile, the bundled roomy 90° turn took 4.14 s forward-only and 6.16 s with reverse. The tight 90° fixture had a valid reversing run in 8.00 s with 102 mm of modeled footprint clearance. The forward-only search found no candidate that passed its geometry check there. The separate planner run on the integrated kart tight course took 15.68 s. These results use the profile's inherited 30% PWM cap and the default rectangular footprint.

The `plant.curved_braking` trial starts each mode from the same simulated state at half steering. With the demo physics profile the kart starts at 1.576 m/s and 0.226 g lateral acceleration. It reaches 0.788 m/s in 0.42 s over 0.534 m on coast, in 0.24 s over 0.314 m with active neutral braking, and in 0.36 s over 0.474 m with a −75% PWM request. All times include the 80 ms transport delay. Active neutral braking applies zero motor voltage as soon as the command takes effect. Opposing PWM uses the configured duty ramp and shares the estimated rear grip with lateral force. The benchmark ends each trial at the target speed. The normal forward corner controller keeps its existing behavior until the actual hub modes and braking distances can be measured.

## Synthetic camera trials

The browser steps the Rust simulator plant from visual poses. The default fast trial projects floor and kart tags with a fixed pinhole camera into 960 × 720 image coordinates every 100 ms of simulated time. The editor accepts front-facing tags whose four corners are 3 px inside the frame and whose shortest edge is at least 12 px. The shared pose fit estimates the camera from floor corners, then intersects kart-corner rays at their mounting heights and fits a level rear-axle pose. The controller estimates speed and yaw rate from successive detections. Ground truth generates observations and scores the run.

The [video panel](docs/VIDEO.md) adds two pixel-driven sources. The Rust [operator model](crates/sim/src/camera/motion.rs) samples a camera transform at each simulated capture. The worker renders AprilTags on a white field or a perspective view of the V5 model, applies image effects, detects tags with OpenCV and feeds only fitted poses to the trial. A second view on the editor shows coverage. Rendering, detector delivery delay and plant control ticks have independent timing. A generated frame can wait for processing without advancing simulation time. Live sources keep one pending frame and drop superseded work.

On port 8444 the [live recording controls](docs/VIDEO.md#save-recent-live-footage) sample the same camera video separately from detection. The page transfers at most one waiting frame to a dedicated worker. WebCodecs prefers hardware acceleration, falls back to browser encoding, and targets 15 fps at 2.5 Mbps with a keyframe each second. It tries H.264 and VP8. The worker keeps at most 120 seconds and 48 MiB of compressed packets, evicting whole keyframe groups. Packaging a seekable MP4 or WebM on demand needs additional temporary memory. There is no continuous upload.

Every three seconds the page checks the 95th percentile of detection age and the fraction of skipped encoder submissions. Above 150 ms or 20% skipped it drops recording to 10 fps. Two consecutive slow detection windows or continued encoder pressure at 10 fps suspend recording for that session. These are engineering thresholds pending Android validation. The driving app on port 8443 does not load the recorder.

A trial starts from rest at the start line or at the rear-axle pose selected on the timeline. It drives one lap within the simulation budget and uses the same simulated three-point recovery envelope as the fast simulator. At 250 ms without a fresh pose, it latches a neutral command and measures the remaining travel with the configured actuator delay and neutral mode. The timeline marks that event.

When pursuit runs out of steering, recovery can use the rolling approach as its first forward leg. This applies to tight sampled curves from the track editor as well as sharp individual waypoints. The planner estimates the distance to the zero-speed crossing from a table generated by the current plant profile, including delay, duty ramp, and motor current response. It requests opposite drive before reaching the planned reversal point. Steering begins moving toward the next leg as speed falls. The command keeps its sign through the crossing until fresh motion confirms the new direction. The final forward leg checks the rejoin while rolling, then returns to normal pursuit with gradual acceleration.

Moving the demo's rightmost editor anchor out by 0.45 m reproduced the pre-reversal stop. The previous projected-camera run spent 740 ms at zero speed before its first reverse request at default pace. The edited course now reaches its first reverse request while moving at default pace and at the slider maxima. In a projected-camera sweep of 168 single-anchor edits at default pace, 152 completed with the rolling entry compared with 150 before. At that revision two edits that previously completed stalled after a rejoin or missed lap completion. [Edited-track regression](scripts/smoke-camera.mjs)

The original sweep offsets were not archived. Two reproducible regressions moved zero-based anchor 5 by (+0.45, +0.45) m or anchor 7 by (+0.60, +0.60) m and remapped the start pose. Before the fix they stalled at 0.527 and 0.988 laps. The planner now preserves feasible forward pursuit and curvature on sampled bends and considers observed as well as filtered speed for braking. Simulation clips progress projection to the reachable interval across the finish line. Both edits now complete.

On 2026-12-13 a new projected-camera sweep completed 320/320 edits compared with 293/320 before these fixes. For each of eight demo anchors the [test](scripts/smoke-camera.mjs) applies all eight nonzero combinations of −1, 0 and +1 per axis times 0.15, 0.30, 0.45, 0.50 and 0.60 m. Use `KART_SWEEP=1` to append these cases to four required regressions. Conditions were 1.50 m/s, 0.30 g, remapped start, simulated clear recovery area and footprint scoring disabled. Completion tests progress and control behavior. They provide no clearance guarantee for real tracks.

The 0.42 m lane sharp-rectangle tests used both mirrored directions at the default settings (1.50 m/s and 0.30 g) and the slider maxima (1.58 m/s and 0.60 g). Each lap completed four rolling rejoins and eight reversals. The native median time within ±0.02 m/s per reversal fell from 370–380 ms to 60 ms across those fixtures. The projected-camera median was 80 ms at both settings. Both paths issued adjacent opposite-sign PWM requests without a neutral command. The speed graph marks the request tick. The plant still takes time to change direction, and the camera trial still latches neutral after a tracking timeout. Steering, grip, and braking response require measurement on the built kart. [Projected-camera regression](scripts/smoke-camera.mjs)

The fixed overhead planner draws the four ground intersections of the camera frustum, highlights the currently visible floor tags, and shows the latest accepted pose. The six floor tags sit outside the default lane, including their white borders. Track edits preserve the floor layout. The selected camera preset controls the view independently.

Automated tests rasterize AprilTag pixels and run the actual detector. They also cover delayed and missing observations and detailed footprint clearance. The projected corner model assumes known intrinsics and mounting geometry, a planar floor, and ideal observations inside its visibility envelope. Phone processing times, motion blur, handheld camera handoffs, and physical stopping distances require separate tests.

The demo limits PWM to 75% (1.58 m/s steady speed) and requests up to 1.50 m/s by default. Its 2.943 m/s² (0.30 g) lateral acceleration target is a planner setting; slider limits extend to 1.58 m/s and 0.60 g. Courses without `corner_accel_mps2` use the original 0.22 m/s² target. On the fixed-camera demo, projected feedback completed a 6.50 s simulated lap (6.52 s with rendered AprilTag pixels and a 2.7 cm modeled clearance bound) with no recovery maneuvers; full-pace 1.58 m/s and 0.60 g completed in 5.68 s projected (5.62 s fast preview). This tuning is simulation evidence for hardware evaluation and still requires physical validation on the built kart.

On the development host, the warmed Node/WASM smoke test took 629 ms for the rendered-pixel lap and 194 ms for projected corners with the same footprint scoring. The editor configuration took 22 ms with that scoring reserved for tests. These timings exclude worker startup.

## Simulator telemetry and 3D map

The simulator shows telemetry for the current run, writes detailed logs to the HTTPS host, and renders the track and kart together. Both the projected-camera trial and fast preview use simulated data.

### Current-run chart

**Lap playback** starts with speed. The selector offers speed and steering against their targets, mean applied rear PWM against requested PWM, left and right currents, signed forward and lateral acceleration, distance to the centerline, and pose age. Pose age measures time since the capture of the latest accepted pose and is available for camera runs. The chart and map share the playback clock. Reversal requests and tracking stops are marked on the timeline.

The current run is the result installed when a simulation finishes and its trace is ready for playback. Pausing and scrubbing change the time being inspected. **Run track** and **Run from here** compute a fresh result against the simulated plant. The chart shows raw samples. The dashboard smooths forward g with a 250 ms time constant. Full-resolution raw values go into the server logs.

### Controller replay

Run `cargo run --locked -p kart-server -- replay runs/sim-server/<run-id>/session.json` for a projected or rendered camera run. Each output line contains `at_ms`, `recorded`, `computed` and `state`. The command runs offline. It recomputes commands from the original observations, so it cannot predict the trajectory a different controller would have driven.

[Schema version 1](crates/core/src/control/session.rs) stores the full course and a profile with course ID, profile ID, command delay in seconds and optional simulated recovery settings. Each projected run uses its run ID to identify its course snapshot. All events use one monotonic millisecond clock. Process equal timestamps in array order. A session starts disarmed and must explicitly arm. Versionless logs implicitly arm once at startup and preserve a null computed target when tracking is unavailable. Unsupported versions and backwards event times are errors.

| Event | Meaning |
| --- | --- |
| `arm`, `stop` | Reset and arm, or latch neutral with a reason. |
| `vision`, `pose` | Capture time in `captured` and delivery time in `at`. Use ordered pixel corners or a fitted rear-axle pose in metres and radians with optional reprojection RMS in pixels. The projected-camera archive uses fitted poses, including rejected fixes. The first control tick at or after capture plus simulated delay is the delivery time. |
| `tick` | Control time and optional recorded speed in m/s and steering angle in radians. A stopped version 1 controller emits a zero target. |
| `feedback`, `write` | Steering encoder count and hub health, or raw drive and steering references with completion time, optional request time and optional error. Unhealthy feedback or a failed write latches a fault. Simulation does not invent hardware reports. |

### Server-side run logs

The server writes each finished simulation into `runs/sim-server/<run-id>/` on the HTTPS host. Completed, stalled, time-limit, and tracking-loss traces are retained when they contain samples. The browser continues to calculate projected-camera runs locally and posts the accepted result and structured observations to a same-origin logging endpoint in the background. Server-computed previews use the same CSV writer directly. The browser sends a run ID for the cached demo only when it is used for playback. Loading scenario metadata, scrubbing, and looping playback create no additional log.

| File | Contents |
| --- | --- |
| `samples.csv` | One row per control tick plus the final plant state. Include time, course progress, actual and estimated rear-axle pose, requested speed and steering, requested and applied PWM, motor current, wheel and motor angular speed, torque, acceleration, and cross-track error. Leave command fields empty on the final state row. |
| `observations.csv` | One row per camera capture, including capture time, fitted pose when available, and whether and when that pose was accepted. |
| `session.json` | Camera controller inputs, targets and profile for offline replay. |
| `camera.json` | Pixel-driven trials only. Settings, per-frame operator inputs and view, detections, processing times and pose errors. |
| `tags.csv` | One row per detected tag per capture with its ID and ordered image-space corner coordinates. |
| `events.csv` | Recovery transitions, requested reversals, physical speed-zero crossings during reversals, tracking stop, and final outcome. Record the tick at which each event was observed. |
| `metadata.json` | Log schema version, run ID and source, actual starting pose, sampled path and editor anchors when supplied, lane width, effective speed and cornering limits, physics, seed, sample cadence, and outcome. |

Use elapsed simulation time in milliseconds to join records and encode units in CSV column names. A blank sample field represents unavailable data. The camera tables apply to projected-camera runs. The source distinguishes those runs from fast previews that use plant ground truth. Camera logging consists of structured observations and tag corners.

The browser discards superseded worker results. The server validates trace lengths, timing, physics, and camera captures before writing the files in a temporary directory. Renaming that directory publishes the completed log. Repeating a submission with the same run ID leaves the original intact. Write or submission failures appear in server diagnostics or the browser console and playback continues. The archive is ignored by Git and has no automatic retention limit.

### Fixed 3D map

An orthographic Three.js camera looks down at 20° from vertical, independently of the simulated observation camera. The floor texture includes the lane, ghost path, AprilTags and start line. The SVG overlay draws the dynamic camera footprint. The driven trail and V5 kart move over it. The SVG overlay uses the same orthographic projection for the pose reading and keyboard-accessible handles. Its inverse screen transform maps pointer movement back to the floor. The full SVG editor remains available during loading and takes over if WebGL or the asset fails. Touch and mouse edits stay in draft until **Run track**.

The [asset builder](web/build-model.mjs) finds both rear tyre centers in the [CAD export](ldraw/README.md), places the ground origin at their midpoint, batches geometry by material, simplifies the meshes and applies Meshopt compression. The trace drives rear-axle position and heading. The kart is a static mesh with no individual steering or wheel animation. The dashboard identifies the V5 visual model and the physics profile separately. Planning and clearance still use the prototype-derived demo physics or the loaded custom profile.

### Verification

On the development host, the V5 browser asset measured 251,516 bytes with 81,579 triangles and 20 material batches. Headless Chromium with SwiftShader at 1360 × 940 transferred about 614 kB of scene JavaScript and 252 kB of GLB including response overhead. During default lap playback, a typical frame used 23 WebGL draw calls. Across 120 animation frame intervals after warmup, the median was 16.7 ms and the 95th percentile was 16.8 ms. These are desktop browser frame intervals. Physical phone performance is unmeasured.

The [browser smoke test](scripts/smoke-camera-browser.mjs) checks the projected trace against the chart and CSV, a tracking stop outside coverage, a superseded worker result, mouse, keyboard and emulated touch edits, and a reversing preview. The [HTTPS smoke test](scripts/smoke-sim.py) covers raw samples, reversal timing, duplicate submissions and playback after a disk error. The writer test uses fixture outcomes to check time-limit and stall logging.
