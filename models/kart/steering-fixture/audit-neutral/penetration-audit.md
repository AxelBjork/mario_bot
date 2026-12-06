# LEGO 72037 Integrated Kart — Full 196 × 196 BVH Penetration & Containment Audit

*(Read-only geometric audit; no model files were modified. Grazing contacts `<= 0.4 mm` are NOT auto-accepted.)*

## Executive Summary

- **Placements audited**: **196** (**19,110** unordered pairs; 0 pairs skipped)
- **3D R-tree broad-phase candidates**: `228` AABB-overlapping pairs (`> 0.10 mm` on all 3 axes)
- **Raw geometric intersections**: `179` (`179` core straddles + `0` containment hits)
- **LDCad shadow library**: `9b1131f` (`https://github.com/RolandMelkert/LDCadShadowLibrary.git`, `36/45` direct files + `10` manual metadata)
- **Runtime**: `4.09 s`

### Strict Contact Taxonomy

| Taxonomy Bucket | Pair Count |
|---|---:|
| Raw geometric intersections (straddle + containment) | 179 |
| Confirmed intentional mating contacts (strict orientation + radial + engagement) | 179 |
| Stock-relative contacts awaiting independent stock-reference audit | 0 |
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

## Unmodified Stock-Relative Contacts (Top 15 of `0` — audited in `stock-reference-audit.md`)

| Penetration (mm) | Section | Part A (`LDraw`) | Part B (`LDraw`) |
|---:|---|---|---|
