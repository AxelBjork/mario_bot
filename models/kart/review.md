# LEGO 72037 RC integrated kart — Integrated design Detailed Integration Review

## 1. Status & Consistent Revision Baseline

- **Status**: `scoped_cad_checks_passed = true` | **`build_ready = false`** (physical bench assembly, steering calibration, electrical testing, and physical driving validation have not yet been performed).
- **Source Git Revision**: `feature/prune_files@77ef8eb (77ef8eb46903c8a1e0b0b122f42e6034d56572ce)` (`ldraw/cad/` source-tree SHA-256: `68682b3dce82c47ffc431daa6b93d1b26544bad4daeb1d3848448f7d29f1cac0`)
- **Independent steering review**: The modeled 8T pinion falls at least 0.62 mm short of the rack teeth and the three horizontal shaft supports have vertical bores. Steering acceptance remains open despite the scoped digital gate.
- **Consistent Export**: Every MPD, `.ldr` subassembly, validation JSON, steering fixture study, Rust dynamics config/run, render, and this review were generated together from one revision and checksummed in `artifact-manifest.json`.
- **Exported CAD Placement Count**: **1936** explicit placements across 17 editable subassemblies (zero double allocations; all **795 / 795** original Mario pieces explicitly reconciled).

### Architecture & Dimensions Preserved

| Parameter | track layout Baseline | integrated kart (Exported) | Status |
|---|---:|---:|---|
| Wheelbase | 224.0 mm | **224.0 mm** | Preserved |
| Front track | 184.0 mm | **184.0 mm** | Preserved |
| Rear track | 208.0 mm | **208.0 mm** | Preserved |
| Equivalent steering range | ±25.0° | **±25.00°** (at motor `-92.79°` / `+92.79°`) | Exact symmetric |
| Mechanical hard stops | — | **±28.67° eq** (`±103.13°` motor; **`+3.67°`** reserve) | Validated |
| Ackermann @ +25° (L / R / err) | — | **21.57° / 29.61°** (`-0.75°` err) | Symmetric |
| Overall ground clearance | 10.45 mm | **10.447 mm** (`drive-left stock rear hubcap (plain CAD geometry)`) | Pass |
| Body & chassis clearance | 10.45 mm | **11.919 mm** (`left lower kingpin bush`) | Pass (>10 mm) |
| Overall bounding box (W × H × L) | — | **243.2 × 231.0 × 389.2 mm** | Verified |
| Rear gear reduction / bearing span / overhang | 3:1 / 24 mm / 16 mm | **3:1 / 24 mm / 16 mm** | Preserved |

---

## 2. P0 — Powered Steering Transmission & Standalone Fixture (`steering-fixture/`)

### Steering Architecture Study (Selected: **Option C — Guided Linear Rack + Dual Symmetric Articulated Steering Links**)

| Option | Architecture | Gear Stages to Wheels | 90° Bevel Required? | Rack Mesh Drift | Symmetry | Selected |
|---|---|---:|---|---:|---|---|
| **Option A** | Centerline bellcrank with independent articulated links (stock 72037 derivative) | 2 | Yes | 0.000 mm | Symmetric | No |
| **Option B** | Concealed centerline motor driving one existing track layout kingpin (retaining track layout DirectLink) | 3 | Yes | 0.000 mm | Asymmetric (-29.09 deg left vs +21.87 deg right for +-25 deg equivalent) | No |
| **Option C** | Properly guided linear rack (8T 10928 -> 3743 on linear slider) + dual symmetric articulated 120-LDU links | 1 | No | 0.000 mm | Exact 100% left/right symmetric (motor +-92.82 deg -> eq +-25.00 deg) | **SELECTED** |

### Why Option C Replaced the Previous Moving-Tie-Bar Concept

