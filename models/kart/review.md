# LEGO 72037 RC V5 Milestone 3 — Mechanical Reconstruction & Product Refinement Review

## 1. Status, Integrity & Consistent Revision Baseline

- **Scoped CAD Gates**: `scoped_cad_checks_passed = true` | **Physical Commissioning Status**: **`build_ready = false`** (physical bench build, steering calibration under load, cable strain relief, and track driving validation remain open).
- **Source Git Revision**: `feature/prune_files@09a3b66 (09a3b662762ec2f3218d0d94a9a9602bfeb07d2c)` (`ldraw/cad/` source-tree SHA-256: `a4fcd82c90af795a75452e4ca635a2ca9fd77e2d8116ef6ffd26cfb6786f6bf2`)
- **Consistent Export**: Every MPD, `.ldr` subassembly, validation JSON, deep audit report, stock-reference audit, stage regression register, styling study, swept-envelope report, provisional procurement CSV/XML, draft conversion guide, Rust dynamics run, render, and this review were generated together from one revision and checksummed in `artifact-manifest.json`.
- **Exported CAD Placement Count**: **1,996** explicit placements across 17 editable subassemblies (zero double allocations; all **795 / 795** original Mario pieces explicitly reconciled).

### Permanent Full-Vehicle Validation Infrastructure & LDCad Shadow Provenance

- **LDCad Shadow Library**: `https://github.com/RolandMelkert/LDCadShadowLibrary.git` @ **`9b1131fb1991f8c0bfc072325e4e12f6271aba35`** (`9b1131f`, `2026-09-10 21:58:44 +0200`)
- **Install Procedure**: `scripts/setup-ldraw.sh (clones LDCadShadowLibrary into build/ldraw/shadow alongside official LDraw complete.zip)`
- **Shadow Coverage**: `156 / 241` unique parts (`64.7%`) direct shadow files + `17` verified manual geometry definitions; `85` missing direct shadow files are **never silently excluded** (stud/bore geometry extracted from LDraw primitives & manual specs).
- **Toolchain Versions**: Python `3.10.12`, `Pillow==12.3.0`, `Rtree==1.4.1`, `moderngl==5.13.0`, `numpy==2.2.6`, `python-fcl==0.7.0.11`, `rustc 1.100.1 (20ddd0171 2026-11-25)`.

### Deep Engineering Audits (Read-Only First-Principles Geometry & Connectivity Checks)

| Deep Audit Gate | Live M3 Result | Status | Artifact |
|---|---|---|---|
| Shaft bearing bore-axis & engagement | `26 / 26` passed | **PASS** | `mechanical-audit.json` |
| Positive gear & rack tooth engagement | `3 / 3` passed (`8T:3743` overlap `+1.772 mm`) | **PASS** | `mechanical-audit.json` |
| Full `N x N` BVH penetration + containment (`1,991,010` pairs) | Severe `>1.5 mm`: **`0`**, Moderate `0.4-1.5 mm`: **`0`**, Grazing `<=0.4 mm`: **`0`**, Containment: **`0`** | **PASS** | `penetration-audit.md` |
| Typed LDCad snap-connectivity & floating parts | Physical components: **`1`**, Floating parts: **`0`**, Bad pins/axles/DOFs: **`0 / 0 / 0`** | **PASS** | `connectivity-audit.md` |
| Separate Stock-Reference Contact Audit | `1,483` stock contacts audited; unresolved affecting mounting/constructibility: **`0`** | **PASS** | `stock-reference-audit.md` |

### M2 Baseline -> Stage A-E -> M3 Final Regression Closure (`unresolved-contact-register.md`)

| Stage | Pcs | Severe | Moderate | Grazing | Contain | Total Interf. | Phys Comps | Floating | Bearings | Gears |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| M2 Baseline (Unmodified Pre-M3 Archive) | 1,936 | 671 | 269 | 124 | 0 | **1064** | 22 | 14 | 24/28 | 3/4 |
| Stage A+B (Stacked Chassis, BuWizz Cradle & Dual 3:1 Rear Gearboxes) | 207 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 16/16 | 2/2 |
| Stage C Standalone Powered Steering Fixture (Option C + 45-deg Column) | 148 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 10/10 | 1/1 |
| Stage A+B+C Integrated Rolling Chassis | 343 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| Stage D+E Final (Complete V5 Milestone 3 Hybrid Vehicle) | 1,996 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |

### Preserved Product Architecture & Key Dimensions

| Parameter | V5 Target | M3 Final Export | Status |
|---|---:|---:|---|
| Wheelbase | 224.0 mm | **224.0 mm** | Preserved |
| Front track | 184.0 mm | **184.0 mm** | Preserved |
| Rear track | 208.0 mm | **208.0 mm** | Preserved |
| Equivalent steering range | ±25.0° | **±25.00°** (at motor `-92.22°` / `+92.22°`) | Exact symmetric |
| Mechanical hard stops | > ±25° | **±29.13° eq** (`±103.13°` motor; **`+4.13°`** reserve) | Validated |
| Ackermann @ +25° (L / R / err) | Approx. Ackermann | **21.42° / 29.88°** (`-0.19°` err) | Symmetric |
| Overall ground clearance | >= 10.0 mm | **10.447 mm** (`drive-left stock rear hubcap (plain CAD geometry)`) | Pass |
| Body & chassis clearance | >= 10.0 mm | **11.919 mm** (`left lower kingpin bush`) | Pass (>11.9 mm) |
| Overall bounding box (W x H x L) | — | **244.8 x 229.8 x 404.4 mm** | Verified |
| Rear gear reduction / bearing span / overhang | 3:1 / 24 mm / 16 mm | **3:1 / 24 mm / 16 mm** | Preserved |

---

## 2. P0 — Reconstructed Powered Steering & Simplified Decorative Column (`steering-fixture/`)

- **Powered Architecture**: Horizontal centerline 88013 (22169.dat, 4x genuine side pinholes at z=490/630) -> double-bearing 6541 pinion housing -> 10928 8T reinforced pinion -> right-side-up 3743 1x4 linear rack (exact 14.0 LDU LEGO Technic pitch, +1.772 mm positive radial tooth interlock, 0.000 mm Y/Z drift) -> captured 32523 slider channel with physical 32002/32123b hard stops -> dual symmetric 6M 32063 tie rods.
- **Decorative Column (Section 3)**: Simplified short 45-deg dashboard-integrated steering column (32192 angle connector pinned between flanking 6541 dashboard blocks + anti-rotation axle + short 5L 32073 axle + retained 2741 steering wheel); mechanically independent of powered steering per M3 Section 3.
- **Standalone Fixture Audit**: `standalone_fixture_passed = True` (`172` placements, `33` poses, `0.000 mm` linkage closure error & rack Z-drift, **`+1.772 mm`** positive radial tooth interlock, `0` tooth clashes, `0` neutral & `0` dynamic pose interferences, `1` physical component).
- **Shaft Coaxiality & 88013 Pinhole Seating**: **15 / 15** checks passed (`max_radial_error_mm = 0.000 mm`), including all 4 genuine 88013 side pinholes (`x=±30, y=-60, z=490/630`).

| 88013 Motor (deg) | Rack Disp (mm) | Left Wheel (deg) | Right Wheel (deg) | Equivalent (deg) | Ackermann Err (deg) | Mech. Adv. | Range |
|---:|---:|---:|---:|---:|---:|---:|---|
| -103.13 | +7.20 | -36.97 | -23.86 | -29.13 | +2.18 | 2.27x | Cal. Reserve |
| -92.22 | +6.44 | -29.88 | -21.42 | -25.00 | -0.19 | 2.95x | Operating |
| -61.88 | +4.32 | -17.51 | -14.60 | -15.93 | -0.82 | 3.64x | Operating |
| -27.50 | +1.92 | -7.17 | -6.67 | -6.91 | -0.19 | 3.94x | Operating |
| +0.00 | -0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 4.00x | Operating |
| +27.50 | -1.92 | +6.67 | +7.17 | +6.91 | -0.19 | 3.94x | Operating |
| +61.88 | -4.32 | +14.60 | +17.51 | +15.93 | -0.82 | 3.64x | Operating |
| +92.22 | -6.44 | +21.42 | +29.88 | +25.00 | -0.19 | 2.95x | Operating |
| +103.13 | -7.20 | +23.86 | +36.97 | +29.13 | +2.18 | 2.27x | Cal. Reserve |

