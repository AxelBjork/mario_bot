# Combined Inventory Reconciliation — Final Kart (+8.0 mm Trail) + Adapted 72037 Stand

## Executive Summary

| Pool | Available | Allocated to Final Kart | Allocated to Stand | Remaining Spares | Unfulfilled |
|---|---:|---:|---:|---:|---:|
| Original LEGO 72037 (`stock-inventory.csv`) | 1972 | 1600 | 62 | 310 | **0** |
| Ordered additional parts (`docs/ordered-parts.xml`) | 570 | 459 | 30 | 81 | **0** |
| RC Electronics (BuWizz 3.0 Pro, 2× BuWizz Motor, 88013) | 4 | 4 | 0 | 0 | **0** |
| **Total** | **2546** | **2063** | **92** | **391** | **0** |

## Choose one rack pivot configuration

The main ledger and MPDs show A. B returns two donor 32062 axles and four ordered 4265c half bushes, then uses two spare tan 32002 pins (colour 2). Both keep the two outer arm pins. Reuse the temporary fixture in the kart.

| Pivot | Kart | Kart donor | Kart order | Electronics | Donor left | Order left | Tan 32002 left | 4265c left | Fits with stand |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A | 2063 | 1600 | 459 | 4 | 310 | 81 | 2 | 3 | True |
| B | 2059 | 1598 | 457 | 4 | 312 | 83 | 0 | 7 | True |

Select at the bench after testing seating, free rotation, pullout resistance and rack movement. Neither option has been physically validated.

## Contingency Impact vs. Previous Baseline Kart

- Previous baseline kart (`−8.0 mm` trail) consumed **468** of 570 ordered pieces (leaving **102** spares).
- Adopted `+8.0 mm` positive-trail kart consumes **459** ordered pieces (**-9 pcs** fewer than baseline, freeing 9 additional spares for the stand).
- Adapted 72037 display & commissioning stand (92 pcs) consumes **62** unused donor 72037 pieces + **30** ordered contingency spares.
- Net combined consumption leaves **81 ordered contingency spares** and **310 unused donor 72037 pieces** with **zero unfulfilled requirements** and **zero double allocations**.

## Ordered Additional Parts Ledger (`docs/ordered-parts.xml`)

| BL Part ID | BL Color | Ordered | Final Kart | Stand | Remaining Spare |
|---|---:|---:|---:|---:|---:|
| `10928` | 85 | 4 | 3 | 0 | 1 |
| `11477` | 1 | 7 | 6 | 0 | 1 |
| `11477` | 5 | 12 | 11 | 0 | 1 |
| `11477` | 7 | 2 | 2 | 0 | 0 |
| `11477` | 11 | 3 | 3 | 0 | 0 |
| `15068` | 1 | 11 | 10 | 0 | 1 |
| `15068` | 5 | 13 | 12 | 0 | 1 |
| `15068` | 7 | 2 | 2 | 0 | 0 |
| `15068` | 11 | 10 | 9 | 0 | 1 |
| `15100` | 11 | 16 | 16 | 0 | 0 |
| `15573` | 11 | 12 | 8 | 0 | 4 |
| `2780` | 11 | 95 | 69 | 10 | 16 |
| `3001` | 7 | 4 | 4 | 0 | 0 |
| `3002` | 7 | 2 | 2 | 0 | 0 |
| `3004` | 11 | 5 | 3 | 0 | 2 |
| `3005` | 11 | 11 | 7 | 0 | 4 |
| `3008` | 5 | 2 | 2 | 0 | 0 |
| `3010` | 1 | 2 | 2 | 0 | 0 |
| `3020` | 1 | 2 | 2 | 0 | 0 |
| `3020` | 7 | 2 | 2 | 0 | 0 |
| `3020` | 11 | 4 | 2 | 2 | 0 |
| `3021` | 5 | 3 | 3 | 0 | 0 |
| `3021` | 11 | 11 | 9 | 2 | 0 |
| `3021` | 85 | 1 | 1 | 0 | 0 |
| `3022` | 5 | 2 | 2 | 0 | 0 |
| `3022` | 11 | 10 | 8 | 0 | 2 |
| `3023` | 7 | 2 | 2 | 0 | 0 |
| `3031` | 5 | 2 | 2 | 0 | 0 |
| `3032` | 1 | 2 | 2 | 0 | 0 |
| `3034` | 5 | 2 | 2 | 0 | 0 |
| `3036` | 11 | 1 | 1 | 0 | 0 |
| `3069` | 11 | 6 | 4 | 2 | 0 |
| `3070` | 86 | 2 | 2 | 0 | 0 |
| `32002` | 2 | 4 | 2 | 0 | 2 |
| `32056` | 85 | 5 | 0 | 4 | 1 |
| `32062` | 5 | 4 | 1 | 0 | 3 |
| `32063` | 11 | 5 | 3 | 0 | 2 |
| `32065` | 1 | 1 | 1 | 0 | 0 |
| `32065` | 11 | 2 | 1 | 0 | 1 |
| `32073` | 86 | 6 | 4 | 0 | 2 |
| `32140` | 11 | 3 | 3 | 0 | 0 |
| `32192` | 85 | 1 | 1 | 0 | 0 |
| `32209` | 85 | 3 | 2 | 0 | 1 |
| `32278` | 11 | 4 | 3 | 0 | 1 |
| `32316` | 11 | 8 | 6 | 0 | 2 |
| `32523` | 11 | 18 | 18 | 0 | 0 |
| `32524` | 11 | 7 | 6 | 0 | 1 |
| `32525` | 11 | 4 | 2 | 0 | 2 |
| `3623` | 1 | 1 | 1 | 0 | 0 |
| `3648` | 85 | 3 | 2 | 0 | 1 |
| `3705` | 5 | 6 | 4 | 0 | 2 |
| `3705` | 11 | 1 | 1 | 0 | 0 |
| `3706` | 11 | 6 | 4 | 0 | 2 |
| `3707` | 5 | 4 | 2 | 0 | 2 |
| `3710` | 85 | 2 | 2 | 0 | 0 |
| `3713` | 5 | 16 | 11 | 0 | 5 |
| `3738` | 3 | 1 | 0 | 0 | 1 |
| `3738` | 11 | 1 | 1 | 0 | 0 |
| `3743` | 11 | 2 | 1 | 0 | 1 |
| `3795` | 7 | 2 | 2 | 0 | 0 |
| `39793` | 85 | 4 | 4 | 0 | 0 |
| `40490` | 11 | 12 | 12 | 0 | 0 |
| `41239` | 11 | 8 | 8 | 0 | 0 |
| `42003` | 85 | 3 | 2 | 0 | 1 |
| `4265c` | 86 | 55 | 44 | 8 | 3 |
| `43857` | 85 | 13 | 11 | 0 | 2 |
| `4519` | 11 | 3 | 1 | 2 | 0 |
| `54200` | 11 | 2 | 2 | 0 | 0 |
| `60484` | 11 | 2 | 2 | 0 | 0 |
| `63864` | 1 | 1 | 1 | 0 | 0 |
| `6536` | 11 | 5 | 2 | 0 | 3 |
| `6541` | 11 | 9 | 9 | 0 | 0 |
| `6558` | 7 | 36 | 32 | 0 | 4 |
| `89678` | 85 | 30 | 28 | 0 | 2 |
| `93273` | 5 | 2 | 2 | 0 | 0 |