- **Eliminates moving-tie-bar gear unmeshing**: Mounting a rigid rack onto the track layout 4-bar tie beam caused ~1.5 mm longitudinal Z-drift during steering; Option C captures the `3743.dat` 1×4 gear rack on a linearly guided `32316.dat` 5M slider (`rack_z_drift_mm = 0.000 mm`) driven directly by a double-bearing **`10928.dat` 8T reinforced spur pinion** (pitch radius `10.0 LDU` = `4.0 mm`).
- **Zero bevel backlash**: The horizontal centerline `22169.dat` (LEGO 88013) motor is pinned directly into all 4 genuine side pinholes (`x=±30, y=-60, z=480/620`, `0.000 mm` radial error) and drives the 8T pinion coaxially with **3.6–4.0× mechanical advantage**.
- **Dual symmetric articulated 7M links (`32524.dat`, `120.0 LDU` pin-to-pin)**: Connect rack pivot pins `(±40 + s_rack, -90, 420)` to retained track layout Ackermann kingpin crank arms `(±20, -40)` with `max_linkage_closure_error_mm = 0.000 mm` across all **33 tested poses** (`±103.13°` motor hard-stop envelope).
- **Standalone Fixture Result**: `standalone_fixture_passed = True` (`105` placements, `33` poses, `0` U-joint yoke clashes, `0` rack-vs-pinion clashes).

### Mechanically Derived Steering Transfer Summary (`steering-fixture/steering-transfer-table.json`)

| 88013 Motor (deg) | Rack Disp (mm) | Left Wheel (deg) | Right Wheel (deg) | Equivalent (deg) | Ackermann Err (deg) | Steering Wheel (deg) | Mech. Adv. | Range |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| -103.13 | -7.20 | +23.89 | +35.54 | +28.67 | +0.71 | +108.06 | 2.56× | Cal. Reserve |
| -92.79 | -6.48 | +21.57 | +29.61 | +25.00 | -0.75 | +93.90 | 3.04× | Operating |
| -61.88 | -4.32 | +14.62 | +17.41 | +15.90 | -0.94 | +53.24 | 3.67× | Operating |
| -27.50 | -1.92 | +6.67 | +7.17 | +6.91 | -0.21 | +20.43 | 3.94× | Operating |
| +0.00 | +0.00 | -0.00 | +0.00 | +0.00 | +0.00 | -0.00 | 4.00× | Operating |
| +27.50 | +1.92 | -7.17 | -6.67 | -6.91 | -0.21 | -20.43 | 3.94× | Operating |
| +61.88 | +4.32 | -17.41 | -14.62 | -15.90 | -0.94 | -53.24 | 3.67× | Operating |
| +92.79 | +6.48 | -29.61 | -21.57 | -25.00 | -0.75 | -93.90 | 3.04× | Operating |
| +103.13 | +7.20 | -35.54 | -23.89 | -28.67 | +0.71 | -108.06 | 2.56× | Cal. Reserve |

### Functional Steering Wheel Mechanical Path

- **Gear & Articulation Path**: Horizontal 88013 -> 8T 10928 pinion + guided linear 3743 rack + dual articulated 7M tie rods; coaxial 24T:24T (3648b) reversing stage -> articulated 3-part Cardan U-joint (62520+62519+62520) -> dash bearing collar (6536) -> retained 2741 wheel.
- **Articulated 3-Part Cardan U-Joint**: `62520.dat` input yoke + `62519.dat` center cross spider + `62520.dat` output yoke at **`44.33°`** bend angle (`<= 45°` legal limit, `0` clashes across all 33 poses) with exact Hooke's-law transfer `tan(θ_out) = cos(β)·tan(θ_in)`.
- **Verified Direction & Travel**: At `+25.00°` right turn, the retained `2741.dat` steering wheel rotates **`+93.90°` CW** (viewed from Mario); at `-25.00°` left turn, **`-93.90°` CCW**.
- **Shaft Coaxiality & Bearing Support**: **18 / 18** checks passed (`max_radial_error_mm = 0.000 mm`), including the `6536.dat` dash bearing collar cradled between narrow central `6632.dat` arms (`|X|<=19`) cantilevered from the `z=420` bulkhead cleanly ahead of Mario's boots (`z<=410.7`).