---

## 3. 3D Front-Wheel Swept Envelopes & Front-End Styling Study (`front-styling-study.json`, `swept-envelope-analysis.json`)

- **3D Swept Clearance (Selected Hybrid)**: Operating (±25.0° eq) min distance = **`10.34 mm`** (`0` crossings); Calibration (±29.13° eq) min distance = **`8.24 mm`** (`0` crossings) — well above the `>= 2.5 mm` recommended clearance margin with **zero fenders over tyres**.
- **Selection Rationale**: Alternative A significantly improves central nose massing and closes the open gap between the red hood, 88013 cradle, and black dashboard, but leaves the forward side-pod edge abrupt. Alternative B frames the rear of the front wheel opening cleanly with contoured red/white/blue side-pod aero noses and deliberate dark-grey mechanical accents, but leaves the central nose sides sparse. The Selected Hybrid combines both without adding fenders over the tyres, achieving zero static or dynamic interferences, 1 physical component, and >6 mm clearance margin even at full +-29.13 deg calibration lock.

| Styling Variant | Total Pcs | Operating Min Clearance | Calibration (±29.13°) Min Clearance | Interferences | Phys Comps | Selected |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Alternative A - Sculpted Central Body & Raised Shoulders | 1,968 | 15.22 mm | 12.98 mm | 0 | 1 | No |
| Alternative B - Framed Open-Wheel Design | 1,971 | 10.34 mm | 8.24 mm | 0 | 1 | No |
| Selected M3 Hybrid - Sculpted Central Nose + Framed Open-Wheel Bays | 1,996 | 10.34 mm | 8.24 mm | 0 | 1 | **SELECTED** |

---

## 4. Full Vehicle Validation, Electronics, Wiring & Service Access (`validation.json`, `wiring.json`)

| Validation Gate | Measured / Checked Result | Pass |
|---|---|---|
| Standalone M3 steering fixture | `33` poses, `+1.772 mm` mesh overlap, `0` static/dynamic clashes | `True` |
| Shaft coaxiality & 88013 mounts | `15 / 15` checks, max error `0.000 mm` | `True` |
| Front-wheel swept clearance (op / cal) | `0` / `0` crossings (`10.34` / `8.24 mm` min) | `True` |
| Rear 3:1 gearboxes (61-sample sweep) | `0` left / `0` right clashes with full bodywork | `True` |
| Steering 8T:3743 synchronized rack sweep | `0` clashes across `37` samples (`+1.772 mm` overlap) | `True` |
| Wheel 360° spin sweep vs bodywork/hubcaps | `0` clashes across `[0°, 45°, 90°, 135°]` | `True` |
| Electronics vs Mario / Bodywork | `0` vs Mario / `0` vs Bodywork | `True` |
| Explicit PF/PU wiring (`>= 4.0 mm` bend) | Left PF `59.9 mm`, Right PF `87.6 mm`, Steering PU `170.0 mm` -> **`0`** route & **`0`** plug crossings | `True` |
| Power button access (Mario seated) | `0` as-assembled obstructions to external yellow `3713` vertical actuator at `(-120, -60, 260)` | `True` |
| USB-C charging access (1-module lift) | `0` obstructions after lifting unified `mario-and-seat-deck` module | `True` |
| Real FCL service-module lifts & Stage 6 installs | All 3 service lifts (`mario-and-seat-deck`, `front-hood`, `rear-engine-hatch`) & all 5 Stage 6 installs `0` hits | `True` |
| Donor reconciliation & 88013 accounting | Zero double allocations, `795/795` Mario, 88013 accounted | `True` |

---

