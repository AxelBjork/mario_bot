# LEGO 72037 RC V5 M3.1 — Prototype Release Corrections & Verification Review

## 1. Status, Integrity & Consistent Revision Baseline

- **Scoped CAD Gates**: `scoped_cad_checks_passed = true` | **Physical Commissioning Status**: **`build_ready = false`** (standalone fixture bench test, physical conversion, steering calibration under load, cable strain relief, and floor driving remain open).
- **Source Git Revision**: `feature/prune_files@bda382a (bda382a00aad1840582267981817b325a777c2b1)` (`ldraw/cad/` source-tree SHA-256: `526e3d5ea0be6d91a80d79a37fb70026d53376d2a748db0928100d209710f206` — computed once via `ldraw.cad.paths.source_tree_sha256()` and written identically to `review.md` and `artifact-manifest.json`).
- **Consistent Export**: Every editable MPD, `.ldr` subassembly, standalone steering fixture package, validation JSON, deep audit report, stock-reference audit, stage regression register, styling study, swept-envelope report, prototype procurement CSV/XML/ledger/delta, illustrated conversion & fixture PDFs, Rust dynamics run, render, and this review were generated together from one revision and checksummed in `artifact-manifest.json`.
- **Exported CAD Placement Count**: **2,058** explicit placements across 17 editable subassemblies (zero double allocations; all **795 / 795** original Mario pieces explicitly reconciled).

### Permanent Full-Vehicle Validation Infrastructure & LDCad Shadow Provenance

- **LDCad Shadow Library**: `https://github.com/RolandMelkert/LDCadShadowLibrary.git` @ **`9b1131fb1991f8c0bfc072325e4e12f6271aba35`** (`9b1131f`, `2026-09-10 21:58:44 +0200`)
- **Install Procedure**: `scripts/setup-ldraw.sh (clones LDCadShadowLibrary into build/ldraw/shadow alongside official LDraw complete.zip)`
- **Shadow Coverage**: `157 / 242` unique parts (`64.9%`) direct shadow files + `25` verified manual geometry definitions; `85` missing direct shadow files are **never silently excluded**.
- **Toolchain Versions**: Python `3.10.12`, `Pillow==12.3.0`, `Rtree==1.4.1`, `moderngl==5.13.0`, `numpy==2.2.6`, `python-fcl==0.7.0.11`, `rustc 1.100.1 (20ddd0171 2026-11-25)`.

### Deep Engineering Audits (Read-Only First-Principles Geometry & Connectivity Checks)

| Deep Audit Gate | Live M3.1 Result | Status | Artifact |
|---|---|---|---|
| Shaft bearing bore-axis & engagement | `26 / 26` passed | **PASS** | `mechanical-audit.json` |
| Positive gear & rack tooth engagement | `3 / 3` passed (`8T:3743` overlap `+1.772 mm`) | **PASS** | `mechanical-audit.json` |
| Full `N x N` BVH penetration + containment (`2,116,653` pairs) | Severe `>1.5 mm`: **`0`**, Moderate `0.4-1.5 mm`: **`0`**, Grazing `<=0.4 mm`: **`0`**, Containment: **`0`** | **PASS** | `penetration-audit.md` |
| Verified LEGO snap connectivity (Cat A / B / C / D) | Main snap comp: **`1,747 / 2,058`** (`46` comps); **Cat D new defects: `0`**; **Cat C body interfaces: `7/7`**; Phys comps: **`1`**, Floating: **`0`** | **PASS** | `connectivity-audit.md` |
| Stock-reference DBIX defect audit | `1,451` stock contacts audited; `116` non-Mario DBIX source defects documented -> **`8`** invalidate new mounts/removal paths | **PASS (Conditional)** | `stock-reference-audit.md` |

### Connectivity Classification (Categories A / B / C / D — Physical Contact != Verified LEGO Snap)

- **Category A (Original intact assemblies verified by official 72037 instructions)**: `24` findings (mostly internal Mario figure sub-clusters retained untouched).
- **Category B (Imported DBIX CAD reconstruction / snap-metadata limitations)**: `47` findings (explicitly documented, never counted as resolved snaps).
- **Category C (Modified original body-to-chassis interfaces)**: **`7/7` VERIFIED** with real typed LEGO snap edges (bumper dual 5L axles, hood 22484/14418 towball hinge, left/right pod 32140 L-beam + 15573 jumper bridges, seat spine tie, rear engine transom bridge, twin exhaust manifolds).
- **Category D (Newly constructed parts lacking valid physical connection)**: **`0`** (`category_d_resolved = True`; unattached M3 bumper wing tips removed and all M3.1 fairings/cowl/shrouds/valance positively stud-locked).

