# V4 Track Edition engineering decisions

The direct-link front axle passes the scoped CAD gate. The packaging screen still has unresolved figure intersections. The full vehicle, procurement and track performance remain open.

| Candidate | Equivalent / inner / outer at positive endpoint | Motor angle | Scrub | Decision |
| --- | --- | ---: | ---: | --- |
| A. 11949, guided rack | 30.1° / 30.4° / 29.9° | 76.6° | 20 mm at trial hub seats | Defer. Highest endpoint Ackermann error. Rack guides, supported pinion and exact mesh still open. |
| B. 11949, socket links and bellcrank | 30.2° / 37.0° / 25.4° | 43.5° with 3:1 steering reduction | 20 mm at trial hub seats | Strong kinematic alternative. Cap retention, bellcrank stack, mounting and stops still open. |
| C. Powered kingpin and rigid tie beam | 30.0° / 36.6° / 25.3° | 25.3° | 20 mm | Leading bench candidate. Two supported kingpins, one tie beam and positive stops. |

A and B use kinematic models and exact 100 LDU socket spacing. Both rely on the same unresolved hub seating and cap adapter. The three pin axes match the donor rim. LEGO step 395 of 42214 shows the same rim on the related three-pin front hub, which supports the basic interface. Rigid LDraw meshes cross at the trial seated offsets. Neither crossing was suppressed. Fit of the original yellow cap and end retention requires its own test. [Official LEGO 42214 manual, step 395](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6597350.pdf#page=246) · [BrickLink 11949c01 assembly](https://www.bricklink.com/v2/catalog/catalogitem.page?P=11949c01)

## Steering precision and bench choices

- C commands –30° to +30° equivalent at motor angles -36.64° and +25.26°. The modeled stops are -47.68° and +28.33°, leaving 11.03° and 3.08° of motor reserve. Equivalent ±30° gives a ~360 mm rear-axle-midpoint radius at 208 mm wheelbase. The negative endpoint has 36.6° inner and 25.3° outer wheel angle.
- At positive lock the largest C wheel-angle deviation from ideal is 1.14°. The curves report both directions including the gain increase toward the positive stop. Use the measured gain or normalized steering map, then verify actual return to centre.
- A has tooth backlash and guide clearance in series. B adds two socket joints per side, a bellcrank pivot and a possible steering reduction. C eliminates steering gear mesh, but the pinned beam joints, long servo shaft and motor bridge can still twist or develop play. The plotted angular leverage comes from the motion derivative. Torque reserve must be measured under front-axle load. At 6 N front load, µ = 0.65 and 20 mm scrub, the two contact patches alone could require about 0.078 N·m combined about the kingpins at a static steer.
- A rack needs space for guides, motor bearings and end stops. B needs a separately supported motor reduction and ball-socket access over the full sweep. C has an exposed tie link and individually removable kingpins. Its 88013 is high and left of centre, which is the main packaging compromise.
- C uses 74 modeled placements. The standalone donor-first estimate is 24 additional mechanical elements plus one separately listed 88013. A and B quantities and incremental cost are open until their structures and wheel interfaces close.
- Shortening the inner spacer by 10 LDU was screened at 176 mm track. The kingpin and keyed arms crossed the stock tire and rim. The selected 184 mm track and 20 mm scrub retain the full original interface. This misses the preferred ≤10 mm target. The near-positive-stop linkage gain also leaves too little symmetric reserve to release ±35° as a normal command.
- The different hard-stop angles need neutral trim. The official BuWizz guide documents Center Steer and offsettable Power Curves for servo steering. Exact firmware behavior, loaded calibration and repeatability remain bench checks. [BuWizz User Guide, pp. 28–33 and 48–51](https://buwizz.com/USERGUIDE.pdf)

## Packaging cases

| Wheelbase | Layout variant | Cross-module solid pairs | Figure zones with contacts | CG height estimate | Rear fraction estimate |
| ---: | --- | ---: | ---: | ---: | ---: |
| 208 mm | stock-controller | 13 | 4 | 87.6 mm | 45.3% |
| 208 mm | rearward-controller | 14 | 4 | 87.6 mm | 46.0% |
| 208 mm | horizontal-motor-packaging | 4 | 4 | 83.8 mm | 46.5% |
| 208 mm | lower-rear-seat | 2 | 2 | 85.9 mm | 51.2% |
| 208 mm | lower-rear-seat-and-port | 3 | 2 | 85.8 mm | 51.9% |
| 208 mm | lower-seat-low-controller | 2 | 2 | 85.1 mm | 51.2% |
| 216 mm | stock-controller | 16 | 4 | 87.6 mm | 46.9% |
| 216 mm | rearward-controller | 17 | 4 | 87.5 mm | 47.6% |
| 216 mm | horizontal-motor-packaging | 4 | 4 | 83.7 mm | 48.1% |
| 216 mm | lower-rear-seat | 2 | 2 | 85.8 mm | 52.6% |
| 216 mm | lower-rear-seat-and-port | 3 | 2 | 85.8 mm | 53.3% |
| 216 mm | lower-seat-low-controller | 2 | 2 | 85.1 mm | 52.6% |
| 224 mm | stock-controller | 8 | 2 | 87.5 mm | 48.4% |
| 224 mm | rearward-controller | 9 | 2 | 87.5 mm | 49.0% |
| 224 mm | horizontal-motor-packaging | 4 | 2 | 83.7 mm | 49.5% |
| 224 mm | lower-rear-seat | 0 | 0 | 85.8 mm | 53.9% |
| 224 mm | lower-rear-seat-and-port | 1 | 0 | 85.8 mm | 54.5% |
| 224 mm | lower-seat-low-controller | 0 | 0 | 85.1 mm | 53.9% |

These are component layout models. The mass estimates apply only to the shown hardware and estimated full Mario, with the new chassis, mounts and full exterior omitted. The JSON reports assembly estimates, separate wheel and axle loads from a simplified load model, yaw/pitch/roll inertia, mass sensitivity and support polygon.

Start the next fit pass with the 224 mm case, the seat shifted 24 mm rearward and 3.2 mm down, and the controller 8 mm lower. It has 0 solid intersections and 0 figure envelope conflicts at nominal seated pitch over 24 steering poses. It has 0 plug envelopes with neutral conflicts and 10.4 mm of static clearance in the partial model. The JSON records the shoe pitch sensitivity separately. Check the exact Mario geometry and design actual pinned mounts and wiring before selecting this layout. A compact motor takeoff or a lower tie plane remain options if the shoe fit fails. The swept footprint figures exclude the unresolved full hood, side pods and exhausts.

## Controls and vehicle release gate

Use shared throttle for physical commissioning. The stock BuWizz Tracked Steer mixer adds a steering term to each drive channel and can command unequal drive at zero throttle. The proposed curvature allocation multiplies signed throttle by left and right curvature factors. That would need a custom control path or firmware feature, plus bench timeout and fall-back validation. The road test and physics comparisons depend on a completed chassis, bodywork, cable routes and CAD-derived vehicle parameters. [BuWizz mixer documentation, pp. 34–36](https://buwizz.com/USERGUIDE.pdf)

- Next checks are exact stock shoe and lower torso reconstruction, measured host clearances, real motor takeoff and cable routing, controllers and stop calibration on hardware, then structural integration.
- Complete vehicle CAD acceptance, final procurement, comparative dynamics and physical sign-off remain open.