## 5. Provisional Procurement Package & Draft Conversion Guide (Sections 18-19)

> [!IMPORTANT]
> **PROVISIONAL PROCUREMENT PACKAGE — NOT YET FROZEN FOR FINAL PURCHASE.** Generated directly from the
> zero-interference M3 CAD assembly; verify physical bench fit before placing final bulk orders.

- **Donor 72037 Reused**: **1,559 / 1,972** pieces (`1461` direct + `98` repurposed; `413` unused pieces exported in `unused-donor-parts.csv`).
- **RC Electronics (`provisional-electronics.csv`)**: 1x LEGO 72037, 1x BuWizz 3.0 Pro (`t1116c01.dat`), 2x BuWizz Drive Motors (`t1190c01.dat`) *(already ordered)*; **1x LEGO 88013 Powered Up Technic Large Motor (`22169.dat`)** *(required to source)*.
- **Additional Genuine LEGO Pieces (`433` total)**: **268** hidden mechanical pieces (`provisional-bom-mechanical.csv`, flexible color allowed, `32` BL IDs) + **165** visible cosmetic pieces (`provisional-bom-cosmetic.csv`, exact color required, `39` lots); **71** consolidated BrickLink lots exported in `bricklink-wanted-provisional.xml` (`provisional-optional-spares.csv` lists `48` recommended mechanical spares separately).
- **Draft Illustrated Conversion Guide & Step-by-Step A4 PDF**: See `72037-v5-m3-assembly.pdf` (68-page printable A4 manual covering 63 incremental steps + State-Zero disassembly + 3D part cards), `conversion-guide.md`, and `renders/conversion-stages-sheet.png`.

---

## 6. Mass Properties & Updated Rust `kart-sim` Simulation (`mass-properties.json`, `driving-comparison.json`)

- **Explicit CAD Mass Estimate** *(unmeasured)*: **`1.3457 kg`** (sensitivity band `0.8589-1.9776 kg`), CG height **`70.14 mm`**, **`47.24%`** rear load, **`49.85%`** left balance, lateral tip threshold **`1.388 g`**.
- **Updated M3 Steering Transfer**: `physics-config.json` uses the exact 21-point symmetric M3 Option C transfer (`motor_rad` across `[-98°..+98°]`, `hard_stops_motor_rad = [-1.800, +1.800] rad`, `±29.13°` mechanical stops).

| Simulated Variant (Unchanged Rust `kart-sim`) | Min Turn Radius | Track Status | Lap Time | CTE RMSE / Max | Peak Current / Motor | Peak Lat. g |
|---|---:|---|---:|---|---:|---:|
| `Bench reference shared` | 0.614 m | **stalled** | 7.82 s | 10.1 / 20.1 mm | 0.641 A | 0.020 g |
| `Track reference shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.646 A | 0.023 g |
| `Styling reference shared` | 0.480 m | **completed** | 15.48 s | 11.9 / 22.7 mm | 0.580 A | 0.023 g |
| `Integrated kart shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.668 A | 0.023 g |
| `Integrated kart open loop` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.668 A | 0.023 g |

---

## 7. Remaining Physical Validation Required Before Setting `build_ready = true`

1. **Physical Bench Build of Standalone Option C Steering Fixture**: Measure real backlash, 8T-to-3743 tooth retention under stall torque, slider friction in the `32523`/`32065` channel, and physical centering accuracy.
2. **Physical BuWizz 3.0 Pro & Cable Fit**: Confirm real PF/PU cable bend stiffness, plug strain relief, external left power-button thumb-pad feel with Mario seated, and single-module Mario seat-bucket lift for USB-C charging.
3. **Physical Rear 3:1 Gearboxes & Chassis Stiffness**: Verify dual 3:1 cages under driving/braking torque, flush `4032a`/`32123b` hubcap retention, and intact bodywork snap retention on the rolling chassis.
4. **Final Procurement Freeze & Physical Track Commissioning**: Freeze BrickLink/Pick-a-Brick BOM after bench validation passes and execute real-world calibration and driving tests.
