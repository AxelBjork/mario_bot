# LEGO 72037 RC V5 Milestone 3 - Draft Illustrated Conversion Guide

> [!WARNING]
> **PROVISIONAL DRAFT PROCEDURE - NOT PHYSICALLY COMMISSIONED.** This conversion sequence is derived
> from actual CAD geometry and real FCL collision checks starting from an assembled original LEGO 72037
> (State Zero). Physical disassembly effort, pin friction, cable flexibility, and bench calibration have
> **not** yet been verified on real hardware.

![Draft conversion storyboard](renders/conversion-stages-sheet.png)

## 1. Original 72037 Assembly Retention Map (1,972 Stock Pieces)

| Original 72037 Assembly | Stock Pcs | Conversion Classification | Physical Handling Notes |
| --- | ---: | --- | --- |
| `mario-figure (body/head/cap)` | 795 | Removed intact and reinstalled | Lifts up-and-aft off stock seat as 1 intact 795-pc assembly; reinstalls on unified M3 quick-lift seat pan in Stage 7. |
| `wheel-assemblies` | 12 | Removed intact and reinstalled | All 4 wheels, tyres, and printed yellow hubcaps pull axially off stock axles intact and install onto M3 flush 4032a/32123b hubcap mounts. |
| `exhaust-assemblies` | 29 | Removed intact and reinstalled | Release stock manifold joints and withdraw twin exhausts intact; reinstall unsplit onto M3 rear engine block (adding symmetric right 32016 manifold mirror). |
| `red-front-hood` | 126 | Removed intact, underside adapted on bench | Unpin stock hood hinges and detach intact shell; remove internal underside hinge spine bricks on bench to clear horizontal 88013; reinstall as single vertical-lift service module. |
| `blue-lower-bumper` | 178 | Removed intact, adapted on bench (unsplit) | Unpin stock front frame pins and pull intact blue bumper forward; bolt stock #115/#365 Technic bricks directly onto M3 dual-axle nose carrier. |
| `white-front-shoulders` | 29 | Removed intact with bumper, augmented on bench | Retain intact unsplit stock white shoulder shell; add M3 hybrid raised white inboard shoulder cheeks & open-wheel frame fillets. |
| `left-side-pod` | 110 | Removed intact, extended fore/aft on bench | Pull intact pod off stock chassis pins; remove conflicting internal stock clips; bolt to M3 outboard pod rail and add sculpted red/white/blue rear motor shroud & forward aero nose. |
| `right-side-pod` | 110 | Removed intact, extended fore/aft on bench | Pull intact pod off stock chassis pins; remove conflicting internal stock clips; bolt to M3 outboard pod rail and add sculpted red/white/blue rear motor shroud & forward aero nose. |
| `engine-housing` | 106 | Removed intact and mounted onto M3 rear bridge | Release stock rear clips and retain full original front+rear engine block (including twin hinged intake caps); pin onto M3 rear transom crossbeam -120 with black motor shrouds and curved blue/white rear valance. |
| `cockpit-and-seat` | 40 | Partially dismantled & integrated into quick-lift bucket | Retain original curved black backrest & bolsters on unified M3 quick-lift seat pan; build fixed tiled footwell, pedals, coaming walls, and black dashboard cowl. |
| `steering-wheel-and-column` | 9 | Partially dismantled (2741 wheel retained) | Retain original 2741 steering wheel on short rigidly-supported 45-deg decorative dashboard column (32192 + 32073); unpowered per M3 Section 3. |
| `original-structural-chassis` | 159 | Dismantled / replaced (donor parts reused) | Disassemble after exterior modules are removed; sort reusable donor Technic pins, beams, and plates into M3 chassis pool. |
| `internal-mounting-structures` | 6 | Dismantled / replaced (donor parts reused) | Disassemble with exposed stock core; replaced by M3 stacked rails, dual rear cages, and 88013 spine. |
| `front-axle & original-steering-mechanism` | 70 | Dismantled / replaced | Replaced by M3 double-supported Ackermann wheel-ends, positive-mesh 8T:3743 guided linear rack, 6M tie rods, and horizontal 88013. |
| `rear-axle` | 127 | Dismantled / replaced | Replaced by M3 independent dual-motor 3:1 rear gearbox cages. |
| `display-stand & brick-separator` | 66 | Removed intact (set aside / spared) | Set aside untouched; brick separator aids Stage 3 core disassembly. |

