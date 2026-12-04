# LEGO 72037 RC V5 M3.1 — Prototype Release Corrections & Verification Review

## 1. Status, Integrity & Consistent Revision Baseline

- **Scoped CAD Gates**: `scoped_cad_checks_passed = true` | **Physical Commissioning Status**: **`build_ready = false`** (standalone fixture bench test, physical conversion, steering calibration under load, cable strain relief, and floor driving remain open).
- **Source Git Revision**: `feature/prune_files@eed3675 (eed36759a0d5c2b9a9648ee47dd8699b88a4e680)` (`ldraw/cad/` source-tree SHA-256: `b9309a2a44ae37c6e861d35d3dc69577f873b6d9be91de620024743fbed81666` — computed once via `ldraw.cad.paths.source_tree_sha256()` and written identically to `review.md` and `artifact-manifest.json`).
- **Consistent Export**: Every editable MPD, `.ldr` subassembly, standalone steering fixture package, validation JSON, deep audit report, stock-reference audit, stage regression register, styling study, swept-envelope report, prototype procurement CSV/XML/ledger/delta, illustrated conversion & fixture PDFs, Rust dynamics run, render, and this review were generated together from one revision and checksummed in `artifact-manifest.json`.
- **Exported CAD Placement Count**: **2,014** explicit placements across 17 editable subassemblies (zero double allocations; all **795 / 795** original Mario pieces explicitly reconciled).
- **Clean-Extraction Reproducibility Test (`reproducibility-verification.json`)**: **`PASSED`** — extracted review archive into clean directory `/tmp/m31-repro-check/source`, regenerated CAD + audits + procurement from bundled `source/`, verified identical `2014` placements, `0` interferences, `Cat D = 0`, and exact SHA-256 match (`True`).

### Permanent Full-Vehicle Validation Infrastructure & LDCad Shadow Provenance

- **LDCad Shadow Library**: `https://github.com/RolandMelkert/LDCadShadowLibrary.git` @ **`9b1131fb1991f8c0bfc072325e4e12f6271aba35`** (`9b1131f`, `2026-09-10 21:58:44 +0200`)
- **Install Procedure**: `scripts/setup-ldraw.sh (clones LDCadShadowLibrary into build/ldraw/shadow alongside official LDraw complete.zip)`
- **Shadow Coverage**: `156 / 242` unique parts (`64.5%`) direct shadow files + `22` verified manual geometry definitions; `86` missing direct shadow files are **never silently excluded**.
- **Toolchain Versions**: Python `3.10.12`, `Pillow==12.3.0`, `Rtree==1.4.1`, `moderngl==5.13.0`, `numpy==2.2.6`, `python-fcl==0.7.0.11`, `rustc 1.100.1 (20ddd0171 2026-11-25)`.

### Deep Engineering Audits (Read-Only First-Principles Geometry & Connectivity Checks)

| Deep Audit Gate | Live M3.1 Result | Status | Artifact |
|---|---|---|---|
| Shaft bearing bore-axis & engagement | `26 / 26` passed | **PASS** | `mechanical-audit.json` |
| Positive gear & rack tooth engagement | `3 / 3` passed (`8T:3743` overlap `+1.772 mm`) | **PASS** | `mechanical-audit.json` |
| Full `N x N` BVH penetration + containment (`2,027,091` pairs) | Severe `>1.5 mm`: **`0`**, Moderate `0.4-1.5 mm`: **`0`**, Grazing `<=0.4 mm`: **`0`**, Containment: **`0`** | **PASS** | `penetration-audit.md` |
| Verified LEGO snap connectivity (Cat A / B / C / D) | Main snap comp: **`1,744 / 2,014`** (`36` comps); **Cat D new defects: `0`**; **Cat C body interfaces: `7/7`**; Phys comps: **`1`**, Floating: **`0`** | **PASS** | `connectivity-audit.md` |
| Stock-reference DBIX defect audit | `1,441` stock contacts audited; `55` non-Mario DBIX source defects documented -> **`0`** invalidate new mounts/removal paths | **PASS (Conditional)** | `stock-reference-audit.md` |

