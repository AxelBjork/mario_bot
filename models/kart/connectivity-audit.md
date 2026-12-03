# LEGO 72037 Integrated Kart — Typed Snap-Connectivity & Mobility Audit

- **Placements checked**: **1,996** (`7.23 s`)
- **LDCad shadow library**: `9b1131f` (`156/241` direct files + `17` manual connection specs)
- **Physical contact graph (`<= 0.25 mm`)**: **1** connected component(s) (main: `1996`, floating bricks: **`0`**, detached islands: **`0`**)
- **Verified LEGO snap graph**: **51** component(s) (main: `1165`, touching without recognized snap: **`23`**)
- **Single-connection custom parts**: **`17`**

## Kinematic & Connection Breakdown

| Kinematic Class | Edges |
|---|---:|
| `surface_contact_only` | 4,317 |
| `rigid` | 2,974 |
| `keyed_torque` | 164 |
| `rotational_joint` | 56 |
| `sliding_joint` | 29 |
| `removable_service_module` | 20 |

## Mechanical Connectivity Defects

| Defect Category | Count |
|---|---:|
| Floating parts (zero contact <= 0.25 mm) | **0** |
| Physically detached groups / islands | **0** |
| Incorrectly oriented pins (>5 deg vs bore) | **0** |
| Axles outside intended bores | **0** |
| Axles / pins inserted too deeply into blind housings | **0** |
| Insufficient axle engagement (< 2.0 mm) | **0** |
| Unsupported rotating shafts (< 2 verified supports) | **0** |
| Invalid stud orientations | **29** |
| Coincident but mechanically unconnected parts | **23** |
| Unsupported decorative clusters (detached in snap graph) | **30** |
| Structural beams with unintended pivot DOF (< 2 pin locks) | **0** |

## Defects by Assembly

| Assembly | Defects |
|---|---|
| `front-bumper-shoulders` | coincident_but_unconnected=4 |
| `front-hood` | coincident_but_unconnected=1 |
| `left-pod` | coincident_but_unconnected=5 |
| `mario-cap` | coincident_but_unconnected=2, invalid_stud_orientations=7 |
| `mario-head` | coincident_but_unconnected=2, invalid_stud_orientations=22 |
| `rear-engine` | coincident_but_unconnected=4 |
| `right-pod` | coincident_but_unconnected=5 |

## Coincident Without Recognized LEGO Snap (`23` total; first 60 shown)

| Section | Part | LDraw | Physical Neighbors |
|---|---|---|---:|
| `front-bumper-shoulders` | Original step source 116 (#116) | `49307.dat` | 2 |
| `front-bumper-shoulders` | Original step source 370 (#370) | `49307.dat` | 2 |
| `front-bumper-shoulders` | left bumper wing tip white accent | `11477.dat` | 1 |
| `front-bumper-shoulders` | right bumper wing tip white accent | `11477.dat` | 1 |
| `front-hood` | Original step source 1465 (#1465) | `3023.dat` | 3 |
| `left-pod` | Original step source 263 (#263) | `37352.dat` | 6 |
| `left-pod` | Original step source 277 (#277) | `85984.dat` | 5 |
| `left-pod` | Original step source 278 (#278) | `85984.dat` | 5 |
| `left-pod` | Original step source 990 (#990) | `7126.dat` | 2 |
| `left-pod` | Original step source 1000 (#1000) | `3069a.dat` | 11 |
| `right-pod` | Original step source 239 (#239) | `37352.dat` | 6 |
| `right-pod` | Original step source 299 (#299) | `85984.dat` | 5 |
| `right-pod` | Original step source 300 (#300) | `85984.dat` | 5 |
| `right-pod` | Original step source 960 (#960) | `7126.dat` | 2 |
| `right-pod` | Original step source 969 (#969) | `3069a.dat` | 11 |
| `rear-engine` | Original step source 519 (#519) | `54200.dat` | 3 |
| `rear-engine` | Original step source 521 (#521) | `37352.dat` | 1 |
| `rear-engine` | Original step source 566 (#566) | `37352.dat` | 1 |
| `rear-engine` | Original step source 571 (#571) | `54200.dat` | 3 |
| `mario-head` | Original step source 40 (#40) | `48729b.dat` | 6 |
| `mario-head` | Original step source 81 (#81) | `48729b.dat` | 6 |
| `mario-cap` | Original step source 1802 (#1802) | `11153.dat` | 7 |
| `mario-cap` | Original step source 1809 (#1809) | `11153.dat` | 7 |