## Stand-Specific Inventory Allocation (`stand-inventory.csv`)

| LDraw | BL ID | Description | Color | Source | Qty |
|---|---|---|---|---|---:|
| `2431.dat` | `2431` | 1 × 4 flat tile | Black | `donor_72037_unused_pool` | 2 |
| `2431.dat` | `2431` | 1 × 4 flat tile | Medium Stone Grey | `donor_72037_unused_pool` | 2 |
| `26603.dat` | `26603` | 2 × 3 flat tile | Medium Stone Grey | `donor_72037_unused_pool` | 6 |
| `2730.dat` | `2730` | Technic brick 1 × 10 | Dark Stone Grey | `donor_72037_unused_pool` | 2 |
| `3010.dat` | `3010` | 1 × 4 brick | Black | `donor_72037_unused_pool` | 4 |
| `3020.dat` | `3020` | 2 × 4 plate | Dark Stone Grey | `donor_72037_unused_pool` | 1 |
| `3032.dat` | `3032` | 4 × 6 plate | Medium Stone Grey | `donor_72037_unused_pool` | 4 |
| `3035.dat` | `3035` | 4 × 8 plate | Medium Stone Grey | `donor_72037_unused_pool` | 3 |
| `30357.dat` | `30357` | 3 × 3 quarter-circle plate | Dark Stone Grey | `donor_72037_unused_pool` | 4 |
| `3069b.dat` | `3069` | 1 × 2 smooth tile | Medium Stone Grey | `donor_72037_unused_pool` | 2 |
| `32531.dat` | `32531` | Technic brick frame 4 × 6 | Medium Stone Grey | `donor_72037_unused_pool` | 2 |
| `32532.dat` | `32532` | Technic brick frame 6 × 8 | Black | `donor_72037_unused_pool` | 1 |
| `3623.dat` | `3623` | 1 × 3 plate | Medium Stone Grey | `donor_72037_unused_pool` | 1 |
| `3666.dat` | `3666` | 1 × 6 plate | Dark Stone Grey | `donor_72037_unused_pool` | 2 |
| `37352.dat` | `37352` | 1 × 2 curved slope brick | Black | `donor_72037_unused_pool` | 8 |
| `3795.dat` | `3795` | 2 × 6 plate | Dark Stone Grey | `donor_72037_unused_pool` | 2 |
| `4282.dat` | `4282` | 2 × 16 plate | Medium Stone Grey | `donor_72037_unused_pool` | 2 |
| `43093.dat` | `43093` | Axle pin | Bright Blue | `donor_72037_unused_pool` | 2 |
| `63864.dat` | `63864` | 1 × 3 flat tile | Black | `donor_72037_unused_pool` | 4 |
| `63864.dat` | `63864` | 1 × 3 flat tile | Bright Red | `donor_72037_unused_pool` | 1 |
| `74611.dat` | `74611` | 8 × 8 round plate | Black | `donor_72037_unused_pool` | 1 |
| `77844.dat` | `77844` | 1 × 3 × 3 corner plate | Black | `donor_72037_unused_pool` | 4 |
| `87079.dat` | `87079` | 2 × 4 flat tile | Black | `donor_72037_unused_pool` | 2 |
| `2780.dat` | `2780` | Black 2L friction pin | Black | `ordered_parts_xml_spare` | 10 |
| `3020.dat` | `3020` | 2 × 4 plate | Black | `ordered_parts_xml_spare` | 2 |
| `3021.dat` | `3021` | 2 × 3 plate | Black | `ordered_parts_xml_spare` | 2 |
| `3069b.dat` | `3069` | 1 × 2 smooth tile | Black | `ordered_parts_xml_spare` | 2 |
| `32056.dat` | `32056` | Thin 3 × 3 elbow | Dark Stone Grey | `ordered_parts_xml_spare` | 4 |
| `32123b.dat` | `4265c` | Half bush | Medium Stone Grey | `ordered_parts_xml_spare` | 8 |
| `4519.dat` | `4519` | 3L axle | Black | `ordered_parts_xml_spare` | 2 |
