# LEGO 72037 RC — Standalone Steering Fixture Commissioning Procedure

> **Status**: `fixture_bench_passed = false` (awaiting physical build and bench measurements).
> Build and validate this 213-piece standalone fixture using the released donor parts. Reuse its parts in the kart after testing.

## 1. Preserved Calculated Baseline (Do Not Increase Steering Travel)

| Parameter | Calculated Target | Acceptance Band |
|---|---:|---|
| Fixture part count | **213 pcs** (7 direct donor + 76 repurposed donor + 129 additional LEGO + 1× 88013) | Exact match |
| Pinion-to-rack tooth overlap (8T `10928` : 1×4 `3743`) | **+1.772 mm** (14.0 LDU brick pitch) | Positive mesh, zero tooth skip |
| Nominal equivalent steering operating range | **±25.00°** | ±24.0° to ±25.5° |
| 88013 motor operating endpoints | **±92.22°** | Within ±3.0° after zeroing |
| Expected Ackermann wheel angles at +25° right | Left (outer) **21.42°**, Right (inner) **29.88°** | Inner > outer by ~6° |
| Shaft-keyed mechanical hard-stop endpoints (`6536` vs `61332` pins) | **±97.40°** nominal / **±97.75°** FCL contact (±6.82 mm rack travel) | Positive stop `2.02` LDU before toggle lock |
| Mechanical hard-stop equivalent wheel limits | **±26.83°** | Never exceed ±27.5° |
| Estimated total wheel deadband / backlash | **~3.0°** (CAD assumption; **measure physically**) | Target <= 4.5° |

## 2. Step-by-Step Bench Commissioning Sequence

1. **Dry-run mechanical inspection (unpowered)**:
   - Unplug the 88013 motor cable and verify that the 7L pinion shaft (`44294`) rotates smoothly in both `6541` bearings with zero axial play.
   - Check that the `3743` rack is seated **right-side up** on the `3738` carrier with `3069b` upper glide tiles riding cleanly under the `6541` bearings, and that the `32065` channel guides it smoothly. Test one pivot using the illustrated A/B comparison in the manual. Check both for full seating, free rotation, pullout resistance and free travel under the rails. Neither arrangement is physically validated.
   - Gently steer the wheels left and right until the keyed red `6536` shaft stop arm contacts both lower-rail `61332` hard-stop pins symmetrically (`±97.75°`). Confirm zero binding, zero tooth skip, and free tyre spin at full lock.
2. **Neutral zeroing & polarity check**:
   - Center both front wheels dead-ahead using a straightedge along the wheel rims.
   - Connect the 88013 motor to **BuWizz 3.0 Pro PU Port 3** (front-right port) and power on the hub on the bench.
   - Command a slow **+15°** motor step (low torque limit, <= 25% duty): confirm the rack moves **left (-X)** so both front wheels steer **right (+yaw)**. If inverted, invert steering channel sign in the controller config before proceeding.
3. **Conservative initial sweep (±15° equivalent ≈ ±55° motor)**:
   - Run 5 slow cycles between `-55°` and `+55°` motor encoder counts. Listen for gear chatter and verify smooth return to dead-ahead neutral.
4. **Full operating sweep (±25° equivalent ≈ ±92.22° motor)**:
   - Step gradually from `±55°` → `±75°` → **`±92.2°` motor degrees**.
   - Measure actual left and right front wheel angles at both locks with a protractor on the workbench and record them in `fixture-commissioning-record.template.json`.
   - Confirm wheels stay clear of all frame rails, crossbars, and kingpin arms across the full sweep.
5. **Low-torque shaft-keyed hard-stop calibration check (±97.75° motor)**:
   - At low stall-detection current (<= 20% duty), slowly seek the left and right lower-rail `61332` hard-stop pins with the keyed red `6536` shaft arm.
   - Record the detected left and right stall encoder counts; verify symmetric span (`~195.5°` total) and that stall torque is reacted directly into the motor cradle BEFORE the 8T pinion, rack, or tie rods!
6. **Backlash / deadband & repeat-return test**:
   - Approach neutral (`0°`) from full left, measure residual wheel angle; approach neutral from full right, measure residual wheel angle. Record the total deadband (`|left_return - right_return|`).
   - Run 20 full-lock cycles on the bench under light fingertip tyre drag to verify zero pin walk-out, zero bush creep, and repeatable centering.

## 3. Go / No-Go Criteria Before Full Vehicle Conversion

- Zero tooth skipping at calibration stall load.
- Symmetric left/right steering within `±1.5°` after encoder zeroing.
- Measured wheel backlash/deadband acceptable (`<= 4.5°` recommended).
- No axle/bush walk-out after 20 loaded cycles.
