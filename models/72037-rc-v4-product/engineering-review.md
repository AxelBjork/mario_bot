# 72037 V4 Track Edition product review

Product candidate on the 224 mm wheelbase, 184 mm front track and 208 mm rear
track. The two independent rear drive cages and fixed 8T/24T transmissions use
the frozen Milestone C mechanical layout. [Geometry audit](validation.json)

## Original LEGO reference

The stock editable model reconciles **1,972 explicit pieces** to the official
inventory, including all **795 explicit Mario pieces**. Geometry comes from
the Craftmatic DBIX V3 conversion, individually reconciled to LEGO catalogue
elements and checked against the official manual. The converter omitted one
nose mould and had exploded wheel, lid and emblem placements. The stock
reference restores all twelve wheel and cap positions, a centred emblem, and
the real 7256 nose. The imported shell and articulation fit are still under
review. The model preserves exact printed identities in the placement BOM.

- Original display stand, chassis, steering wheel, side pods, hood, Mario
  body, head and hat are separate editable sections.
- The eye projection uses the official catalogue art registered to the 87079
  mould. The cap projection reuses the LDraw M emblem on the 6957 stock mould.
  Visual projection and shape-source limitations are explicit in the report.

[Stock MPD](stock/72037-stock.mpd) · [Inventory](stock/stock-inventory.csv) · [Source and attribution](../../ldraw/track72037/product/reference/SOURCES.md)

## Steering and styling decisions

Milestone C's Ackermann linkage remains the selected axle. The two alternate
hole positions and the inboard keyed-end candidate were checked with actual
axle pieces. The longer parallel tie is mechanically promising but has
parallel wheel angles and lacks stops for its new wheel-interference limits.
The short parallel linkage fouls the motor tower just above 26°. The inboard
keyed alternative reaches the limit of compatible axle-pin and tie seating.
Retain guarded **±25° equivalent** and commission at **±15°**. The guarded
rear-midpoint turning radius remains about **481 mm**. The selected stack
retains 20 mm scrub radius.

The donor hood concept retained the full sculpted donor section but introduced
164 neutral crossings in this compact
layout. It also placed the stock model's protruding nose under the new
column. The selected shell has a curved red bonnet, printed red M, white
belt line, enclosed blue pod bases, detachable twin exhausts and a
front-mounted steering motor fascia. Its geometry meets the old frame by stud
or pin location. The decorative steering wheel is carried by a keyed sleeve
at the front of the cockpit and sits near Mario's original hand positions.

[Styling comparison](exterior-decisions.json) · [Steering comparison](steering-study.json) · [CAD renders](renders/comparison.png)

## CAD fit and estimates

| Item | Result |
|---|---:|
| Tested steering poses | 32 |
| Mechanical or body crossing pairs | 0 |
| Static and moving figure crossing pairs | 0 |
| Mario base stud positions | 24 |
| Nominal minimum clearance | 10.45 mm |
| Estimated total mass | 1.020 kg |
| Estimated CG height | 80.1 mm |
| Estimated rear static load | 51.2% |
| Estimated yaw inertia | 0.00865 kg·m² |
| Estimated lateral tip threshold | 1.19 g |

The 795 figure bricks contribute individually to the estimate. The vehicle
mass and payload are model estimates. Connector approach is checked with the
figure and seat plates removed. Confirm lead lengths, bend radii, strain
relief, airflow, and retention on the physical prototype.

## Tight-track simulation

The half-metre curves use the same Rust motor, surface and latency assumptions
for each design. The results describe the bicycle plant and its controller.
The open-loop alternative requires no hardware acceptance.

| Model | Status | Tracking RMSE (mm) | Peak per-motor current (A) | Time near full steering |
|---|---|---:|---:|---:|
| V3.1 shared | stalled | 6.2 | 0.42 | 5.1% |
| V4 C shared | completed | 7.9 | 0.45 | 39.4% |
| V4 product shared | completed | 7.9 | 0.44 | 39.4% |
| V4 product open loop | completed | 7.9 | 0.39 | 39.4% |

[Mass properties](mass-properties.json) · [Driving results and swept boundaries](driving-comparison.json)

## Procurement and release gates

The editable product allocates 204 additional
mechanical pieces in 49 candidate buying lines. Counts
exclude the four powered items. Upgrades beyond existing prototype buys are
83 from V3.1 and 57
from V4 Milestone C. Colours are fixed for visible product panels.
The wanted list is a review export and procurement remains provisional.

- Confirm imported original internal figure contacts and fully closed cap seating against the official step 695.
- Finish and audit the native cap, ear, glove, hubcap and exhaust print registration. The placement BOM already preserves their actual identities.
- Confirm mechanical electrical lead restraint and any remaining service-path limitations on the candidate layout.

- Physical assembly, steering calibration and driving evidence are pending.
- Digital release remains open and `build_ready=false`.

[Construction guide](72037-v4-product-assembly.pdf) · [Placement-level vehicle BOM](vehicle-inventory.csv) · [Commissioning](commissioning.md)
