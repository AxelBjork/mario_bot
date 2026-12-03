# LEGO 72037 Integrated Kart — Full 1,996 × 1,996 BVH Penetration & Containment Audit

*(Read-only geometric audit; no model files were modified. Grazing contacts `<= 0.4 mm` are NOT auto-accepted.)*

## Executive Summary

- **Placements audited**: **1,996** (**1,991,010** unordered pairs; 0 pairs skipped)
- **3D R-tree broad-phase candidates**: `5,153` AABB-overlapping pairs (`> 0.10 mm` on all 3 axes)
- **Raw geometric intersections**: `2,015` (`2,015` core straddles + `0` containment hits)
- **LDCad shadow library**: `9b1131f` (`https://github.com/RolandMelkert/LDCadShadowLibrary.git`, `156/241` direct files + `17` manual metadata)
- **Runtime**: `6.62 s`

### Strict Contact Taxonomy

| Taxonomy Bucket | Pair Count |
|---|---:|
| Raw geometric intersections (straddle + containment) | 2,015 |
| Confirmed intentional mating contacts (strict orientation + radial + engagement) | 532 |
| Stock-relative contacts awaiting independent stock-reference audit | 1,483 |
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

## Unmodified Stock-Relative Contacts (Top 15 of `1483` — audited in `stock-reference-audit.md`)

| Penetration (mm) | Section | Part A (`LDraw`) | Part B (`LDraw`) |
|---:|---|---|---|
| 10.32 | `mario-cap` | Original step source 1697 (#1697) (`4162.dat`) | Original step source 1702 (#1702) (`67329.dat`) |
| 10.32 | `mario-cap` | Original step source 1697 (#1697) (`4162.dat`) | Original step source 1737 (#1737) (`67329.dat`) |
| 8.00 | `mario-cap` | Original step source 1702 (#1702) (`67329.dat`) | Original step source 1707 (#1707) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1704 (#1704) (`3573.dat`) | Original step source 1705 (#1705) (`32952.dat`) |
| 8.00 | `mario-cap` | Original step source 1709 (#1709) (`3573.dat`) | Original step source 1710 (#1710) (`32952.dat`) |
| 8.00 | `mario-cap` | Original step source 1713 (#1713) (`32952.dat`) | Original step source 1714 (#1714) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1717 (#1717) (`32952.dat`) | Original step source 1718 (#1718) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1737 (#1737) (`67329.dat`) | Original step source 1741 (#1741) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1702 (#1702) (`67329.dat`) | Original step source 1704 (#1704) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1702 (#1702) (`67329.dat`) | Original step source 1709 (#1709) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1704 (#1704) (`3573.dat`) | Original step source 1708 (#1708) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1707 (#1707) (`3573.dat`) | Original step source 1709 (#1709) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1714 (#1714) (`3573.dat`) | Original step source 1737 (#1737) (`67329.dat`) |
| 8.00 | `mario-cap` | Original step source 1714 (#1714) (`3573.dat`) | Original step source 1741 (#1741) (`3573.dat`) |
| 8.00 | `mario-cap` | Original step source 1718 (#1718) (`3573.dat`) | Original step source 1740 (#1740) (`3573.dat`) |