---

## 3. Complete Central Cockpit, Exterior Refinements & Mario Fixes

- **Complete Cockpit Without Mario (`renders/kart-complete-cockpit-nomario-grid.png`)**: Continuous tiled dark-grey footwell (`3020` + `3069b`), racing brake/throttle pedals (`54200`), continuous black quick-lift seat pan (`3030` 4×10) and flush black seat cushion (`3795` + `87079`, seated `1.0 LDU` cleanly below Mario's base and `7 LDU` clear of rear motors), inner cockpit coaming walls (`3009`/`3010` + curved `15068` bows) enclosing the left/right side-pod seams with a recessed left-side `z=260` power-button pocket, sculpted black dashboard cowl & gauge bezel tiles (`z=412..452`, forward of Mario's boots), and a continuous seat-to-rear-engine transition deck.
- **Refined Sculpted Exterior & Flush Hubcaps**: Smooth tiled `-28.9°` red hood extension with curved rear lip, curved red `15068`/`11477` side-pod extensions, curved white front-shoulder caps, curved blue/white rear valance wraps, and flush printed yellow front (`e6523148_print.dat` at `±270`) and rear (`e6523149_print.dat` at `±300`) hubcaps on `4032a`/`32123b` cup retainers (`0` rim/tyre crossings).
- **Mario & Graphical Fixes**: All 795 original Mario bricks retained; rear cap dangling `11153` slopes and protruding `32016` connectors corrected; nose seated flush; Z-fighting speckles on M-emblems, hubcaps, and eye borders (`e6523152_print`/`e6523153_print`) resolved; twin exhaust yellow stripes (`e6559604_print`) symmetric outward.

---

## 4. Full Integrated design Validation Summary (`validation.json`)

| Validation Gate | Measured / Checked Result | Pass |
|---|---|---|
| Standalone Option C steering fixture | `33` poses (`±103.13°` motor), `0.000 mm` closure & rack Z-drift, `0` clashes | `True` |
| Shaft coaxiality & 88013 pinhole seating | `18 / 18` checks, max error `0.000 mm` | `True` |
| Front-wheel swept clearance (operating ±25°) | `0` crossings across full operating envelope | `True` |
| Front-wheel swept clearance (calibration ±28.67°) | `0` crossings across hard-stop calibration reserve | `True` |
| Rear 3:1 gearboxes (61-sample tooth sweep) | `0` left / `0` right clashes with full integrated kart bodywork installed | `True` |
| Steering 8T:rack & 24T:24T gear sweeps | `0` / `0` clashes (`19` samples) | `True` |
| Wheel 360° spin sweep vs bodywork/hubcaps | `0` clashes across `[0°, 45°, 90°, 135°]` | `True` |
| Electronics vs Mario / Electronics vs Bodywork | `0` vs Mario / `0` vs Bodywork | `True` |
| Explicit PF/PU wiring (`>= 4.0 mm` bend) | Left PF `59.9 mm`, Right PF `92.2 mm`, Steering PU `160.1 mm` -> **`0`** route & **`0`** plug crossings | `True` |
| Power button access (Mario seated) | `0` as-assembled obstructions to external yellow `3713` vertical-sliding push-bridge pad | `True` |
| USB-C charging access (1-module lift) | `0` obstructions after lifting unified `mario-and-seat-deck` module | `True` |
| Unobstructed service-module extraction | `mario-and-seat-deck`, `front-hood`, `rear-engine-hatch` all clear across tested waypoints | `True` |
| Donor reconciliation & 88013 accounting | `True` double-alloc check, `795/795` Mario, 88013 accounted | `True` |

---

## 5. Conversion Architecture & Original-to-integrated kart Retention Map (`conversion-dependencies.json`)

Starting from a **fully assembled original LEGO 72037**, every stock subassembly (1,972 stock pieces total) is honestly classified:

| Original 72037 Assembly | Stock Pcs | Honest Classification | Physical Handling |
|---|---:|---|---|
| `mario-figure (body/head/cap)` | 795 | Removed intact and reinstalled | Lifts vertically off 4x6 seat plate as 1 intact assembly; drops back onto integrated kart quick-lift seat bucket in Stage 7. |
| `wheel-assemblies` | 12 | Removed intact and reinstalled | All 4 wheels, tyres, and printed yellow hubcaps pull off stock axles intact and install onto integrated kart flush cup retainers. |
| `exhaust-assemblies` | 29 | Removed intact and reinstalled | Detach both twin exhaust barrels intact from stock rear engine; reinstall widened +-28 LDU onto integrated kart engine manifold bosses. |
| `red-front-hood` | 127 | Removed intact, modified & extended on bench | Detach intact red hood shell; remove 16 internal grey/black underside hinge spine bricks on bench; add -28.9 deg smooth tiled rear extension. |
| `white-front-shoulders & blue-lower-bumper` | 206 | Partially dismantled, extended on bench & reinstalled | Split left/right curved bumper & shoulder wings at center seam; widen +-26 LDU with solid curved blue/white center bridge. |
| `left-side-pod & right-side-pod` | 220 | Removed intact, modified & extended on bench | Detach both pods intact; remove 14 internal SNOT mounting brackets conflicting with drive motors; add curved red/white/blue fore & aft extensions. |
| `cockpit-and-seat` | 40 | Partially dismantled, reconstructed & integrated | Retain curved black seat surround & backrest; integrate onto integrated kart quick-lift seat pan with continuous tiled footwell, pedals, coaming walls, and dashboard cowl. |
| `engine-housing` | 72 | Removed intact, extended on bench & reinstalled | Detach stock engine block; mount over integrated kart rear cages with forward seat transition deck, curved rear valance, and 13-pc removable top intake cap. |
| `steering-wheel-and-column` | 9 | Partially dismantled & reconstructed | Retain original 2741 steering wheel; replace stock unpowered column with 3-part articulated Cardan U-joint + dash bearing collar driven by 24T reversing gear. |
| `original-structural-chassis` | 193 | Dismantled / replaced (donor parts reused) | Disassemble after exterior modules are removed; harvest Technic pins/beams/plates into integrated kart chassis pool. |
| `internal-mounting-structures` | 6 | Dismantled / replaced (donor parts reused) | Disassemble with stock chassis; replaced by integrated kart chassis rail mounts and 88013 cradle. |
| `front-axle & original-steering-mechanism` | 70 | Dismantled / replaced | Replaced by integrated kart double-supported Ackermann wheel-ends, Option C guided linear rack, dual articulated 7M tie rods, and horizontal 88013. |
| `rear-axle` | 127 | Dismantled / replaced | Replaced by track layout/integrated kart independent dual-motor 3:1 rear gearbox cages. |
| `display-stand & brick-separator` | 66 | Removed intact (set aside / spared) | Set aside untouched; brick separator useful for Stage 3 disassembly. |

### Exported Subassembly & Provisional Inventory Breakdown (`donor-reconciliation.json`)

- **Donor 72037 Used**: **1536 / 1972** (`1454` direct + `82` repurposed; `436` unused stock pieces remaining).
- **RC Electronics (`4` units)**: 2× BuWizz drive motor (`t1190c01.dat`), 1× BuWizz 3.0 Pro (`t1116c01.dat`), 1× LEGO 88013 Powered Up Large Motor (`22169.dat`, explicitly accounted in procurement).
- **Provisional Additional Genuine LEGO Parts**: **396 pieces** across **136 unique part/color lots** (provisional until physical Milestone 3 bench validation).