| Body-to-Chassis Interface (Category C) | Verified Snap Edges | Stock in Main Snap | New Parts in Main Snap | Verified |
| --- | ---: | :---: | :---: | :---: |
| `front-bumper-shoulders` (Pinned/axled front bumper carrier & 6541 nose cheek cradles) | 8 | 146/178 | 37/37 | **YES** |
| `front-hood` (Original stock 22484/14418/35480 towball hinge (removable service module)) | 4 | 75/107 | 1/1 | **YES** |
| `left-pod` (15573 jumper stud bridges on pod side rail + 6541 rear cage bricks) | 6 | 84/100 | 29/29 | **YES** |
| `right-pod` (15573 jumper stud bridges on pod side rail + 6541 rear cage bricks) | 6 | 84/100 | 29/29 | **YES** |
| `cockpit` (89678 seat & footwell pedestals + interlocked dashboard-to-cowl walls) | 13 | 23/43 | 61/61 | **YES** |
| `rear-engine` (89678 engine center mount + rear transom valance & upper rail pins) | 12 | 102/106 | 33/33 | **YES** |
| `exhaust-assemblies` (Stock cross-axle manifolds plugged into rear engine housing) | 2 | 5/29 | 0/0 | **YES** |

### Inherited Stock-Reference Defect Scope Statement (`stock-reference-audit.md`)

> Genuine new mechanical interference is 0 across all tiers (>1.5 mm, 0.4-1.5 mm, <=0.4 mm grazing, and containment), and 8 of 116 inherited non-Mario DBIX source reconstruction defects invalidate new RC mounting interfaces or service-module removal paths. However, inherited DBIX source offsets remain inside unmodified stock 72037 exterior shells (e.g. Studio-vs-LDraw 3573/42918/79491/2436b offsets); full-vehicle digital constructibility is therefore NOT claimed unconditionally and requires physical prototype verification.

### M2 Baseline -> Stage A-C -> M3 -> M3.1 Regression Closure (`unresolved-contact-register.md`)

| Stage | Pcs | Severe | Moderate | Grazing | Contain | Total Interf. | Phys Comps | Floating | Bearings | Gears |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| M2 Baseline (Unmodified Pre-M3 Archive) | 1,936 | 671 | 269 | 124 | 0 | **1064** | 22 | 14 | 24/28 | 3/4 |
| Stage A+B (Stacked Chassis, BuWizz Cradle & Dual 3:1 Rear Gearboxes) | 207 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 16/16 | 2/2 |
| Stage C Standalone Powered Steering Fixture (Option C + 45-deg Column) | 148 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 10/10 | 1/1 |
| Stage A+B+C Integrated Rolling Chassis | 343 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3 Integrated Vehicle (Prior to M3.1 Prototype Release Corrections) | 1,996 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3.1 Prototype Release (Complete Verified Vehicle) | 2,058 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |

### Preserved Product Architecture & Key Dimensions

| Parameter | V5 Target | M3.1 Prototype Release | Status |
|---|---:|---:|---|
| Wheelbase | 224.0 mm | **224.0 mm** | Preserved |
| Front track | 184.0 mm | **184.0 mm** | Preserved |
| Rear track | 208.0 mm | **208.0 mm** | Preserved |
| Equivalent steering range | ±25.0° | **±25.00°** (at motor `-92.22°` / `+92.22°`) | Exact symmetric |
| Mechanical hard stops | > ±25° | **±26.83° eq** (`±97.40°` motor; **`+1.83°`** reserve) | Preserved |
| Ackermann @ +25° (L / R / err) | Approx. Ackermann | **21.42° / 29.88°** (`-0.19°` err) | Preserved |
| Overall ground clearance | >= 10.0 mm | **10.448 mm** (`drive-left stock rear hubcap (plain CAD geometry)`) | Pass |
| Body & chassis clearance | >= 10.0 mm | **11.753 mm** (`rack guide rear bot retainer -1`) | Pass (>11.9 mm) |
| Overall bounding box (W x H x L) | — | **248.0 x 233.7 x 404.4 mm** | Verified |
| Rear gear reduction / bearing span / overhang | 3:1 / 24 mm / 16 mm | **3:1 / 24 mm / 16 mm** | Preserved |

