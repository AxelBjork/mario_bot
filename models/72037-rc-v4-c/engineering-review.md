# V4 integration review numbers

224 mm wheelbase, 184 mm front track and 208 mm rear track. Nominal minimum
static ground clearance is 10.45 mm.
The figure deck is shifted 24 mm rearward and lowered 3.2 mm. The controller
drops 8 mm onto four mechanically pinned mounting stations. Continuous side
rails and transverse pinned joints connect the two rear cages to the front axle.

## Steering

| Position | Left / right motor angles |
|---|---|
| Hard stops, motor | -47.68° / +28.33° |
| Motor at ±30° | -36.64° / +25.26° |
| Motor at guarded ±25° | -29.09° / +21.87° |
| Motor at commissioning ±15° | -16.25° / +13.92° |

The CAD straight-ahead datum is 0.00°. The
midpoint of the two stops is -9.67°.
The guarded endpoints leave 18.59° and
6.46° motor reserve. Commanding ±30°
would leave 11.03° and
3.08°. The positive linkage
closes only up to 29.10° on this assembly.
At ±30° equivalent the inner and outer wheels reach approximately 36.64° and
25.26°. The steering plot includes the complete command range and wheel-specific gains.

| CAD quantity | Range |
|---|---|
| Equivalent gain | 0.613–1.607 |
| Left wheel gain | 1.000–1.000 |
| Right wheel gain | 0.381–2.622 |
| Equivalent ideal angular advantage | 0.622–1.632 |

The 20 mm scrub stack remains. The 16 and 12 mm spacing probes generated
rim crossings. The 11949-family screen offered no offset benefit for this wheel.

## Lead routing and service

The rounded 88013 lead path is 218.8 mm long
with 4 mm CAD centreline bends.
The LDraw cable shortcut is labelled 250 mm and leaves a nominal route margin
of 31.2 mm before flexible length,
moulded terminations and installed strain relief are confirmed. The report
captures both PF corridors and the PU route. Lift the seat and exhaust wings
to access the power button and USB-C connector.

## Mass estimates

The estimated completed assembly mass is **1.268 kg**.
The CG estimate is **83.4 mm** above ground
and the rear static fraction is **53.1%**.
The estimated yaw inertia is 0.00930 kg·m².
The static lateral tip threshold from the support polygon is 1.17 g.
The per-assembly masses, axle loads, lateral loads and the assumptions that
bound the estimate are in [mass-properties.json](mass-properties.json).

## Driving simulation

- v3 1 shared — 0.614 m minimum nominal radius, completed course run, 1.00 laps in 17.22 s.
- v4 shared — 0.480 m minimum nominal radius, completed course run, 1.00 laps in 17.12 s.
- v4 open loop — 0.480 m minimum nominal radius, completed course run, 1.00 laps in 17.14 s.

These runs share motor, surface, current and latency assumptions. Yaw inertia
and the rollover estimate are reporting quantities in the kinematic plant.
[Swept envelopes](driving-envelopes.json) include all modeled bodywork and
conservative plan-view figure envelopes. The reported guarded full-lock
rear-axle turning radius is 481 mm.
The outside swept diameter is 1294 mm.
The omitted parts of the Mario figure have no exact silhouette in these exports.

## Procurement reconciliation

- 153 additional mechanical pieces in 27 purchase lines.
- 37 additional pieces if the V3.1 purchase list is already owned. Flexible V3.1 quantities were used only for flexible V4 requirements.
- 920 reserved or allocated donor pieces, including all 795 Mario pieces.
- Electronics are tracked separately.
- CSV, XML and model allocations reconcile. The wanted list is a review export and the procurement release remains provisional.

## Digital gate

- Part rotations valid — pass
- Full modeled solid sweep clear — pass
- Numeric connections passed — pass
- Front axle coupon passed — pass
- Both drivetrains passed — pass
- Nominal static clearance at least 10 mm — pass
- Fixed load paths to front axle seat and controller — pass
- All exterior placements connected — pass
- Sampled shaft insertion paths passed — pass
- Modeled figure envelopes clear — pass
- Exact original lower body verified — open
- Wire envelopes clear — pass
- Connector service access clear — pass
- Checked gear and crossmember insertion paths passed — pass

Structural connectivity is a geometric result. Rigidity, steering effort,
running temperature and cable restraint require physical tests.