### Connectivity Classification (Categories A / B / C / D — Physical Contact != Verified LEGO Snap)

- **Category A (Original intact assemblies verified by official 72037 instructions)**: `21` findings (mostly internal Mario figure sub-clusters retained untouched).
- **Category B (Imported DBIX CAD reconstruction / snap-metadata limitations)**: `40` findings (explicitly documented, never counted as resolved snaps).
- **Category C (Modified original body-to-chassis interfaces)**: **`7/7` VERIFIED** with real typed LEGO snap edges (bumper dual 5L axles, hood 22484/14418 towball hinge, left/right pod 32140 L-beam + 15573 jumper bridges, seat spine tie, rear engine transom bridge, twin exhaust manifolds).
- **Category D (Newly constructed parts lacking valid physical connection)**: **`0`** (`category_d_resolved = True`; unattached M3 bumper wing tips removed and all M3.1 fairings/cowl/shrouds/valance positively stud-locked).

| Body-to-Chassis Interface (Category C) | Verified Snap Edges | Stock in Main Snap | New Parts in Main Snap | Verified |
| --- | ---: | :---: | :---: | :---: |
| `front-bumper-shoulders` (Pinned/axled front bumper carrier & 6541 nose cheek cradles) | 8 | 176/178 | 37/37 | **YES** |
| `front-hood` (Original stock 22484/14418/35480 towball hinge (removable service module)) | 4 | 76/107 | 1/1 | **YES** |
| `left-pod` (15573 jumper stud bridges on pod side rail + 6541 rear cage bricks) | 6 | 84/100 | 29/29 | **YES** |
| `right-pod` (15573 jumper stud bridges on pod side rail + 6541 rear cage bricks) | 6 | 84/100 | 29/29 | **YES** |
| `cockpit` (89678 seat & footwell pedestals + interlocked dashboard-to-cowl walls) | 8 | 2/40 | 55/55 | **YES** |
| `rear-engine` (89678 engine center mount + rear transom valance & upper rail pins) | 12 | 102/106 | 33/33 | **YES** |
| `exhaust-assemblies` (Stock cross-axle manifolds plugged into rear engine housing) | 2 | 29/29 | 1/1 | **YES** |

### Inherited Stock-Reference Defect Scope Statement (`stock-reference-audit.md`)

> Genuine new mechanical interference is 0 across all tiers (>1.5 mm, 0.4-1.5 mm, <=0.4 mm grazing, and containment), and 0 of 55 inherited non-Mario DBIX source reconstruction defects invalidate new RC mounting interfaces or service-module removal paths. However, inherited DBIX source offsets remain inside unmodified stock 72037 exterior shells (e.g. Studio-vs-LDraw 3573/42918/79491/2436b offsets); full-vehicle digital constructibility is therefore NOT claimed unconditionally and requires physical prototype verification.

### M2 Baseline -> Stage A-C -> M3 -> M3.1 Regression Closure (`unresolved-contact-register.md`)

| Stage | Pcs | Severe | Moderate | Grazing | Contain | Total Interf. | Phys Comps | Floating | Bearings | Gears |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| M2 Baseline (Unmodified Pre-M3 Archive) | 1,936 | 671 | 269 | 124 | 0 | **1064** | 22 | 14 | 24/28 | 3/4 |
| Stage A+B (Stacked Chassis, BuWizz Cradle & Dual 3:1 Rear Gearboxes) | 207 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 16/16 | 2/2 |
| Stage C Standalone Powered Steering Fixture (Option C + 45-deg Column) | 148 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 10/10 | 1/1 |
| Stage A+B+C Integrated Rolling Chassis | 343 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3 Integrated Vehicle (Prior to M3.1 Prototype Release Corrections) | 1,996 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3.1 Prototype Release (Complete Verified Vehicle) | 2,014 | 0 | 0 | 0 | 0 | **0** | 1 | 0 | 26/26 | 3/3 |

