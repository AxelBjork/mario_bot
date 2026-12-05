# LEGO 72037 RC V5 Milestone 3 - Unresolved-Contact & Regression Register

Tracks every static physical interference, containment defect, floating part, and mechanical audit gate
from the unmodified **M2 Baseline** through **Stages A, B, C, D, and E** to **M3 Final**.
Grazing contacts `<= 0.4 mm` are **never** auto-accepted.

## 1. Stage-by-Stage Regression Summary

| Stage | Pcs | Pairs Evaluated | Severe (>1.5mm) | Moderate (0.4-1.5mm) | Grazing (<=0.4mm) | Contain | Total Interf. | Phys Comps | Floating | Bearings | Gears |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| M2 Baseline (Unmodified Pre-M3 Archive) | 1,936 | 1,873,080 | **671** | **269** | **124** | 0 | **1064** | 22 | 14 | 24/28 | 3/4 |
| Stage A+B (Stacked Chassis, BuWizz Cradle & Dual 3:1 Rear Gearboxes) | 207 | 21,321 | **0** | **0** | **0** | 0 | **0** | 1 | 0 | 16/16 | 2/2 |
| Stage C Standalone Powered Steering Fixture (Option C + 45-deg Column) | 148 | 10,878 | **0** | **0** | **0** | 0 | **0** | 1 | 0 | 10/10 | 1/1 |
| Stage A+B+C Integrated Rolling Chassis | 343 | 58,653 | **0** | **0** | **0** | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3 Integrated Vehicle (Prior to M3.1 Prototype Release Corrections) | 1,996 | 1,991,010 | **0** | **0** | **0** | 0 | **0** | 1 | 0 | 26/26 | 3/3 |
| M3.1 Prototype Release (Complete Verified Vehicle) | 2,058 | 2,116,653 | **0** | **0** | **0** | 0 | **0** | 1 | 0 | 26/26 | 3/3 |

## 2. Complete Accounting of Every Raw Geometric Contact in M3 Final

| Contact Class | Pair Count | Audit Basis |
| --- | ---: | --- |
| Raw geometric core intersections (`N x N` BVH + containment) | **2,011** | Read-only FCL straddle + ray-parity containment |
| Confirmed intentional LEGO mating contacts | **560** | Verified coaxial pins/axles/studs/balls/wheels/gears (`penetration.py`) |
| Stock-relative contacts audited independently (`stock-reference-audit.md`) | **1,451** | `intentional_mating_geometry`=202, `library_mesh_artifact`=628, `source_reconstruction_defect`=621 |
| Confirmed physical interferences (all tiers incl. `<= 0.4 mm`) | **0** | **`unresolved_contacts_remaining = 0`** |

- **Every raw geometric contact explained**: `True`

## 3. M2 Baseline Interference Cluster Closure (41 Section-Pair Clusters)

| Section Pair Cluster | M2 Baseline Pairs | M2 Max Depth (mm) | M3 Final Pairs | Status |
| --- | ---: | ---: | ---: | :---: |
| `front-hood <-> front-hood` | 191 | 4.79 | **0** | **RESOLVED** |
| `front-bumper-shoulders <-> front-bumper-shoulders` | 155 | 7.30 | **0** | **RESOLVED** |
| `left-pod <-> left-pod` | 94 | 7.80 | **0** | **RESOLVED** |
| `right-pod <-> right-pod` | 94 | 7.80 | **0** | **RESOLVED** |
| `front-bumper-shoulders <-> front-frame` | 79 | 8.90 | **0** | **RESOLVED** |
| `drive-left <-> left-pod` | 51 | 8.40 | **0** | **RESOLVED** |
| `drive-right <-> right-pod` | 51 | 8.40 | **0** | **RESOLVED** |
| `rear-engine <-> technic-chassis` | 49 | 4.00 | **0** | **RESOLVED** |
| `technic-chassis <-> technic-chassis` | 26 | 7.90 | **0** | **RESOLVED** |
| `cockpit <-> cockpit` | 25 | 7.90 | **0** | **RESOLVED** |
| `cockpit <-> steering-wheel-linkage` | 24 | 6.30 | **0** | **RESOLVED** |
| `front-frame <-> front-frame` | 21 | 7.90 | **0** | **RESOLVED** |
| `rear-engine <-> rear-engine` | 20 | 9.50 | **0** | **RESOLVED** |
| `left-pod <-> technic-chassis` | 19 | 3.50 | **0** | **RESOLVED** |
| `right-pod <-> technic-chassis` | 19 | 3.50 | **0** | **RESOLVED** |
| `front-steering <-> front-steering` | 13 | 14.00 | **0** | **RESOLVED** |
| `exhaust-assemblies <-> rear-engine` | 13 | 4.24 | **0** | **RESOLVED** |
| `drive-left <-> technic-chassis` | 11 | 9.20 | **0** | **RESOLVED** |
| `drive-right <-> technic-chassis` | 11 | 9.20 | **0** | **RESOLVED** |
| `drive-right <-> rear-engine` | 11 | 5.12 | **0** | **RESOLVED** |
| `drive-left <-> rear-engine` | 11 | 4.40 | **0** | **RESOLVED** |
| `steering-wheel-linkage <-> steering-wheel-linkage` | 10 | 5.51 | **0** | **RESOLVED** |
| `cockpit <-> hub-and-electronics` | 8 | 5.90 | **0** | **RESOLVED** |
| `cockpit <-> right-pod` | 7 | 3.22 | **0** | **RESOLVED** |
| `cockpit <-> left-pod` | 6 | 3.22 | **0** | **RESOLVED** |
| `cockpit <-> front-frame` | 6 | 1.84 | **0** | **RESOLVED** |
| `cockpit <-> drive-left` | 4 | 4.30 | **0** | **RESOLVED** |
| `cockpit <-> drive-right` | 4 | 4.30 | **0** | **RESOLVED** |
| `cockpit <-> technic-chassis` | 4 | 3.50 | **0** | **RESOLVED** |
| `hub-and-electronics <-> left-pod` | 4 | 2.86 | **0** | **RESOLVED** |
| `hub-and-electronics <-> hub-and-electronics` | 3 | 6.70 | **0** | **RESOLVED** |
| `front-frame <-> front-steering` | 3 | 6.30 | **0** | **RESOLVED** |
| `front-frame <-> steering-wheel-linkage` | 3 | 6.30 | **0** | **RESOLVED** |
| `hub-and-electronics <-> technic-chassis` | 3 | 2.86 | **0** | **RESOLVED** |
| `front-frame <-> technic-chassis` | 2 | 7.10 | **0** | **RESOLVED** |
| `hub-and-electronics <-> right-pod` | 2 | 2.86 | **0** | **RESOLVED** |
| `cockpit <-> front-steering` | 2 | 1.50 | **0** | **RESOLVED** |
| `mario-body <-> steering-wheel-linkage` | 2 | 1.40 | **0** | **RESOLVED** |
| `drive-left <-> drive-left` | 1 | 4.00 | **0** | **RESOLVED** |
| `drive-right <-> drive-right` | 1 | 4.00 | **0** | **RESOLVED** |
| `cockpit <-> rear-engine` | 1 | 0.39 | **0** | **RESOLVED** |

## 4. Open Unresolved Contacts

**Zero (`0`) unresolved physical interferences remain across all tiers (severe, moderate, grazing `<= 0.4 mm`, and containment).**