---

## 2. Standalone Powered Steering Fixture Release Package (`steering-fixture/`)

- **Powered Architecture (Preserved Unchanged)**: Horizontal centerline 88013 (22169.dat, 4x genuine side pinholes at z=490/630) -> double-bearing 6541 pinion housing -> 10928 8T reinforced pinion -> right-side-up 3743 1x4 linear rack (exact 14.0 LDU LEGO Technic pitch, +1.772 mm positive radial tooth interlock, 0.000 mm Y/Z drift) -> captured 32523 slider channel with physical 32002/32123b hard stops -> dual symmetric 6M 32063 tie rods.
- **Decorative Column (Section 6)**: Simplified short 45-deg dashboard-integrated steering column (32192 angle connector pinned between flanking 6541 dashboard blocks + anti-rotation axle + short 5L 32073 axle + retained 2741 steering wheel); mechanically independent of powered steering per M3 Section 3.
- **Standalone Digital Audit**: `standalone_fixture_passed = True` (`196` placements, `33` poses, `0.000 mm` linkage closure error & rack Z-drift, **`+1.772 mm`** positive radial tooth interlock, `0` tooth clashes, `0` neutral & `0` dynamic pose interferences, `1` physical component).
- **Shaft Coaxiality & 88013 Pinhole Seating**: **16 / 16** checks passed (`max_radial_error_mm = 0.000 mm`).
- **Standalone Fixture Deliverables (`steering-fixture/`)**: Editable `steering-fixture.mpd` (**196** pcs: `7` direct + `65` repurposed donor + **`123`** additional LEGO pieces across `29` lots + `1`× `88013`), `fixture-bom.csv`, `fixture-donor-allocation.csv`, `fixture-electronics.csv`, `fixture-bricklink-wanted.xml`, 16-page illustrated A4 manual `steering-fixture-assembly.pdf`, `fixture-commissioning.md`, and `fixture-commissioning-record.template.json` (`fixture_bench_passed = false`).

| 88013 Motor (deg) | Rack Disp (mm) | Left Wheel (deg) | Right Wheel (deg) | Equivalent (deg) | Ackermann Err (deg) | Mech. Adv. | Range |
|---:|---:|---:|---:|---:|---:|---:|---|
| -97.40 | +6.80 | -32.84 | -22.58 | -26.83 | +0.56 | 2.70x | Cal. Reserve |
| -92.22 | +6.44 | -29.88 | -21.42 | -25.00 | -0.19 | 2.95x | Operating |
| -58.44 | +4.08 | -16.37 | -13.82 | -14.99 | -0.76 | 3.69x | Operating |
| -32.47 | +2.27 | -8.55 | -7.83 | -8.18 | -0.27 | 3.91x | Operating |
| +0.00 | -0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 4.00x | Operating |
| +32.47 | -2.27 | +7.83 | +8.55 | +8.18 | -0.27 | 3.91x | Operating |
| +58.44 | -4.08 | +13.82 | +16.37 | +14.99 | -0.76 | 3.69x | Operating |
| +92.22 | -6.44 | +21.42 | +29.88 | +25.00 | -0.19 | 2.95x | Operating |
| +97.40 | -6.80 | +22.58 | +32.84 | +26.83 | +0.56 | 2.70x | Cal. Reserve |

---

## 3. Localized Front-Bodywork, Dashboard, Rear & Mario Cap Refinements (Sections 5–7)

- **3D Swept Clearance (M3.1 Refined Hybrid)**: Operating (±25.0° eq) min distance = **`10.16 mm`** (`0` crossings); Calibration (±26.83° eq) min distance = **`9.23 mm`** (`0` crossings) — well above the `>= 2.5 mm` recommended clearance margin with **open wheels and zero fenders over tyres**.
- **Matched M3-vs-M3.1 Visual Comparison**: See `renders/compare-front-refinement.png` (continuous brick-locked 8-stud red inner nose fairings, monolithic 4×6 white shoulders, vertical red hood-to-dashboard cowl ramp, integrated black dashboard binnacle, full-height pod leading noses, grounded rear engine shrouds, flush even-X rear valance, and corrected Studio-vs-LDraw `3573`/`11153` Mario cap dome geometry).
- **Front Styling Study (`front-styling-study.json`)**: Alternative A significantly improves central nose massing and closes the open gap between the red hood, 88013 cradle, and black dashboard, but leaves the forward side-pod edge abrupt. Alternative B frames the rear of the front wheel opening cleanly with contoured red/white/blue side-pod aero noses and deliberate dark-grey mechanical accents, but leaves the central nose sides sparse. The Selected Hybrid combines both without adding fenders over the tyres, achieving zero static or dynamic interferences, 1 physical component, and >6 mm clearance margin even at full +-29.13 deg calibration lock.