### Preserved Product Architecture & Key Dimensions

| Parameter | V5 Target | M3.1 Prototype Release | Status |
|---|---:|---:|---|
| Wheelbase | 224.0 mm | **224.0 mm** | Preserved |
| Front track | 184.0 mm | **184.0 mm** | Preserved |
| Rear track | 208.0 mm | **208.0 mm** | Preserved |
| Equivalent steering range | ±25.0° | **±25.00°** (at motor `-92.22°` / `+92.22°`) | Exact symmetric |
| Mechanical hard stops | > ±25° | **±29.13° eq** (`±103.13°` motor; **`+4.13°`** reserve) | Preserved |
| Ackermann @ +25° (L / R / err) | Approx. Ackermann | **21.42° / 29.88°** (`-0.19°` err) | Preserved |
| Overall ground clearance | >= 10.0 mm | **10.447 mm** (`drive-left stock rear hubcap (plain CAD geometry)`) | Pass |
| Body & chassis clearance | >= 10.0 mm | **11.919 mm** (`left lower kingpin bush`) | Pass (>11.9 mm) |
| Overall bounding box (W x H x L) | — | **244.8 x 230.5 x 404.4 mm** | Verified |
| Rear gear reduction / bearing span / overhang | 3:1 / 24 mm / 16 mm | **3:1 / 24 mm / 16 mm** | Preserved |

---

## 2. Standalone Powered Steering Fixture Release Package (`steering-fixture/`)

- **Powered Architecture (Preserved Unchanged)**: Horizontal centerline 88013 (22169.dat, 4x genuine side pinholes at z=490/630) -> double-bearing 6541 pinion housing -> 10928 8T reinforced pinion -> right-side-up 3743 1x4 linear rack (exact 14.0 LDU LEGO Technic pitch, +1.772 mm positive radial tooth interlock, 0.000 mm Y/Z drift) -> captured 32523 slider channel with physical 32002/32123b hard stops -> dual symmetric 6M 32063 tie rods.
- **Decorative Column (Section 6)**: Simplified short 45-deg dashboard-integrated steering column (32192 angle connector pinned between flanking 6541 dashboard blocks + anti-rotation axle + short 5L 32073 axle + retained 2741 steering wheel); mechanically independent of powered steering per M3 Section 3.
- **Standalone Digital Audit**: `standalone_fixture_passed = True` (`172` placements, `33` poses, `0.000 mm` linkage closure error & rack Z-drift, **`+1.772 mm`** positive radial tooth interlock, `0` tooth clashes, `0` neutral & `0` dynamic pose interferences, `1` physical component).
- **Shaft Coaxiality & 88013 Pinhole Seating**: **15 / 15** checks passed (`max_radial_error_mm = 0.000 mm`).
- **Standalone Fixture Deliverables (`steering-fixture/`)**: Editable `steering-fixture.mpd` (**172** pcs: `7` direct + `56` repurposed donor + **`108`** additional LEGO pieces across `30` lots + `1`× `88013`), `fixture-bom.csv`, `fixture-donor-allocation.csv`, `fixture-electronics.csv`, `fixture-bricklink-wanted.xml`, 16-page illustrated A4 manual `steering-fixture-assembly.pdf`, `fixture-commissioning.md`, and `fixture-commissioning-record.template.json` (`fixture_bench_passed = false`).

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

## 3. Localized Front-Bodywork, Dashboard, Rear & Mario Cap Refinements (Sections 5–7)

