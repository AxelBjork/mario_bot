# LEGO 72037 Integrated Kart — Full 2,058 × 2,058 BVH Penetration & Containment Audit

*(Read-only geometric audit; no model files were modified. Grazing contacts `<= 0.4 mm` are NOT auto-accepted.)*

## Executive Summary

- **Placements audited**: **2,058** (**2,116,653** unordered pairs; 0 pairs skipped)
- **3D R-tree broad-phase candidates**: `5,112` AABB-overlapping pairs (`> 0.10 mm` on all 3 axes)
- **Raw geometric intersections**: `1,972` (`1,972` core straddles + `0` containment hits)
- **LDCad shadow library**: `9b1131f` (`https://github.com/RolandMelkert/LDCadShadowLibrary.git`, `157/244` direct files + `25` manual metadata)
- **Runtime**: `12.89 s`

### Strict Contact Taxonomy

| Taxonomy Bucket | Pair Count |
|---|---:|
| Raw geometric intersections (straddle + containment) | 1,972 |
| Confirmed intentional mating contacts (strict orientation + radial + engagement) | 561 |
| Stock-relative contacts awaiting independent stock-reference audit | 1,411 |
| **Confirmed physical interferences (all tiers incl. grazing `<= 0.4 mm`)** | **0** (severe `>1.5 mm`: **0**, moderate `0.4–1.5 mm`: **0**, grazing `<=0.4 mm`: **0**) |

### Classifier Limitations

- Monotone-clear directional penetration depth measures the shortest single-axis translation across 18 candidate axes (6 world + 12 local part axes) that clears FCL overlap; on diagonal overlaps this upper-bounds true Euclidean penetration depth.
- Core-body meshes strip top LDraw stud primitives (stud*.dat) so legal stud-in-antistud seating is not miscounted as core interference; invalid stud orientations are audited separately in connectivity-audit.json.
- Containment detection uses ray-parity sampling against triangulated LDraw core meshes, which assumes locally closed shell surfaces around the tested points; thin open-backed plates rely on surface-straddle checks.
- Grazing contacts <= 0.4 mm are NOT automatically accepted as legal; every non-mating Kart-modified or cross-module contact is reported in confirmed_physical_interferences unless verified as an intentional mechanical mate.
- Unmodified stock-relative contacts are separated into stock_relative_contacts_awaiting_verification and audited independently in stock-reference-audit.json rather than assumed legal.

## Confirmed Physical Interferences by Section Pair (All Tiers)

| Section Pair | Pair Count | Max Penetration (mm) |
|---|---:|---:|

## Severe Interferences (`> 1.5 mm`, `0` pairs)

| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |
|---:|---|---|---|---|---|---|

## Moderate Interferences (`0.4 – 1.5 mm`, `0` pairs)

| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |
|---:|---|---|---|---|---|---|

## Grazing Interferences (`<= 0.4 mm`, `0` pairs — NOT auto-accepted)

| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |
|---:|---|---|---|---|---|---|

## Unmodified Stock-Relative Contacts (Top 15 of `1411` — audited in `stock-reference-audit.md`)

| Penetration (mm) | Section | Part A (`LDraw`) | Part B (`LDraw`) |
|---:|---|---|---|
| 9.23 | `mario-cap` | Original step source 1697 (#1697) (`4162.dat`) | Original step source 1737 (#1737) (`67329.dat`) |
| 9.23 | `mario-cap` | Original step source 1697 (#1697) (`4162.dat`) | Original step source 1702 (#1702) (`67329.dat`) |
| 8.00 | `mario-cap` | Original step source 1707 (#1707) (`3573.dat`) | Original step source 1765 (#1765) (`99207.dat`) |
| 8.00 | `mario-cap` | Original step source 1708 (#1708) (`3573.dat`) | Original step source 1765 (#1765) (`99207.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 132 (#132) (`99780.dat`) | Original step source 130 (#130) (`2436b.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 162 (#162) (`99780.dat`) | Original step source 192 (#192) (`2436b.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 182 (#182) (`99780.dat`) | Original step source 130 (#130) (`2436b.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 192 (#192) (`2436b.dat`) | Original step source 194 (#194) (`99780.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 705 (#705) (`93274.dat`) | Original step source 710 (#710) (`3010.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 749 (#749) (`3010.dat`) | Original step source 757 (#757) (`93274.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 1309 (#1309) (`3710.dat`) | Original step source 1316 (#1316) (`3573.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 1310 (#1310) (`3710.dat`) | Original step source 1316 (#1316) (`3573.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 1311 (#1311) (`86876.dat`) | Original step source 1312 (#1312) (`3573.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 1311 (#1311) (`86876.dat`) | Original step source 1316 (#1316) (`3573.dat`) |
| 7.90 | `front-bumper-shoulders` | Original step source 1312 (#1312) (`3573.dat`) | Original step source 1399 (#1399) (`86876.dat`) |