| Styling Variant | Total Pcs | Operating Min Clearance | Calibration (±26.83°) Min Clearance | Interferences | Phys Comps | Selected |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Alternative A - Sculpted Central Body & Raised Shoulders | 2,030 | 15.22 mm | 14.75 mm | 0 | 1 | No |
| Alternative B - Framed Open-Wheel Design | 2,021 | 10.16 mm | 9.23 mm | 0 | 1 | No |
| Selected M3 Hybrid - Sculpted Central Nose + Framed Open-Wheel Bays | 2,058 | 10.16 mm | 9.23 mm | 0 | 1 | **SELECTED** |

---

## 4. Electronics Access, Power-Button Actuator & Full-Vehicle Validation (Sections 8–9)

- **External Power-Button Actuator (`electronics-access-spec.json`)**: 2-post parallel-guided `32063` 6L thin push-bridge on dual stationary `3705` 4L posts mounted in dual-pinned `32140` L-beam (`+3.88 mm` laterally clear of USB-C) — **`0.20 mm`** nominal rest clearance above BuWizz silicone dome, positively clamped dual-collar plunger drive, **`2.40 mm`** chassis-grounded downward hard stop (protecting PCB), **`1.20 mm`** upward retention stop, and elastomeric BuWizz switch return. Actual actuation force and cable flexibility remain physical commissioning tests.

| Validation Gate | Measured / Checked Result | Pass |
|---|---|---|
| Standalone steering fixture (196 pcs) | `33` poses, `+1.772 mm` mesh overlap, shaft hard stop `±97.75°` (`2.02` LDU before toggle), `0` static/dynamic clashes | `True` |
| Shaft coaxiality & 88013 mounts | `16 / 16` checks, max error `0.000 mm` | `True` |
| Front-wheel swept clearance (op / cal) | `0` / `0` crossings (`10.16` / `9.23 mm` min) | `True` |
| Rear 3:1 gearboxes (61-sample sweep) | `0` left / `0` right clashes with full bodywork | `True` |
| Steering 8T:3743 synchronized rack sweep | `0` clashes across `37` samples (`+1.772 mm` overlap) | `True` |
| Wheel 360° spin sweep vs bodywork/hubcaps | `0` clashes across `[0°, 45°, 90°, 135°]` | `True` |
| Electronics vs Mario / Bodywork | `0` vs Mario / `0` vs Bodywork | `True` |
| Explicit PF/PU wiring (`>= 4.0 mm` bend) | Left PF `59.9 mm`, Right PF `87.6 mm`, Steering PU `205.2 mm` -> **`0`** route & **`0`** plug crossings | `True` |
| Power button access (Mario seated) | `0` as-assembled obstructions to external yellow `3713` pad at `(-120, -66, 260)` (`2.40 mm` hard stop) | `True` |
| USB-C charging access (1-module lift) | `0` obstructions after lifting unified `mario-and-seat-deck` module | `True` |
| State-Zero fastener release, Stage 6 installs & service lifts | All 7 shell extractions `clear_after_fastener_release` (`0` post-release hits; Mario arm-tilt noted honestly), all 5 Stage 6 installs & all 3 service lifts `0` hits | `True` |
| Donor reconciliation & 88013 accounting | Zero double allocations, `795/795` Mario, 88013 accounted | `True` |

---

## 5. Prototype Procurement Package, M3-to-M3.1 Delta & Conversion Instructions (Sections 8 & 10)

> [!IMPORTANT]
> **READY FOR PROTOTYPE PROCUREMENT (`build_ready = false` until physical commissioning passes).**
> Start by sourcing and testing the standalone steering fixture (`steering-fixture/fixture-bricklink-wanted.xml`),
> or procure the full reconciled prototype package (`bricklink-wanted-provisional.xml`) directly.