- **3D Swept Clearance (M3.1 Refined Hybrid)**: Operating (±25.0° eq) min distance = **`10.16 mm`** (`0` crossings); Calibration (±29.13° eq) min distance = **`8.05 mm`** (`0` crossings) — well above the `>= 2.5 mm` recommended clearance margin with **open wheels and zero fenders over tyres**.
- **Matched M3-vs-M3.1 Visual Comparison**: See `renders/compare-front-refinement.png` (continuous brick-locked 8-stud red inner nose fairings, monolithic 4×6 white shoulders, vertical red hood-to-dashboard cowl ramp, integrated black dashboard binnacle, full-height pod leading noses, grounded rear engine shrouds, flush even-X rear valance, and corrected Studio-vs-LDraw `3573`/`11153` Mario cap dome geometry).
- **Front Styling Study (`front-styling-study.json`)**: Alternative A significantly improves central nose massing and closes the open gap between the red hood, 88013 cradle, and black dashboard, but leaves the forward side-pod edge abrupt. Alternative B frames the rear of the front wheel opening cleanly with contoured red/white/blue side-pod aero noses and deliberate dark-grey mechanical accents, but leaves the central nose sides sparse. The Selected Hybrid combines both without adding fenders over the tyres, achieving zero static or dynamic interferences, 1 physical component, and >6 mm clearance margin even at full +-29.13 deg calibration lock.

| Styling Variant | Total Pcs | Operating Min Clearance | Calibration (±29.13°) Min Clearance | Interferences | Phys Comps | Selected |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Alternative A - Sculpted Central Body & Raised Shoulders | 1,990 | 15.22 mm | 12.98 mm | 0 | 1 | No |
| Alternative B - Framed Open-Wheel Design | 1,977 | 10.16 mm | 8.05 mm | 0 | 1 | No |
| Selected M3 Hybrid - Sculpted Central Nose + Framed Open-Wheel Bays | 2,014 | 10.16 mm | 8.05 mm | 0 | 1 | **SELECTED** |

---

## 4. Electronics Access, Power-Button Actuator & Full-Vehicle Validation (Sections 8–9)

- **External Power-Button Actuator (`electronics-access-spec.json`)**: Guided vertical-sliding `32524` bridge on stationary `3705` 4L post keyed in `60483` rail mount — **`0.20 mm`** nominal rest clearance above BuWizz silicone dome, **`2.40 mm`** positive downward hard over-travel stop (`32524` on `60483` face protecting PCB), **`1.20 mm`** positive upward retention stop (`32123b` top collar), and elastomeric BuWizz tactile switch return. Actual actuation force and cable flexibility remain physical commissioning tests.

| Validation Gate | Measured / Checked Result | Pass |
|---|---|---|
| Standalone steering fixture (172 pcs) | `33` poses, `+1.772 mm` mesh overlap, `0` static/dynamic clashes | `True` |
| Shaft coaxiality & 88013 mounts | `15 / 15` checks, max error `0.000 mm` | `True` |
| Front-wheel swept clearance (op / cal) | `0` / `0` crossings (`10.16` / `8.05 mm` min) | `True` |
| Rear 3:1 gearboxes (61-sample sweep) | `0` left / `0` right clashes with full bodywork | `True` |
| Steering 8T:3743 synchronized rack sweep | `0` clashes across `37` samples (`+1.772 mm` overlap) | `True` |
| Wheel 360° spin sweep vs bodywork/hubcaps | `0` clashes across `[0°, 45°, 90°, 135°]` | `True` |
| Electronics vs Mario / Bodywork | `0` vs Mario / `0` vs Bodywork | `True` |
| Explicit PF/PU wiring (`>= 4.0 mm` bend) | Left PF `59.9 mm`, Right PF `87.6 mm`, Steering PU `170.0 mm` -> **`0`** route & **`0`** plug crossings | `True` |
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

