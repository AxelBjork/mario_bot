# LEGO 72037 RC V5 — Milestone 1: Architecture & Appearance Review

> **Release status**: `build_ready = false` (`physical_evidence_recorded = false`). This Milestone 1 package establishes the corrected original 72037 reference, evaluates packaging concepts, and presents the integrated V5 exterior/mechanical architecture for design review prior to Milestone 2 detailed CAD cleanup and Milestone 3 procurement/instruction generation.

---

## 1. Corrected Original LEGO 72037 Reference Audit & Renders

Audited the pinned 1,972-piece DBIX reconstruction (`72037-dbix-v3.ldr`) against the official 328-page LEGO 72037 building instructions (`build/72037/6580463.pdf`) and repaired six significant reconstruction defects in [stock_reference.py](file:///home/axelb/repos/mario_bot/ldraw/v5/stock_reference.py):

1. **Mario's cap (`L1701..L1771`, steps 691–696)**: Removed V4's over-rotated `40°` hack. Re-seated `L1731` (`5274.dat`) down its yellow 3L axle (`[0, -40, +70]` in `L1723` frame), centered and rotated `L1712` (`6957pr0002` M dome) onto the front studs of `L1734`/`L1735`/`L1733` (`-Z_local`), and closed the crown cleanly by `+32°` around `L1723.p`.
2. **Cap dome print (`e6523150_v5.dat`)**: Fixed the upside-down M reprojection in V4's `e6523150.dat` by mapping `+Z_badge -> -Z_dome` in [generate_prints.py](file:///home/axelb/repos/mario_bot/ldraw/v5/generate_prints.py).
3. **Hood M emblem (`L1464`, `7212p01.dat`)**: Removed V4's `rotation(Y, 180)` which flipped the M upside down, centered `x = 0`, and lifted `+9 LDU` along its outward normal so zero red studs poke through. Also raised `L1425`/`L1433` (`6970.dat`) from below the front bumper up into the hood underside.
4. **Front steering track rods (`L743`, `L771`, `32005.dat`, step 66)**: Corrected DBIX's downward `+Y` rotation and `-100 LDU` shift so both 6M track rods connect `[±40, -149.7, -356]` horizontally out to `[±140, -149.7, -356]`.
5. **Central chassis 11M beams (`L770`, `L786`, `64290.dat`, step 37)**: Corrected DBIX's downward `+Y` orientation and off-center `x = +60/+120` placement into longitudinal `Z` rails at `x = ±30, y = -123.4, z = -240`.
6. **Exhaust half-cylinders & wheel prints (`L872/874/887/890`, `e6523148_v5`, `e6523149_v5`, `e6559604_v5`)**: Centered all four `24593` halves onto the `60474..79850` exhaust axis and added native print overlays for front/rear yellow hubcaps and exhaust yellow racing stripes.

- Corrected reference MPD: [72037-stock-v5-ref.mpd](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/stock/72037-stock-v5-ref.mpd)
- Corrected renders: [stock-front-3q.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/stock-front-3q.png), [stock-rear-3q.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/stock-rear-3q.png), [stock-left-profile.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/stock-left-profile.png), [stock-nomario-front-3q.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/stock-nomario-front-3q.png)

---

## 2. Original 72037 Assembly Decomposition (1,972 Pieces Reconciled)

All 1,972 original pieces reconcile cleanly with zero duplicates and zero orphans (795 Mario across `mario-body` 436 / `mario-head` 266 / `mario-cap` 93, 65 `display-stand`, 1 `brick-separator`, and 1,111 kart pieces across 15 editable subassemblies in [decomposition.json](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/stock/decomposition.json)):

| Original Subassembly | Pieces | Official Steps | Size (mm, W×H×L) | Key Interfaces & RC Conflicts |
|---|---:|---|---|---|
| `original-structural-chassis` | 195 | Bags 1–2, steps 1–42, 74–95 | 145 × 93 × 248 | 2-stud central channel (20 mm) too narrow for BuWizz 3.0 Pro (32 mm); blocks rear cages & 88013. |
| `internal-mounting-structures` | 6 | Bags 1–3, steps 16–36, 95–115 | 64 × 24 × 104 | SNOT pins/brackets inside V4 chassis rail footprint. |
| `front-axle` | 48 | Bag 2, steps 43–65, 72–73 | 168 × 92 × 128 | 144 mm stock WB, single-shear kingpins, no servo stops. |
| `original-steering-mechanism` | 28 | Bag 2, steps 66–71 | 120 × 50 × 72 | Manual 5M bellcrank + 6M track rods; occupies 88013 / V4 tie-bar envelope. |
| `steering-wheel-and-column` | 9 | Bag 7, steps 246–252 | 39 × 80 × 102 | 2741 wheel at ~29°; lower shaft conflicts with 88013 unless coupled via U-joint. |
| `red-front-hood` | 133 | Bag 7, steps 253–305 | 150 × 96 × 110 | Signature curved nose + 7212p01 emblem; needs longitudinal extension & clearance over 88013. |
| `white-front-shoulders` | 27 | Bag 8, steps 338–358 | 152 × 32 × 53 | Mounted on bumper top; clips ±25° 184 mm-track front wheels unless widened & shifted forward. |
| `blue-lower-bumper` | 165 | Bag 8, steps 306–337 | 150 × 90 × 93 | Rounded nose wraparound; requires ~2-stud widening and center bridge. |
| `left-side-pod` | 110 | Bag 6, steps 180–212 | 68 × 45 × 68 | Outboard red-white-blue pod; must shift outboard of chassis rails and lengthen. |
| `right-side-pod` | 110 | Bag 6, steps 213–245 | 68 × 45 × 68 | Symmetric right pod; must shift outboard and lengthen. |
| `cockpit-and-seat` | 40 | Bag 1 & 3–4, steps 25–27 | 96 × 61 × 48 | Low seat floor drops into BuWizz hub zone; curved bolsters & backrest reusable above hub. |
| `rear-axle` | 127 | Bags 1–4, steps 96–140 | 192 × 45 × 56 | Solid 1-piece rear axle + red brake hubs; incompatible with dual independent motors. |
| `engine-housing` | 72 | Bag 4, steps 141–158 | 96 × 60 × 50 | Black/dark-gray engine block; must widen/raise over V4 cages with USB-C hatch. |
| `exhaust-assemblies` | 29 | Bag 5, steps 159–179 | 135 × 62 × 112 | Angled twin exhausts (`24593pr0014`); mount points widen slightly with 208 mm rear track. |
| `wheel-assemblies` | 12 | Bag 9, steps 359–374 | 193 × 70 × 206 | 4 tyres, rims, printed yellow hubcaps; retained unchanged. |

---

## 3. Existing V4 Mechanical Module Assessment

Evaluated in [concepts.py](file:///home/axelb/repos/mario_bot/ldraw/v5/concepts.py) and [concept-comparison.json](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/concept-comparison.json):

- **V4 `drive-left` & `drive-right` (RETAINED)**: Fixed 3:1 (8T `10928` : 24T `3648b`, 40 LDU center distance), 24 mm bearing span, 16 mm wheel overhang, 208 mm rear track, verified slower rounded-tip BuWizz motor sockets (`v31.py`). Adapted in V5 by adding overhead engine crossbeams and side pod/fender mounts.
- **V4 `TrackAxle` front wheel-ends, kingpins, Ackermann arms & mechanical stops (RETAINED); vertical `88013` tower (REPLACED)**: Retains 184 mm front track, 20 mm scrub radius, guarded ±25° equivalent steering (~481 mm turning radius), and ≥6° mechanical stop reserve. The tall vertical left-kingpin `88013` tower (`-180, -140, 460`) destroyed nose aesthetics and is replaced by a low tilted centerline `88013` hidden completely inside the red hood.
- **V4 `BuWizz 3.0 Pro` cradle & `technic-chassis` (ADAPTED)**: Retains lowered central hub (`z = 260, y = -22`) and `x = ±100` longitudinal rails, adding lateral pod sleepers, a left-side-accessible power-button push-rod (`x = -20..-110, z = 260`), and a single removable rear engine hatch for USB-C charging.

---

## 4. Dual-Concept Packaging Comparison (Concept A vs Concept B)

| Metric | Concept A — Modified Original (Rear-Engine) | Concept B — Hybrid V4-Mechanical + Expanded Bodywork (Selected) |
|---|---:|---:|
| Wheelbase | 192.0 mm | 224.0 mm |
| Front / Rear track | 168.0 / 176.0 mm | 184.0 / 208.0 mm |
| Rear overhang behind axle | 40.0 mm (motors protrude 100+ mm behind axle) | 32.0 mm (motors forward of axle inside wheelbase) |
| Electronics vs Mario crossings | 0 | 0 |
| Rear drivetrain validation | Unvalidated; discards V4 3:1 cages | Reuses V4 validated 3:1 cages, 24 mm span, slower sockets |
| Static CG & handling balance | >65% rear static load; wheelie/understeer risk | ~51% rear static load (balanced, V4 baseline) |
| Exhaust / Engine impact | Motors directly displace rear engine & twin exhausts | Motors fit ahead of engine block; twin exhausts preserved |
| Disassembly depth | Requires gutting rear axle & frame core | Preserves modular rear cages & original exterior shells |

Visual comparison: [concept-a-vs-b.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/concept-a-vs-b.png)

---

## 5. Bodywork Expansion Strategy

Rather than building symbolic Technic panels, [v5_model.py](file:///home/axelb/repos/mario_bot/ldraw/v5/v5_model.py) directly imports and adapts the authentic sculpted original 72037 exterior assemblies:
- **`front-hood` (148 pcs)**: Reuses the 131-piece sculpted original `red-front-hood` (with upright `7212p01` M emblem and white trim) shifted over the low tilted centerline `88013`, extended rearward along the `-28.9°` hood plane with matching red plates/flanks and white trim rails, plus red lower cheek bricks concealing the `88013` cradle.
- **`front-bumper-shoulders` (199 pcs)**: Splits and widens the original `blue-lower-bumper` + `white-front-shoulders` outboard (`±26 LDU`) and forward (`+112 LDU`) around the 184 mm front track, bridged at the center with full-height blue curved bows (`15068`/`3001`) and white top plates/tiles.
- **`left-pod` & `right-pod` (124 pcs each)**: Reuses the full 110-piece sculpted original pods shifted outboard (`±28 LDU`) clear of the chassis rails and lengthened fore (`z = 295`) and aft (`z = 95`) with matching blue sills, white belt stripes, and red curved bows (`15068`/`11477`).
- **`cockpit` (55 pcs)**: Retains the authentic black curved seat bolsters & backrest anchored above the BuWizz cradle, plus a smooth dark-gray forward floor deck.
- **`rear-engine` (81 pcs) & `exhaust-assemblies` (29 pcs)**: Repositions the original `engine-housing` over the V4 cages with side cheek skirts, top motor cage covers, red rear brake fenders, a flush rear blue/white valance under the trans-orange tail light, a single removable top service hatch for USB-C access, and the **full-size original twin exhausts** mounted symmetrically on the wider engine sides.

---

## 6. Functional Steering Wheel Concept

Verified in [v5-steering-linkage-closeup.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-steering-linkage-closeup.png) and `validation-m1.json`:
- **Drive train**: Tilted centerline `88013` (`(0, -56, 480)` at `22°`) drives a primary shaft carrying a `12T` bevel (`6589`) meshing with a vertical `12T` bevel (`32270`) + `12T` spur pinion (`10928`) engaging a `1x4` rack (`3743`) bolted onto the V4 Ackermann `tie_backbone` (`z = 420`).
- **Steering wheel coupling**: Rearward of the `12T` bevel, the primary shaft enters a genuine LEGO Universal Joint (`61903.dat`) at `(0, -81.5, 417)`, driving an 8M axle (`3707.dat`) supported by a pinned `6536` upper bearing collar (`32524` tower + `32525` crossbar) up to the retained `2741` steering wheel at Mario's hands (`(0, -230.6, 336.4)`).
- **Kinematics & sign check**: Confirmed via FCL/vector transform that a `+25°` right turn rotates the `2741` steering wheel **`+25.0°` clockwise** when viewed from Mario's seat looking forward (`+Z`).

---

## 7–10. Complete Vehicle, No-Mario, Mechanical & Matched Comparison Renders

- **Matched Original vs V5 (with Mario)**: [comparison-with-mario.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/comparison-with-mario.png)
- **Matched Original vs V5 (without Mario)**: [comparison-without-mario.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/comparison-without-mario.png)
- **Original vs V4 Product vs V5**: [comparison-v4-vs-v5.png](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/comparison-v4-vs-v5.png)
- **V5 Complete (with Mario)**: [front-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-front-3q.png) · [rear-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-rear-3q.png) · [left-profile](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-left-profile.png) · [right-profile](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-right-profile.png) · [front](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-front.png) · [rear](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-rear.png) · [top](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-top.png) · [underside](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-underside.png)
- **V5 Without Mario**: [front-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-nomario-front-3q.png) · [rear-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-nomario-rear-3q.png) · [left-profile](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-nomario-left-profile.png) · [top](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-nomario-top.png)
- **V5 Mechanical Packaging**: [front-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-mech-front-3q.png) · [rear-3q](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-mech-rear-3q.png) · [left-profile](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-mech-left-profile.png) · [top](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-mech-top.png) · [steering-closeup](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/renders/v5-steering-linkage-closeup.png)

---

## 11. Original-to-V5 Assembly Retention Map

| Original Subassembly | Classification | V5 Role & Notes |
|---|---|---|
| Mario figure (`mario-body`, `head`, `cap`) | **Retained unchanged** (795 pcs) | Lifted intact onto elevated V5 seat (`y_offset = -67.5 LDU, z_offset = +20 LDU`). |
| `wheel-assemblies` | **Retained unchanged** (12 pcs) | Original 4 tyres, rims, and printed yellow hubcaps mounted on V4 axles. |
| `exhaust-assemblies` | **Retained but repositioned** (29 pcs) | Removed as twin intact assemblies; mounted symmetrically onto wider rear engine. |
| `red-front-hood` | **Expanded using additional pieces** | Core 131-pc sculpted hood retained intact; rearward extension & cheek skirts added. |
| `white-front-shoulders` | **Expanded using additional pieces** | Left/right shoulders widened `±26 LDU` and bridged at center. |
| `blue-lower-bumper` | **Expanded using additional pieces** | Left/right rounded bumper halves widened `±26 LDU` with full-height center filler. |
| `left-side-pod` & `right-side-pod` | **Expanded using additional pieces** | Intact 110-pc pods shifted outboard `±28 LDU` with fore/aft matching extensions. |
| `engine-housing` | **Expanded using additional pieces** | Repositioned over V4 cages with side skirts, motor covers & USB-C top hatch. |
| `steering-wheel-and-column` | **Retained with internal modifications** | Original `2741` wheel + upper support reused; coupled to `88013` via `61903` U-joint. |
| `cockpit-and-seat` | **Partially reconstructed** | Curved black seat bolsters/backrest retained; floor rebuilt above BuWizz cradle. |
| `original-structural-chassis` & `internal-mounting-structures` | **Replaced** | Replaced by V4 pinned Technic longitudinal rails + transverse sleepers (donor plates/bricks reused). |
| `front-axle` & `original-steering-mechanism` | **Replaced** | Replaced by V4 double-supported Ackermann front axle + centerline `88013` bevel/rack drive. |
| `rear-axle` | **Replaced** | Replaced by V4 independent dual 3:1 rear gearbox cages (retaining red rear fender styling). |
| `display-stand` | **Removed** (kept aside) | Set aside intact at conversion start. |

---

## 12. Preliminary Conversion Sequence (Starting from Assembled Original 72037)

1. **Stage 1 — Original Vehicle Preparation**: Lift complete 795-pc Mario figure intact from `3032` seat deck (step 419); lift kart off 65-pc `display-stand` (step 418).
2. **Stage 2 — Detach Reusable Exterior Modules**: Detach twin `exhaust-assemblies` (Bag 5, steps 159–179); detach `blue-lower-bumper` & `white-front-shoulders` (Bag 8, steps 306–358); unhinge `red-front-hood` (Bag 7, steps 253–305) and remove `2741` steering wheel/column (steps 246–252); detach `left-side-pod` & `right-side-pod` intact (Bag 6, steps 180–245); detach `engine-housing` (Bag 4, steps 141–158) and `cockpit-and-seat` bolsters; remove all 4 `wheel-assemblies` (Bag 9, steps 359–374).
3. **Stage 3 — Disassemble & Harvest Donor Chassis**: Disassemble `rear-axle`, `front-axle`, `original-steering-mechanism`, and `original-structural-chassis` (Bags 1–3, steps 1–140) into sorted trays for reuse in V5 mounts.
4. **Stage 4 — Build & Integrate RC Mechanical Core**: Assemble V4 `drive-left` & `drive-right` 3:1 cages with BuWizz motors (slower rounded-tip socket rearward), `technic-chassis` longitudinal rails, lowered `BuWizz 3.0 Pro` cradle + left-side power-button lever, V4 `front-frame` + Ackermann wheel-ends, and tilted centerline `88013` + `12T` bevel/rack + `61903` U-joint steering column. Route PF/PU cables through center channel before closing decks.
5. **Stage 5 — Unbodied Bench Commissioning**: Spin rear wheels off bench, confirm slower motor outputs and forward polarity, center `88013` and verify ±15° initial / ±25° guarded Ackermann range and synchronized CW right-turn `2741` wheel rotation.
6. **Stage 6 — Expand & Reinstall Original-Derived Bodywork**: Mount widened `front-bumper-shoulders`, extended `red-front-hood`, extended `left-pod`/`right-pod`, `cockpit` seat deck & bolsters, `rear-engine` cowling (leaving USB-C top hatch removable), and retained twin `exhaust-assemblies`.
7. **Stage 7 — Final Assembly**: Install original `wheel-assemblies`, seat Mario onto cockpit deck, verify wheel lock clearance, power-button lever operation, and USB-C hatch access.

---

## 13. Remaining Integration Conflicts (Milestone 2 Scope)

Tracked un-suppressed in [validation-m1.json](file:///home/axelb/repos/mario_bot/models/72037-rc-v5-m1/validation-m1.json):
1. **Steered wheel sweep at ±25° (`8` pairs at `-25°`, `10` pairs at `+25°`; `0` pairs at `0°`)**: Trailing rear corner of the white front shoulders (`L753..755`, `L702`, `L1395..1402`) and front corner of `right front-ext blue sill base` graze the inner edge of the steered front tyre at full ±25° lock. In Milestone 2, trim/chamfer those shoulder rear corners by 1 stud (`20 LDU`) and move `front-ext` back `10–15 LDU`.
2. **Drive motor flanks vs inner pod flanges (`14` pairs) & `88013` vs `cockpit forward floor plate` (`3` pairs)**: Inner stock brackets inside `left-pod`/`right-pod` (`L219/264/265/269/1006`, `L87/240/241/248/1016`) and `cockpit bolster bridge` overlap the outer BuWizz drive motor casings, and the rear plug of `88013` (`z = 600`? no, `z = 330..390` behind `front_pivot_z`) grazes the `cockpit forward floor plate` at `z = 385`. In Milestone 2, strip those obsolete internal SNOT flanges from the donor pods and notch/shorten the cockpit forward floor deck around `88013`.
3. **Ground clearance (`9.24 mm` at `L89` vs V4 baseline `10.45 mm`)**: One lowest stock bumper/pod bracket (`L89`) sits `1.2 mm` lower than V4's chassis clearance; raise pod sill bottom by 1 plate (`3.2 mm`) in Milestone 2 to restore ≥10.45 mm.
4. **Physical cable routing & strain relief**: Explicit BuWizz 3.0 Pro PF/PU lead fillets, bend-radius boxes, and restraint clips will be modeled and FCL-verified in Milestone 2 alongside full LDraw pin-seat audits and Rust `kart-sim` mass/CG updates.

---

## 14. Recommended Architecture & Quantified Trade-Offs

- **Recommendation**: Proceed to **Milestone 2** with **Concept B (Hybrid V4-Mechanical + Expanded Original Bodywork)**.
- **Retained V4 performance baseline**: `224 mm` wheelbase, `184 mm` front track, `208 mm` rear track, `±25°` guarded Ackermann steering (~`481 mm` nominal turning radius), `20 mm` scrub radius, `3:1` independent rear drive, `24 mm` bearing span, `16 mm` wheel overhang.
- **Trade-offs vs Stock 72037 & V4**: Wheelbase expands `+80 mm` (`144 -> 224 mm`) and overall bounding envelope reaches `268.8 × 230.3 × 377.2 mm` (`1,856` CAD placements) to preserve full sculpted original-derived bodywork, balanced ~51% rear weight distribution, a real U-joint-coupled steering wheel, and non-invasive power/USB-C access.
