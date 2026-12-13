# LEGO 72037 RC — Full-Vehicle Physical Commissioning Checklist

> [!IMPORTANT]
> **`build_ready = false`** until all five commissioning gates below pass on real hardware and measurements
> are recorded in a filled copy of `commissioning-record.template.json`.

## Gate 1 — Standalone Steering Fixture Prerequisite (`steering-fixture/`)

- [ ] Construct and bench-test the standalone 213-piece steering fixture using `steering-fixture/steering-fixture-assembly.pdf` and `steering-fixture/fixture-commissioning.md`.
- [ ] Confirm `+1.772 mm` 8T:3743 engagement holds stall torque at `±97.75°` shaft-keyed hard stops (`6536` arm vs `61332` pins on `32140` L-brackets at `Z=370`) without tooth skip or linkage toggle.
- [ ] Record backlash and centering repeatability in `steering-fixture/fixture-commissioning-record.template.json`.

## Gate 2 — State-Zero Disassembly & Full-Vehicle Mechanical Build (`72037-kart-assembly.pdf`)

- [ ] Follow Chapter 0 (Stages D1–D7) to release stock fasteners FIRST and lift intact Mario, exhausts, hood, side pods, bumper/shoulders, rear engine, and seat backrest.
- [ ] Complete the numbered build steps, including preassembling the BuWizz with all forks and docks and lifting it from below. Fit the plunger before capping the guides. Fit the bumper locks with the right side open and release both hood ball joints before removal. Verify all 7 body-to-chassis interfaces (hood towball hinge, bumper dual 5L lock axles, left/right pod L-beam + 15573 jumper mounts, 4-point jumper seat pan + donor #101/#102/#1066 backrest clips, rear engine transom bridge, symmetric twin exhaust manifolds).
- [ ] Measure physical dimensions against CAD targets: wheelbase `224.0 mm`, front track `184.0 mm`, rear track `208.0 mm`, ground clearance `>= 10.4 mm`.
- [ ] Weigh the completed vehicle with Mario seated and record actual mass (CAD unmeasured estimate is in `mass-properties.json`).

## Gate 3 — Electronics, Power-Button Actuator & Cable Strain Relief (`electronics-access-spec.json`)

- [ ] With Mario seated, press the left-side yellow `3713` thumb pad: verify crisp tactile BuWizz click (~1.0–1.2 mm), clean self-return to `0.20 mm` rest gap, positive downward plunger drive via clamped dual collars, firm hard stop at `2.40 mm` on the dual stop collars, zero yaw twist on the 2-post `32140` guide, and positive upward stop on the top `32123b` retainers when inverted.
- [ ] Lift the unified `mario-and-seat-deck` as one module and insert a physical USB-C charging cable cleanly without fouling surrounding bodywork.
- [ ] Check the actual plug boots, available slack and cable restraint before replacing the seat. The closed `6536` holes do not clamp the cables. Keep the leads clear of the moving button bar and steering at both locks.
- [ ] Lift the rear wheels off the bench and test independent left/right BuWizz drive motors at low PWM (`20% -> 50% -> 100%`) for smooth 3:1 mesh without rattle or bearing binding.

## Gate 4 — Raised-Wheel Powered Steering Calibration (Never Exceed ±25° Commanded)

- [ ] Begin calibration conservatively at **±15° equivalent** before stepping outward to **±25.0° equivalent** (`±92.22°` motor).
- [ ] Confirm the keyed `6536` stop arm reaches the stationary `61332` cradle pins near `±97.75°` motor. Check gently before powering the steering.
- [ ] Spin both front wheels 360° at full left and full right lock and confirm clear visual tyre clearance to the M3.1 red/white nose fairings and side-pod leading edges (CAD minimum calibration margin: `11.79 mm`).

## Gate 5 — Low-Speed Floor Commissioning & Acceptance Sign-Off

- [ ] Perform slow straight-line runs, figure-8 turns, and emergency-stop / BLE-watchdog dropouts on a smooth floor.
- [ ] Verify flush yellow hubcaps stay seated, quick-lift Mario seat pan does not shift under braking/acceleration, and rear 3:1 gears do not skip under launch torque.
- [ ] Measure actual left/right minimum turning radii, record all results in `commissioning-record.template.json`, and only then evaluate setting `build_ready = true`.
