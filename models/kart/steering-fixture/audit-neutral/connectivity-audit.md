# LEGO 72037 Integrated Kart — Typed Snap-Connectivity & Mobility Audit

- **Placements checked**: **196** (`2.62 s`)
- **LDCad shadow library**: `9b1131f` (`36/45` direct files + `10` manual connection specs)
- **Physical contact graph (`<= 0.25 mm`)**: **1** connected component(s) (main: `196`, floating bricks: **`0`**, detached islands: **`0`**)
- **Verified LEGO snap graph**: **1** component(s) (main: `196`, touching without recognized snap: **`0`**)
- **Single-connection custom parts**: **`6`**

## Kinematic & Connection Breakdown

| Kinematic Class | Edges |
|---|---:|
| `rigid` | 157 |
| `surface_contact_only` | 134 |
| `keyed_torque` | 45 |
| `sliding_joint` | 34 |
| `freely_rotating_bearing` | 26 |
| `rotational_joint` | 9 |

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
| Invalid stud orientations | **0** |
| Coincident but mechanically unconnected parts | **0** |
| Unsupported decorative clusters (detached in snap graph) | **0** |
| Structural beams with unintended pivot DOF (< 2 pin locks) | **0** |

## Connectivity Defect Classification (Categories A / B / C / D)

> Physical surface contact <= 0.25 mm is NEVER treated as verified mechanical attachment. Every snap-graph finding is classified into Categories A, B, C, or D.

| Category | Meaning | Count / Status |
|---|---|---:|
| **Category A** | Original intact 72037 assemblies verified via official instructions | `0` clusters |
| **Category B** | Known imported DBIX reconstruction or LDCad shadow metadata limits | `0` items |
| **Category C** | Modified original-to-new bodywork mounting interfaces | `0/7` verified |
| **Category D** | Newly constructed parts lacking a valid physical LEGO connection | **`0`** (`RESOLVED`) |

### Category C — Body-to-Chassis Interface Verification

| Assembly | Verified Snap Edges | Connection Types | Stock in Main Snap | New in Main Snap | Status |
|---|---:|---|---|---|---|
| `front-bumper-shoulders` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `front-hood` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `left-pod` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `right-pod` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `cockpit` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `rear-engine` | **0** | none | 0/0 | 0/0 | **FAIL** |
| `exhaust-assemblies` | **0** | none | 0/0 | 0/0 | **FAIL** |