- **Donor 72037 Reused**: **1,582 / 1,972** pieces (`1470` direct + `112` repurposed; `390` unused pieces in `unused-donor-parts.csv`; full placement-level ledger in `donor-allocation-ledger.csv`).
- **RC Electronics (`provisional-electronics.csv`)**: 1× LEGO 72037, 1× BuWizz 3.0 Pro (`t1116c01.dat`), 2× BuWizz Drive Motors (`t1190c01.dat`) *(already ordered)*; **1× LEGO 88013 Powered Up Technic Large Motor (`22169.dat`)** *(required to source)*.
- **Full Additional Genuine LEGO BOM (`472` total in `provisional-bom-all.csv`)**: **294** hidden mechanical pieces (`provisional-bom-mechanical.csv`, flexible color, `33` BL IDs) + **178** visible cosmetic pieces (`provisional-bom-cosmetic.csv`, exact color, `42` lots); **75** consolidated BrickLink lots in `bricklink-wanted-provisional.xml` (`provisional-optional-spares.csv` lists `54` recommended spares separately).
- **M3-to-M3.1 Procurement Delta (`procurement-delta.csv`, `procurement-delta.json`)**: Total placements `+62`, donor reuse `+23`, additional LEGO net **`+39`** (`+26` mechanical, `+13` cosmetic; `+119` gross added / `-80` gross removed across `63` changed lots).
- **Illustrated A4 manuals**. `72037-kart-assembly.pdf` (128 pages, 117 numbered build steps) covers stock disassembly and the full build. The standalone steering fixture has its own guide at `steering-fixture/steering-fixture-assembly.pdf`.

---

## 6. Mass Properties & Updated Rust `kart-sim` Simulation (`mass-properties.json`, `driving-comparison.json`)

- **Explicit CAD Mass Estimate** *(unmeasured)*: **`1.3653 kg`** (sensitivity band `0.8696-2.0089 kg`), CG height **`70.84 mm`**, **`46.31%`** rear load, **`49.85%`** left balance, lateral tip threshold **`1.373 g`**.
- **Steering Transfer**: `physics-config.json` uses the exact 21-point symmetric Option C transfer (`hard_stops_motor_rad = [-1.700, +1.700] rad`, `±26.83°` shaft-keyed mechanical stops).

| Simulated Variant (Unchanged Rust `kart-sim`) | Min Turn Radius | Track Status | Lap Time | CTE RMSE / Max | Peak Current / Motor | Peak Lat. g |
|---|---:|---|---:|---|---:|---:|
| `Bench reference shared` | 0.614 m | **completed** | 21.92 s | 81.7 / 179.1 mm | 0.713 A | 0.033 g |
| `Track reference shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.646 A | 0.023 g |
| `Styling reference shared` | 0.480 m | **completed** | 15.48 s | 11.9 / 22.7 mm | 0.580 A | 0.023 g |
| `Integrated kart shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.674 A | 0.023 g |
| `Integrated kart open loop` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.674 A | 0.023 g |

---

## 7. Physical Commissioning Gate Before Setting `build_ready = true` (`commissioning-checklist.md`)

1. **Gate 1 — Standalone Steering Fixture (`steering-fixture/fixture-commissioning.md`)**: Build the 196-pc fixture first, verify `±25.0°` steering, `±97.75°` shaft-keyed hard-stop stall retention without tooth skip, backlash deadband, and 20-cycle pin retention.
2. **Gate 2 — State-Zero Conversion & Full Vehicle Build (`72037-kart-assembly.pdf`)**. Follow Chapter 0 and the numbered build steps. Verify all 7 body-to-chassis interfaces, then measure wheelbase, track, ground clearance, and mass.
3. **Gate 3 — Power Actuator, USB-C & Cable Flexibility (`electronics-access-spec.json`)**: Verify real thumb-pad actuation force, tactile click, clean elastomeric return, `2.40 mm` over-travel stop, inverted retainer, single-module USB-C access, and PF/PU cable strain relief.
4. **Gate 4 & 5 — Raised-Wheel Calibration & Floor Driving (`commissioning-record.template.json`)**: Calibrate conservatively (`±15° -> ±25.0°`), verify 360° tyre clearance at lock, run low-speed floor tests & BLE watchdog checks, and record measured results before marking `build_ready = true`.
