# LEGO 72037 Integrated Kart — Typed Snap-Connectivity & Mobility Audit

- **Placements checked**: **213** (`1.33 s`)
- **LDCad shadow library**: `9b1131f` (`38/47` direct files + `11` manual connection specs)
- **Physical contact graph (`<= 0.25 mm`)**: **1** connected component(s) (main: `213`, floating bricks: **`0`**, detached islands: **`0`**)
- **Verified LEGO snap graph**: **1** component(s) (main: `213`, touching without recognized snap: **`0`**)
- **Single-connection custom parts**: **`6`**

## Kinematic & Connection Breakdown

| Kinematic Class | Edges |
|---|---:|
| `surface_contact_only` | 171 |
| `rigid` | 166 |
| `keyed_torque` | 49 |
| `sliding_joint` | 37 |
| `freely_rotating_bearing` | 34 |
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