- **Donor 72037 Reused**: **1,570 / 1,972** pieces (`1467` direct + `103` repurposed; `402` unused pieces in `unused-donor-parts.csv`; full placement-level ledger in `donor-allocation-ledger.csv`).
- **RC Electronics (`provisional-electronics.csv`)**: 1× LEGO 72037, 1× BuWizz 3.0 Pro (`t1116c01.dat`), 2× BuWizz Drive Motors (`t1190c01.dat`) *(already ordered)*; **1× LEGO 88013 Powered Up Technic Large Motor (`22169.dat`)** *(required to source)*.
- **Full Additional Genuine LEGO BOM (`440` total in `provisional-bom-all.csv`)**: **267** hidden mechanical pieces (`provisional-bom-mechanical.csv`, flexible color, `35` BL IDs) + **173** visible cosmetic pieces (`provisional-bom-cosmetic.csv`, exact color, `42` lots); **77** consolidated BrickLink lots in `bricklink-wanted-provisional.xml` (`provisional-optional-spares.csv` lists `48` recommended spares separately).
- **M3-to-M3.1 Procurement Delta (`procurement-delta.csv`, `procurement-delta.json`)**: Total placements `+18`, donor reuse `+11`, additional LEGO net **`+7`** (`-1` mechanical, `+8` cosmetic; `+37` gross added / `-30` gross removed across `36` changed lots).
- **Illustrated Printable A4 Manuals**: `72037-kart-assembly.pdf` (74-page main conversion manual with 7-page incremental red-orange fastener-release State-Zero Chapter 0 + 63 incremental build steps & 3D part cards) and `steering-fixture/steering-fixture-assembly.pdf` (16-page standalone fixture manual); see also `conversion-guide.md` and `renders/conversion-stages-sheet.png`.

---

## 6. Mass Properties & Updated Rust `kart-sim` Simulation (`mass-properties.json`, `driving-comparison.json`)

- **Explicit CAD Mass Estimate** *(unmeasured)*: **`1.3593 kg`** (sensitivity band `0.8663-1.9992 kg`), CG height **`70.17 mm`**, **`46.68%`** rear load, **`49.84%`** left balance, lateral tip threshold **`1.387 g`**.
- **Steering Transfer**: `physics-config.json` uses the exact 21-point symmetric Option C transfer (`hard_stops_motor_rad = [-1.800, +1.800] rad`, `±29.13°` mechanical stops).

| Simulated Variant (Unchanged Rust `kart-sim`) | Min Turn Radius | Track Status | Lap Time | CTE RMSE / Max | Peak Current / Motor | Peak Lat. g |
|---|---:|---|---:|---|---:|---:|
| `Bench reference shared` | 0.614 m | **stalled** | 7.82 s | 10.1 / 20.1 mm | 0.641 A | 0.020 g |
| `Track reference shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.646 A | 0.023 g |
| `Styling reference shared` | 0.480 m | **completed** | 15.48 s | 11.9 / 22.7 mm | 0.580 A | 0.023 g |
| `Integrated kart shared` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.672 A | 0.023 g |
| `Integrated kart open loop` | 0.480 m | **completed** | 15.48 s | 12.0 / 22.8 mm | 0.672 A | 0.023 g |

---

## 7. Physical Commissioning Gate Before Setting `build_ready = true` (`commissioning-checklist.md`)

1. **Gate 1 — Standalone Steering Fixture (`steering-fixture/fixture-commissioning.md`)**: Build the 172-pc fixture first, verify `±25.0°` steering, `±103.13°` hard-stop stall retention without tooth skip, backlash deadband, and 20-cycle pin retention.
2. **Gate 2 — State-Zero Conversion & Full Vehicle Build (`72037-kart-assembly.pdf`)**: Execute Chapter 0 D1–D7 fastener-release disassembly, build Steps 01–63, verify all 7 body-to-chassis interfaces, measure wheelbase/track/ground clearance/actual mass.
3. **Gate 3 — Power Actuator, USB-C & Cable Flexibility (`electronics-access-spec.json`)**: Verify real thumb-pad actuation force, tactile click, clean elastomeric return, `2.40 mm` over-travel stop, inverted retainer, single-module USB-C access, and PF/PU cable strain relief.
4. **Gate 4 & 5 — Raised-Wheel Calibration & Floor Driving (`commissioning-record.template.json`)**: Calibrate conservatively (`±15° -> ±25.0°`), verify 360° tyre clearance at lock, run low-speed floor tests & BLE watchdog checks, and record measured results before marking `build_ready = true`.