## 2. FCL-Verified Conversion Sequence (From State Zero)

### Stage 1: Remove Mario (intact), display stand, and 4 stock wheels from State Zero (`FCL-VERIFIED`)
- **Verification**: Real FCL extraction against assembled stock 72037
- **Procedure**: Lift-and-slide intact 795-pc Mario aft off stock seat; drop display stand; pull all 4 wheels + yellow hubcaps axially off stock axles.

### Stage 2: Unpin and detach exterior bodywork modules intact from outside inward (`FCL-VERIFIED`)
- **Verification**: Real FCL sequential extraction + explicit stock fastener release list
- **Procedure**: Release stock pins/clips and withdraw twin exhausts, stock column, red hood, left/right side pods, intact blue bumper + white shoulders, rear engine block, and seat surround intact.

### Stage 3: Disassemble exposed internal stock chassis, axles, and unpowered steering (`FCL-VERIFIED`)
- **Verification**: Exterior modules removed in Stages 1-2 exposing stock core
- **Procedure**: Dismantle internal chassis backbone, front/rear axles, and stock steering; harvest reusable Technic pins, beams, and plates.

### Stage 4: Build and bench-test M3 rolling chassis, dual 3:1 cages, and standalone Option C steering fixture (`FCL-VERIFIED`)
- **Verification**: Standalone SteeringFixture + Stage A/B/C zero-interference & 26/26 bearing audit
- **Procedure**: Assemble stacked chassis rails, dual BuWizz 3:1 rear gearboxes, double-supported kingpin crossbox, positive-mesh 8T pinion + 3743 guided rack + 6M links, and short 45-deg decorative column.

### Stage 5: Install BuWizz 3.0 Pro, left-side power-button actuator, and anchored cable clips (`FCL-VERIFIED`)
- **Verification**: Explicit FCL cable route, plug envelope, and service-zone clearance checks
- **Procedure**: Mount lowered BuWizz 3.0 Pro, install vertical-sliding left power-button thumb pad at (-120,-60,260), route PF/PU leads through anchored 6536 clips, and bench-test motor directions & +-92.2 deg steering calibration open.

### Stage 6: Bench-adapt and install intact exterior bodywork, rear shrouds, and cockpit structure (`FCL-VERIFIED`)
- **Verification**: Real FCL 5-step installation trajectories onto M3 rolling chassis
- **Procedure**: Slide extended side pods onto outboard rails; slide intact lower bumper/shoulders onto nose carrier and lock with dual 5L axles; drop upper nose cheek arches & shoulders; mount full rear engine + unsplit exhausts, valance, cockpit floor/pedals/dashboard, and removable red hood.

### Stage 7: Mount 4 flush-hubcap wheels and install unified Mario seat bucket (`FCL-VERIFIED`)
- **Verification**: Real FCL rigid-body 6-DOF service-module extraction/insertion checks
- **Procedure**: Install 4 wheels onto flush 4032a/32123b hubcap mounts; tilt-and-drop unified Mario + seat pan onto chassis pedestals at y=-42.0. Power button operates with Mario seated; USB-C lifts seat bucket as 1 module.

## 3. State-Zero Sequential FCL Removal Checks (Assembled Original 72037)

Where an exterior module is pinned or clipped into the stock chassis in LEGO 72037, the real FCL contact
count against those stock fasteners is reported honestly as `release_stock_fasteners_first` rather than masked.