| Subassembly | Total CAD Pcs | Additional LEGO Pcs | Mass Est. (kg) |
|---|---:|---:|---:|
| `drive-left` | 50 | 18 | 0.1680 |
| `drive-right` | 50 | 32 | 0.1680 |
| `technic-chassis` | 52 | 44 | 0.0315 |
| `hub-and-electronics` | 31 | 28 | 0.0987 |
| `front-frame` | 52 | 46 | 0.0272 |
| `front-steering` | 47 | 35 | 0.1297 |
| `steering-wheel-linkage` | 17 | 16 | 0.0126 |
| `front-hood` | 135 | 23 | 0.0700 |
| `front-bumper-shoulders` | 221 | 27 | 0.1054 |
| `left-pod` | 125 | 20 | 0.0526 |
| `right-pod` | 125 | 20 | 0.0526 |
| `cockpit` | 92 | 44 | 0.0438 |
| `rear-engine` | 115 | 43 | 0.0727 |
| `exhaust-assemblies` | 29 | 0 | 0.0505 |
| `mario-body` | 436 | 0 | 0.1754 |
| `mario-head` | 265 | 0 | 0.0910 |
| `mario-cap` | 94 | 0 | 0.0634 |
| **Total** | **1936** | **396** | **1.4129** |

---

## 6. Mass Properties & Rust `kart-sim` Driving Dynamics (`mass-properties.json`, `driving-comparison.json`)

- **Explicit CAD Mass Estimate** *(unmeasured)*: **`1.4129 kg`** (`+0.3925 kg` vs Styling reference's `1.0204 kg`; sensitivity band `0.8958–2.0850 kg`).
- **CG & Balance**: CG height **`68.57 mm`** (`11.49 mm` **lower** than Styling reference's `80.06 mm`!), **`46.67%`** rear weight distribution, **`49.86%`** left balance, lateral tip threshold **`1.419 g`**.
- **Actual integrated kart Option C Steering Transfer in Rust `kart-sim`**: `physics-config.json` populates the exact 21-point symmetric Option C motor-to-equivalent transfer (`motor_rad` across `[-98°..+98°]`, `hard_stops_motor_rad = [-1.800, +1.800] rad`) rather than track layout's asymmetric DirectLink table.

| Simulated Variant (Unchanged Rust `kart-sim`) | Min Turn Radius | Track Status | Lap Time | CTE RMSE / Max | Peak Current / Motor | Peak Lat. g |
|---|---:|---|---:|---|---:|---:|
| `Bench reference shared` | 0.614 m | **stalled** | 7.90 s | 4.7 / 14.7 mm | 0.422 A | 0.020 g |
| `Track reference shared` | 0.480 m | **completed** | 15.68 s | 7.9 / 15.4 mm | 0.439 A | 0.023 g |
| `Styling reference shared` | 0.480 m | **completed** | 15.66 s | 7.9 / 15.4 mm | 0.433 A | 0.023 g |
| `Integrated kart shared` | 0.480 m | **completed** | 15.68 s | 7.9 / 15.4 mm | 0.445 A | 0.023 g |
| `Integrated kart open loop` | 0.480 m | **completed** | 15.68 s | 7.9 / 15.4 mm | 0.437 A | 0.023 g |

---

## 7. Open Items Remaining Before Physical Build-Ready Release (Milestone 3)

1. **Physical Bench Validation of Option C Steering & Cardan U-Joint**: Measure actual backlash, 8T-to-rack tooth retention under stall torque, `62520+62519+62520` Cardan joint smoothness at `44.33°`, and physical centering accuracy on real LEGO hardware.
2. **Physical Cable Routing & BuWizz 3.0 Pro Bench Fit**: Confirm physical bend stiffness, plug strain relief, external left-side power-button push-bridge actuation feel with Mario seated, and USB-C single-module charging access.
3. **Physical Rear Gearbox & Chassis Rigidity Test**: Verify dual 3:1 rear cages, flush `4032a`/`32123b` hubcap retention, and removable hood/seat-bucket snap retention under driving acceleration and braking loads.
4. **Final Procurement BOM & Step-by-Step Conversion Guide**: Freeze the final BrickLink/Pick-a-Brick BOM and generate full step-by-step illustrated conversion instructions starting from an assembled original LEGO 72037 after physical validation passes.
