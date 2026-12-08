# LEGO 72037 Integrated Kart — Typed Snap-Connectivity & Mobility Audit

- **Placements checked**: **2,058** (`11.15 s`)
- **LDCad shadow library**: `9b1131f` (`157/244` direct files + `25` manual connection specs)
- **Physical contact graph (`<= 0.25 mm`)**: **1** connected component(s) (main: `2058`, floating bricks: **`0`**, detached islands: **`0`**)
- **Verified LEGO snap graph**: **47** component(s) (main: `1748`, touching without recognized snap: **`23`**)
- **Single-connection custom parts**: **`19`**

## Kinematic & Connection Breakdown

| Kinematic Class | Edges |
|---|---:|
| `surface_contact_only` | 4,502 |
| `rigid` | 2,867 |
| `keyed_torque` | 120 |
| `freely_rotating_bearing` | 65 |
| `rotational_joint` | 55 |
| `sliding_joint` | 42 |
| `removable_service_module` | 22 |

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
| Invalid stud orientations | **24** |
| Coincident but mechanically unconnected parts | **23** |
| Unsupported decorative clusters (detached in snap graph) | **24** |
| Structural beams with unintended pivot DOF (< 2 pin locks) | **0** |

## Connectivity Defect Classification (Categories A / B / C / D)

> Physical surface contact <= 0.25 mm is NEVER treated as verified mechanical attachment. Every snap-graph finding is classified into Categories A, B, C, or D.

| Category | Meaning | Count / Status |
|---|---|---:|
| **Category A** | Original intact 72037 assemblies verified via official instructions | `23` clusters |
| **Category B** | Known imported DBIX reconstruction or LDCad shadow metadata limits | `47` items |
| **Category C** | Modified original-to-new bodywork mounting interfaces | `7/7` verified |
| **Category D** | Newly constructed parts lacking a valid physical LEGO connection | **`0`** (`RESOLVED`) |

### Category C — Body-to-Chassis Interface Verification

| Assembly | Verified Snap Edges | Connection Types | Stock in Main Snap | New in Main Snap | Status |
|---|---:|---|---|---|---|
| `front-bumper-shoulders` | **8** | cyl_pin_axle:4, stud_antistud:4 | 146/178 | 37/37 | **VERIFIED** |
| `front-hood` | **4** | cyl_pin_axle:2, stud_antistud:2 | 75/107 | 1/1 | **VERIFIED** |
| `left-pod` | **6** | cyl_pin_axle:6 | 84/100 | 29/29 | **VERIFIED** |
| `right-pod` | **6** | cyl_pin_axle:6 | 84/100 | 29/29 | **VERIFIED** |
| `cockpit` | **13** | cyl_pin_axle:10, stud_antistud:3 | 23/43 | 61/61 | **VERIFIED** |
| `rear-engine` | **12** | cyl_pin_axle:12 | 102/106 | 33/33 | **VERIFIED** |
| `exhaust-assemblies` | **2** | cyl_pin_axle:2 | 5/29 | 0/0 | **VERIFIED** |

## Defects by Assembly

| Assembly | Defects |
|---|---|
| `cockpit` | coincident_but_unconnected=2 |
| `front-bumper-shoulders` | coincident_but_unconnected=2 |
| `front-hood` | coincident_but_unconnected=1 |
| `left-pod` | coincident_but_unconnected=3 |
| `mario-body` | coincident_but_unconnected=4 |
| `mario-cap` | invalid_stud_orientations=7 |
| `mario-head` | coincident_but_unconnected=4, invalid_stud_orientations=17 |
| `rear-engine` | coincident_but_unconnected=4 |
| `right-pod` | coincident_but_unconnected=3 |

## Coincident Without Recognized LEGO Snap (`23` total; first 60 shown)

| Section | Part | LDraw | Physical Neighbors |
|---|---|---|---:|
| `front-bumper-shoulders` | Original step source 116 (#116) | `49307.dat` | 2 |
| `front-bumper-shoulders` | Original step source 370 (#370) | `49307.dat` | 2 |
| `front-hood` | Original step source 1470 (#1470) | `24201.dat` | 5 |
| `left-pod` | Original step source 277 (#277) | `85984.dat` | 4 |
| `left-pod` | Original step source 278 (#278) | `85984.dat` | 5 |
| `left-pod` | Original step source 1000 (#1000) | `3069a.dat` | 11 |
| `right-pod` | Original step source 299 (#299) | `85984.dat` | 5 |
| `right-pod` | Original step source 300 (#300) | `85984.dat` | 4 |
| `right-pod` | Original step source 969 (#969) | `3069a.dat` | 11 |
| `cockpit` | Original step source 1007 (#1007) | `7126.dat` | 1 |
| `cockpit` | Original step source 1011 (#1011) | `7126.dat` | 1 |
| `rear-engine` | Original step source 519 (#519) | `54200.dat` | 3 |
| `rear-engine` | Original step source 521 (#521) | `37352.dat` | 1 |
| `rear-engine` | Original step source 566 (#566) | `37352.dat` | 1 |
| `rear-engine` | Original step source 571 (#571) | `54200.dat` | 3 |
| `mario-body` | Original step source 1512 (#1512) | `48729b.dat` | 2 |
| `mario-body` | Original step source 1860 (#1860) | `5906.dat` | 7 |
| `mario-body` | Original step source 1868 (#1868) | `5906.dat` | 7 |
| `mario-body` | Original step source 1905 (#1905) | `48729b.dat` | 2 |
| `mario-head` | Original step source 40 (#40) | `48729b.dat` | 6 |
| `mario-head` | Original step source 81 (#81) | `48729b.dat` | 6 |
| `mario-head` | Original step source 1794 (#1794) | `11153.dat` | 7 |
| `mario-head` | Original step source 1797 (#1797) | `11153.dat` | 7 |