| Removal Operation | Pcs | Tested Trajectory (LDU) | Raw FCL Contacts | Classification |
| --- | ---: | --- | ---: | --- |
| Stage 1a: Lift intact Mario figure (raise ball-jointed arms off stock #1302 wheel, lift -Y) | 795 | `waypoints [(0, -40, 0), (0, -120, 0), (0, -240, 0)]` | 29 | `release_stock_fasteners_first` |
| Stage 1b: Drop display stand downward (+Y) | 65 | `waypoints [(0, 40, 0), (0, 120, 0)]` | 0 | `direct_intact_fcl_clear` |
| Stage 1c: Pull 4 stock wheels axially off stock axles (+-X) | 12 | `axial extraction +-X [95, 160] LDU (clear of stock spindles)` | 0 | `direct_intact_fcl_clear` |
| Stage 2a: Detach twin exhaust assemblies (unpin manifold & pull aft-out) | 29 | `bilateral aft-outward pull [(+-55,-45,-55), (+-120,-100,-120)] LDU` | 6 | `release_stock_fasteners_first` |
| Stage 2b: Detach stock steering wheel & column (pull aft-up) | 9 | `waypoints [(0, -40, -40), (0, -120, -120)]` | 22 | `release_stock_fasteners_first` |
| Stage 2c: Detach intact red front hood (release underside hinge clips & lift -Y) | 126 | `waypoints [(0, -35, 0), (0, -110, 0), (0, -220, 0)]` | 7 | `release_stock_fasteners_first` |
| Stage 2d: Pull left side pod outward (-X) off stock chassis pins | 110 | `waypoints [(-40, 0, 0), (-120, 0, 0), (-220, 0, 0)]` | 2 | `release_stock_fasteners_first` |
| Stage 2e: Pull right side pod outward (+X) off stock chassis pins | 110 | `waypoints [(40, 0, 0), (120, 0, 0), (220, 0, 0)]` | 2 | `release_stock_fasteners_first` |
| Stage 2f: Detach intact white shoulders & blue bumper forward (+Z) | 207 | `waypoints [(0, 0, 45), (0, 0, 130), (0, 0, 220)]` | 8 | `release_stock_fasteners_first` |
| Stage 2g: Detach intact rear engine housing (-Y) | 106 | `waypoints [(0, -40, 0), (0, -120, 0)]` | 4 | `release_stock_fasteners_first` |
| Stage 2h: Lift stock cockpit/seat surround (-Y) | 40 | `waypoints [(0, -40, 0), (0, -120, 0)]` | 0 | `direct_intact_fcl_clear` |

## 4. M3 Installation & Service-Module Extraction Verification (All Real FCL)

| Operation / Service Module | Pcs | Trajectory | FCL Crossings | Status |
| --- | ---: | --- | ---: | --- |
| Stage 6a: Slide left-pod inward (-X -> 0) onto side rail | 126 | `[[-120, 0, 0], [-40, 0, 0]]` | 0 | CLEAR |
| Stage 6b: Slide right-pod inward (+X -> 0) onto side rail | 126 | `[[120, 0, 0], [40, 0, 0]]` | 0 | CLEAR |
| Stage 6c: Slide intact lower bumper/shoulders aft (+Z -> 0) onto nose carrier (prior to 5L lock axles) | 197 | `[[0, 0, 120], [0, 0, 40]]` | 0 | CLEAR |
| Stage 6d: Drop upper nose cheek arches & raised shoulders vertically (-Y -> 0) | 14 | `[[0, -120, 0], [0, -40, 0]]` | 0 | CLEAR |
| Stage 6e: Drop removable red front-hood vertically (-Y -> 0) onto nose/cowl | 103 | `[[0, -140, 0], [0, -40, 0]]` | 0 | CLEAR |
| Service lift: `mario-and-seat-deck` | 847 | unified seat-bucket lift-and-tilt extraction (clear of decorative wheel & rear exhausts) | 0 | CLEAR |
| Service lift: `front-hood` | 103 | vertical lift (-Y) | 0 | CLEAR |
| Service lift: `rear-engine-hatch` | 28 | vertical lift (-Y) | 0 | CLEAR |
