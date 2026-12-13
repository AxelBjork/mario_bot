# 72037 RC conversion · audit closure

**Keep the design frozen. Proceed to physical construction and commissioning.** The [accepted audit](frozen-742fa87/REPORT.md) describes Git `742fa87`. Its scripts, figures and findings are unchanged. The five corrections change 15 kart and two stand positions only. Part numbers, colours, rotations, +8 mm trail, stops, both rear reductions, body architecture and stand supports are unchanged.

## Corrected seats

References are one-based MPD lines at the audited revision. One LDU is 0.4 mm.

| Placement | Final position | Manual step |
|---|---|---|
| K1113–1116, both seat bridges and pads | Z 170, white caps remain at 180 | Kart 117–119 |
| K923–927, left pod upper stack | X +10 inward, belt at −190 | Kart 133–135 |
| K1056–1060, right pod upper stack | X −10 inward, belt at +190 | Kart 133–135 |
| K1153, right coaming slope | Z 250 | Kart 115 |
| S114–115, front stop and tile | X +10, Z 380 | Stand 14 |

## Assembly order

| Illustrated steps | Check before closing |
|---|---|
| Kart 2–7 | Thread long pin ends through the inner rails into each motor. Keep collars outside the inner rails before adding outer rails. |
| Kart 37–44, fixture 1–8 | Slide the crossbox along the open rails from the front, then insert both locks. |
| Kart 56–63, fixture 20–27 | Assemble both rods on the loose rack, lower into the channel and fit the outer pins before adding the arms. |
| Kart 65–84, fixture 29–48 | Fit motor pins and cheek pins from the mating faces before closing straps and supports. Mesh the pinion before the roof. Fit inboard stop pins on loose brackets. |
| Kart 89–102 | Preassemble all 23 hub and mount pieces. Lift from below. Connect the leads and fit the plunger to the loose bar before capping the guides. |
| Kart 146–158 | Set aside 53 pieces in five groups. Slide on the 125-piece shell and fit both locks from the open right side. Slip the four trim pieces under the motor rail before replacing the side panel. |
| Kart D4 and 175 | Support the hood and release both ball joints or follow the inclined bars before lifting. |
| Stand 3–10 | Fit the lower collars from inside the loose side bricks. Join the gussets to the spine, seat the tilted corners through the open ends and close the plinth last. |

## Parts and bench decision

The [combined allocation](../models/kart/stand/combined-inventory-reconciliation.md) uses one 1,972-piece donor, the [570-piece order](../docs/ordered-parts.xml) and four electronics. Both options include the **92-piece stand** (62 donor, 30 ordered). Reuse the temporary fixture in the kart. No shortfalls, double allocations or new purchases.

| Inner pivots | Kart donor + ordered + RC | Kart total | Left after stand, donor / ordered |
|---|---:|---:|---:|
| A · exported 32062 axles and smooth half bushes | 1,600 + 459 + 4 | 2,063 | 310 / 81 |
| B · two surplus tan 32002 pins | 1,598 + 457 + 4 | 2,059 | 312 / 83 |

**Neither pivot has physical validation.** See kart page 191 or fixture page 59. Keep two tan pins for the outer arms. A may ride high between studs. B returns two donor axles and four ordered bushes, with pin retention still unmeasured. Select at the bench only after full seating, free rotation, a gentle pull test and unrestricted travel under the rails to both stops. If neither passes, stop before power.

## Verification and limits

- [Read-only recheck](check_closure.py) compared both exports against Git and the stepped kart against all 2,063 placements. The original `studs.py` lost exactly the 29 targeted flags with no additions. The other 86 flags remain unchanged. The `fit.py` grid found zero overlap at all eight seats and in 30 nearby candidate checks. The recheck samples the corrected positions directly to avoid applying the proposed shifts twice.
- At 1 LDU intervals the hub approach met only the four intended pin bores. No sampled solid overlap on the open bumper slide, either axle approach or the five refits. Other spot checks covered the crossbox, rack, cradle and button bar. Stop insertion showed local snap contact at the two 15100 pin ends. This is a digital check of selected paths. Hand access, snap forces and the stand corner roll still require real parts.
- `motion.py`, `sweep.py` (145 poses), `interfaces.py` and `stock.py` were rerun. Match PF leads by the named port, since the historical script prints them by array index. The manuals have 191 kart, 59 fixture and 17 stand pages. All 179 indexed kart titles match. `scripts/kart test` passed 23 Python and 24 simulator tests. `cargo test --workspace --locked` passed 29 Rust tests including those 24.
- [Validator limits](frozen-742fa87/REPORT.md) remain. Stripped studs, partial socket tests and sparse installation samples can miss collisions. Coincident fasteners, axial engagement, projected tooth reach, prescribed rack drift and the supplementary transmission angle limit what a pass establishes. Plug envelopes and guide locations do not prove cable restraint. No general validator changes.

At the bench check cable slack at the actual boots (left PF 1, right PF 0, steering PU 3), button stroke and return, charging access and both steering limits. Hand-spin the wheels and check retention. The nominal drive-motor gap is **2.0 mm**. Static table-footprint estimates omit saddle rocking, sliding and motor reactions. Check support with and without Mario, then restrain the chassis for short unloaded pulses before low-speed floor trials.

Run the seating and insertion checks from the repository root with the CAD environment and LDraw library installed.

```sh
PYTHONPATH="$PWD/build/72037deps:$PWD" python3 audits/check_closure.py
```
