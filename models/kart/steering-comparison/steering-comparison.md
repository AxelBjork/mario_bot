# Task A — Front Steering Geometry Engineering Comparison & Decision

## Explicit Recommendation: **ADOPT `+8.0 mm` Positive-Trail Configuration**

Moving the kingpin axis `+2` studs forward (`Z = 460 → 500 LDU`) and reversing the existing `42003` steering knuckles `180°` preserves the exact neutral wheel position (`Z = 480 LDU`), `224.0 mm` wheelbase, `184.0 mm` front track, `±25.00°` equivalent operating lock, and `−0.19°` Ackermann accuracy, while:

1. **Eliminating `−8.0 mm` negative mechanical trail** and replacing it with **`+8.0 mm` positive mechanical trail** (self-centering caster-trail geometry under forward rolling drag).
2. **Improving 33-pose swept front-wheel clearance** by **`+2.13 mm`** operating (`10.16 mm → 12.29 mm`) and **`+2.56 mm`** calibration (`9.23 mm → 11.79 mm`) with zero clashes.
3. **Reducing ordered parts consumption by 9 pieces** (`468 → 459` pcs from `docs/ordered-parts.xml`, zero shortfalls), freeing additional spares for the display/commissioning stand.
4. **Maintaining zero CAD/FCL defects** across the 213-piece standalone fixture, 2,063-piece integrated kart (`0` interferences across all tiers & containment; `1` physical component; `0` Cat D defects; `7/7` Cat C interfaces; `26/26` shaft bearings; `3/3` gear engagement checks; `0` wiring crossings), and all three front styling variants (`alt_a`, `alt_b`, `hybrid`).

### Concentric Zero-Trail Assessment (Rejected)

An inventory audit confirmed that **zero** concentric LEGO Technic steering hubs/yokes (`92909`, `11950`, `6571`, `23801`, `32184`) exist in either the donor LEGO 72037 set or the already ordered 570-piece inventory (`docs/ordered-parts.xml`). Fabricating a brick-built concentric yoke from leftover plates/liftarms would violate Design Priorities 1–4 (increased structural complexity, wider scrub radius, and higher joint backlash). Concentric zero-trail is therefore rejected.

## Quantitative Engineering Comparison

| Parameter | Baseline (`−8.0 mm` Negative Trail) | Adopted (`+8.0 mm` Positive Trail) | Notes / Delta |
|---|---:|---:|---|
| Kingpin axis `Z` / Wheel center `Z` | `460.0` / `480.0 LDU` | **`500.0` / `480.0 LDU`** | Neutral wheel position preserved |
| **Mechanical trail** | **`−8.0 mm`** (unstable sign) | **`+8.0 mm`** (self-centering sign) | **`+16.0 mm` improvement** |
| Lateral scrub radius | `20.0 mm` | `20.0 mm` | Unchanged (`|X_kp|=72 mm`, `|X_w|=92 mm`) |
| Nominal caster / static rake | `0.0°` / `+0.41°` | `0.0°` / `+0.41°` | Unchanged |
| Wheelbase / Front track | `224.0 mm` / `184.0 mm` | `224.0 mm` / `184.0 mm` | Preserved identically |
| Operating steering range (eq) | `±25.00°` (`±92.22°` motor) | `±25.00°` (`±92.22°` motor) | Identical transfer curve |
| Inner / Outer wheel @ `25.0°` eq | `29.88°` / `21.42°` (`−0.19°` Ack err) | `29.88°` / `21.42°` (`−0.19°` Ack err) | Identical Ackermann geometry |
| Physical hard stops (FCL verified) | `±97.75°` motor (`±26.83°` eq) | `±97.75°` motor (`±26.83°` eq) | `+1.83°` eq calibration reserve; `2.02 LDU` before toggle |
| Nominal turning radius (rear axle) | `480.4 mm` | `480.4 mm` | Unchanged |
| Acute transmission angle `μ` (neutral) | `63.43°` | `63.43°` | Identical 4-bar geometry |
| Acute transmission angle `μ` (op `±25°`) | `24.76°` inner / `87.46°` outer | `24.76°` inner / `87.46°` outer | Identical mechanical advantage (`2.95` @ op) |
| Acute transmission angle `μ` (hard stop) | `20.66°` inner / `88.66°` outer | `20.66°` inner / `88.66°` outer | Hard stop reacts into frame before toggle (`19.08 LDU`) |
| Swept wheel clearance (op / cal, 33 poses) | `10.16 mm` / `9.23 mm` (`0` hits) | **`12.29 mm` / `11.79 mm` (`0` hits)** | **`+2.13 mm` / `+2.56 mm` BETTER clearance** |
| Structural support & hard-stop frame | Dual 15L crossbars; pins on motor lower rail (`Z=470`) | Closed 4-layer `Z=500` crossbox (clamped via 5L axles); open-window double-`6541` pinion roof (`+2.4 mm` clearance); dual donor `32140` L-brackets (`Z=370`) | Eliminates single-pin accent beams; `+2.4 mm` pinion roof window; `0` interferences |
| Mechanical complexity (fixture / kart pcs) | `196` / `2,058` pcs | `213` / `2,063` pcs (`+5` kart pcs) | Localized front-frame change only |
| Ordered inventory (`docs/ordered-parts.xml`) | `468` / `570` pcs (`102` spares) | **`459` / `570` pcs (`111` spares)** | **`−9` ordered pieces** (uses donor `32140` L-beams & `32524` beams) |
| Exterior preservation | Accepted M3.1 Hybrid | 100% preserved (hood, bumper, shoulders, pods, column unchanged) | Zero exterior compromise |
| Anticipated directional stability | Rolling drag tends to amplify toe/backlash deflection (negative trail) | Rolling drag produces restoring torque toward straight-ahead (positive trail) | **Calculated geometry only — physical testing required** |
| Remaining physical uncertainties | Backlash, high-speed wander, steering motor hold torque | Real-world backlash under `20 mm` scrub radius, `32140` hard-stop bracket deflection under stall torque, PU cable flex/routing | **Must be validated during physical bench & driving commissioning** |

> **Important disclaimer:** All steering geometry, clearance, and stability findings above are verified in digital CAD/FCL only. No physical handling, backlash, or steering-response improvements are claimed without hardware bench and driving tests (`build_ready = false`, `fixture_bench_passed = false`).
