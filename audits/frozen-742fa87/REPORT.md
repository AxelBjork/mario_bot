# LEGO 72037 RC conversion • independent final audit

12 December 2026 · Integrated V5 M3.1 hybrid · Git `742fa872515e0b08512ece8d12022ca99864909d` · digital inspection only

## Executive verdict

**C — Correct narrowly defined defects before construction.**

The purchased inventory is sufficient. The steering geometry, independent 3:1 rear drives and load-bearing stand are credible for a controllable indoor hard-floor kart. **The exact frozen build cannot be assembled as supplied.** At eight interfaces, studs intersect solid walls, posts or tubes. Two more serious obstacles for the builder are the prescribed hub descent and the sideways insertion of both bumper lock axles through an already closed shell. All three conclusions follow directly from the exported geometry.

Limit reopening to the five placement adjustments below, the affected assembly order and a fit decision at the two rack pivots. A short loose-parts check with the actual half bushes can settle that decision. Keep the rest frozen, including the +8 mm trail and stop layout. No new order is justified. No design, guide or production file was changed.

## What was audited

The [kart](../../models/kart/72037-kart.mpd), [stepped kart](../../models/kart/72037-kart-instructions.mpd) and neutral generator agree on all 2,063 placements. The [manifest](../../models/kart/artifact-manifest.json) records base `be62187`. All 86 source hashes and all available artifact hashes match. The missing review ZIP, six preview assets and three simulation traces are itemized in [results](results.txt). The 175-page kart PDF has all 164 expected titles on their indexed pages. I inspected the conversion and relevant assembly operations, including the 15-page fixture and 14-page stand guides. A matching title does not establish a viable insertion path.

**K, S and F** are one-based file lines in the kart, [stand](../../models/kart/stand/72037-kart-stand.mpd) and [fixture](../../models/kart/steering-fixture/steering-fixture.mpd) MPDs. Coordinates are world LDraw units, 0.4 mm each. X goes right, Y down, Z forward. One stud pitch is 20 LDU. [Methods and reproducible evidence](EVIDENCE.md) distinguish mesh measurements from hardware assumptions.

## P0 · Confirmed inability to seat the parts

**High confidence for every row.** These are local construction blockers for the specified model. None independently disables an otherwise complete drivetrain. A 10 LDU error puts the ordinary 6 LDU radius studs across an end wall or into a post. The evidence includes 29 stud conflicts across eight joints. The main chassis-to-seat joint aligns on its four jumpers.

| Assembly and guide step | Violated fit in the exported model | Smallest same-part correction to authorize |
|---|---|---|
| Seat bridges and caps, 112–114 | K1108 **3036** has studs at X ±70, Z 160/180/200. K1113/1115 **3021** end walls cross the first and last and a tube cuts the middle stud. K1114/1116 **3022** studs at X ±110, Z 170/190 cross the two edges of K1065/1066 **7126** centred at Z 180. Four joints cannot close. | Move both black bridge-and-pad pairs K1113–1116 from Z 180 to **170**. Leave the two white caps at 180. Seat the caps individually. |
| Both pod noses, 127–130 | K921/1054 blue **3002** rows at Z 320/340 have absolute X 160/180/200. K923/1056 white **3020** starts at 160 and expects 170/190/210/230. Both belts strike all six studs underneath. | Move each complete upper stack K923–927 and K1056–1060 **10 inward**. Belt centres become X ±190. Keep the blue risers. |
| Right coaming, 110 | K1152 **3021** has studs at X 120, Z 240/260/280. K1153 **15068** has end walls at 240 and 280 and a post at 260. | Shift just K1153 to **Z 250**. |
| Stand front stop, 11 | S90 **3020** studs at X ±10/±30, Z 380. S114 **3623** centred on X 0 puts its two solid underside posts directly over the inner studs and both end walls on the outer studs. S115 **63864** caps it. | Move S114–115 together to **X +10**, keeping Z 380. Three seats then align. Bearing pads stay fixed. |

[Section drawings A–E](seating.png) show the cuts. Reproduce with `studs.py` and `fit.py`. The latter also tests the five local displacements in memory against neighbours. Each clears the observed conflicts without new sampled overlaps. No parts change. The production penetration check missed every case. Its snap graph even accepts the impossible stand, pod, bridge and coaming pairs. It flags the isolated cap pair as unconnected but the full release still passes.

![Plan sections of the five seating errors and the rack pivot](seating.png)

## P1 · Significant pre-build risks

### 1. Rack pivot retention and running clearance

**High confidence in nominal interference, moderate confidence in real binding.** K435/F203 **3738** carries K442/445 **32062** at (±60, −29.5, 460). At each end K443/446, F211/214 **32123b** smooth upper half bushes sit at Y −43. Their 9 LDU radius flanges extend down between four studs. Each stud is √200 LDU from the axis. The available radius is √200 − 6 = 8.142 LDU. This gives **0.343 mm radial interference** on four sides per bush, shown in section F. The clashing region is the round end flange, outside the central groove.

Resting the bushes on top of the studs instead raises them 4 LDU. The inward-moving bush then contacts fixed **32524** K325/355 at just 3.45 LDU of rack travel, about 5° equivalent steering. At operating lock it would need 0.32 mm downward relief. Forcing this stack risks drag, carrier distortion or early calibration contact. The standard checks remove the studs and sweep the lower, nominal bush position.

**Minimum action** for main step 62 and fixture steps 7/10 is to check one complete joint under the rail before repeating it. Require full seating, free rod rotation and free passage in both directions. If the smooth bushes ride high, a candidate using the two surplus **32002** pins places the long end down through plate and rod, collar centre Y −40. It replaces both 2L axles and four bushes. [Fit and motion results](results.txt) show no sampled solid overlap at the two bores and 0.68 mm minimum sampled rail clearance. **Snap retention, play and pullout remain unverified.** Do not assume a replacement passed a bench test.

### 2. Bumper lock axles have no sideways approach

**High confidence.** Steps 141–143 keep 178 pieces, slide the bumper onto K284/296 **32316**, then insert K299/302 **32073** sideways through **3894** K468/527 and four **32123b** spacers K300/301/303/304. The 99 LDU axles finish at Y 20, Z 600 and 620, ends X ±49.5. Solid **3622** bricks K521/522 span absolute X 60–80, Y 10–34, Z 580–640. Only 10.5 LDU remains at either end. Moving either axle just 40 LDU towards either side puts it through the brick. Additional trim blocks the approach farther out.

[Section through both paths](bumper.png) and `fit.py` reproduce all four failures. The conversion check omits the lock axles for the shell slide and resumes with them installed. **Keep one side open through step 143**, including its 3622 and the outer trim along the axle line, or lock the two central Technic bricks to the rails before closing the surrounding shell. Refit the same pieces. Removing only the first brick is insufficient. Expect partial donor disassembly. The full alternative hand sequence has not been built.

### 3. Hub and collared fasteners require earlier assembly

**High confidence for the blocked paths below.** The final positions have credible mates. The instructions would require pulling assemblies back apart. A 16 LDU centre collar cannot pass a 12 LDU throat. End slots and friction ribs allow the pin ends to snap through. They do not remove the middle stop. [Insertion sections](insertion.png) and `fit.py` reproduce the obstructions. All remedies reuse the listed parts. Production checks inspect the seated hardware and omit these intermediate positions.

| Guide operation | Physical evidence and smallest sequence correction |
|---|---|
| Hub, 85–90 | On the specified downward approach, **15100** K203/214 at (−60,40,180) and (80,40,180) coincide with **32523** K202 and **43857** K213 when 20 LDU above home. The four **61332** K204/209/215/220 also need their collars between the mating parts. Prejoin hub, ears, forks and docks K199–221 on the bench. Offer from **below** before the bridge and wiring. A 160 LDU approach in 1 LDU steps found only K205/210/216/221 entering their intended chassis bores. |
| Drive rails, 2–7 | K28–31/34–37 and K82–85/88–91 **42924** collars sit at absolute X 150, outside **40490** K26/32/80/86 centred at 140. Sliding the inner rails over the short ends after pushing the long ends into the motors traps the collars. Thread the long ends through the inner rails first, seat those units on the motors, then press on the outer rails. |
| Steering mount and stops, 70–80 | At Z 630, **61332** K328/358 collars must go between **22169** and **40490** K326/356. At Z 490, **42924** K327/357 collars lie inside straps K329/359. Leave rails and straps open to fit these pins from the mating faces before closing the cradle. Fit stop pins K341/371 from the inboard faces of **32140** K339/369 before step 77. Preposition the 8T gear before roof tie K388 closes the top. The rearward approach for the shaft itself is clear through its intended bores. |
| Standalone fixture, 6–10 | The roof precedes the rack. Lifting **3069b** F201/202 by 8 LDU puts them through **6541** F96/126. Step 7 also caps both pivots before step 10 fits **32063** F208/209. The 18 LDU lower bushes F212/215 cannot pass the rod holes. Fit rods while the rack is loose, lower it into the open channel, then close the bearings around the pinion. Keep the outer arm pins accessible. |

## Mechanical assessment

**Steering.** Four real lower X bores at Y −40, Z 490/630 secure the 88013 through the strapped rail pairs to the plated cradle legs and chassis. The **47157** keyed socket spans Z 480–500, with **44294** reaching 499. Two tied **6541** bearings at Z 430/470 straddle **10928** at 450. The gear drives **3743** on **3738**, coupled through three **4274** to a **32523** slider. Bed K305 and the tiles under the roof react vertical separation. Retained **32065** guides flank the slider. Their 22 LDU gap around an 18 LDU beam allows up to 1.6 mm total fore-aft play before other restraints. Perfectly linear motion is an assumption.

The 100 LDU rods connect to **32002** pins through paired **32056** arms keyed to **3706** kingpins. Each **42003** keys at Z 500 and carries the **32209** spindle through a round hole at 480. That gives **+8 mm trail**, with 20 mm lateral offset to the wheel centre. **32316** bearings above and below transfer wheel loads into the crossbox. The stopped spindle, full inboard spacer and inner half bush retain the wheel, with about 7.5 LDU of inner bush engagement. The decorative **2741** wheel uses a separate **32192** angle connector and short column.

| Nominal state | Rack travel | Inner / outer wheel | Acute inner transmission angle |
|---|---:|---:|---:|
| 25° equivalent | 16.095 LDU | 29.88° / 21.42° | 24.76° |
| First stop contact, 97.605° motor | 17.035 LDU | 32.97° / 22.63° | 20.49° |
| Geometric toggle | 19.084 LDU | Inner link collinear | 0° |

The **6536** stop arm strikes the two **61332** stops symmetrically. Their **32140** brackets react through **43093** into cheek bricks and **15100/89678** into the roof. The nominal margin is **0.82 mm**. Allowing the furthest free tooth position through the release's 97.75° sample leaves **0.47 mm** before toggle. That extreme represents backlash taken up the opposite way. It is not a prediction of the powered position. The 145-pose front sweep found only intended bearing and rod contacts amongst the tested moving interfaces. Stop compliance, stud peel and joint play deserve commissioning checks. The margin alone does not justify changing the stops.

**Rear drive.** Each **t1190c01** uses the outboard **991** at Z −40, with 19.5 LDU socket engagement. Independent [bench measurements](https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor) identify the outer output as slower. Each 6L shaft drives 8T **10928** into 24T **3648b** on an 8L **3707** at Z −80, 16 mm centre distance. All 181 sampled phases per side clear. Adding a half-tooth error to the large gear produces contact in every sample. **41239** rails at absolute X 160/200 and **60484** at 220 support the shafts. Half bushes retain the shafts and **15038** rims. The open cage admits the gears and inner bushes before the outer rail and T-beam. Eight pins per motor, vertical braces, 5L tabs into **39793** corners and the rear crossbeams provide a credible torque path.

**Chassis and body.** Paired **41239/40490** rails, the ties at Z 400/440 and the axle-locked front crossbox join the two ends. Slide the crossbox along the rails at step 43 before fitting K260/270. Paired stud pins, plates and four **15573** jumpers at absolute X 70 support the seat deck. Mario's **3032** base K1362 lands on the deck grid. All 795 figure placements preserve the donor pose under one translation. The backrest clips to a bar. Pod shells land on paired jumpers, the engine mount uses the open underside tubes of K1281, and the cheek plates sit on cradle bricks. The hood engages inclined **22484** bars in hollow studs. Release or align those ball joints during removal. A rigid vertical lift shows contact at 10 LDU. The original-set teardown is plausible with staged releases, arm tilt and partial shell separation. Retain the real donor subassemblies as references for their internal fit.

**Electronics.** The hub bores resolve to Y 20 at Z 180/340. Installed PF and PU plug meshes clear other parts. A 24 mm vertical withdrawal encounters the seat or Mario. Connect before seating them and lift the bucket for service. The USB-C grip envelope then has no remaining candidate. The two-post **32063** bridge has a lower plunger bush and 0.2 mm nominal tip gap above the dome. Its return and usable stroke depend on the switch. Fit the plunger to the loose bridge before capping the guides. The PF paths end at plug centres, **12 mm from the actual boots on the opposite approach sides**. The depicted guides do not restrain those paths. Allow slack towards the real exits and verify the 214 mm PU run to port 3 without loading the latch.

**Stand.** The tiled **4282** spars bear on structural members including the rear **39793** corners, outriggers and front tie. Crossplates, pinned **32531/32532** frames and **32056** gussets feed the plinth. The gusset lower holes are round and the upper holes keyed. Fit lower pin collars from the mating faces. Measured gaps are 22.4/23.99 mm front/rear tyres to table, 2.0 mm to each drive motor and 4.8 mm to the hub. No body support is needed. With the repository's estimated CG and centred loading, the nearest cradle edge is 16.4 mm away with Mario and 18.7 mm without. Excluding even the hub mounting parts leaves 12.1/14.4 mm. The 96 × 112 mm table footprint overstates resistance to the kart rocking on its saddle. After correcting the stop, the stand is credible for display and gentle unloaded tests under restraint.

## Inventory reconciliation

| Source | Available | Kart | Stand | Left |
|---|---:|---:|---:|---:|
| One donor | 1,972 | 1,600 | 62 | 310 |
| [Actual order](../../docs/ordered-parts.xml) | 570 | 459 | 30 | 81 |
| RC electronics | 4 | 4 | 0 | 0 |
| **Total** | **2,546** | **2,063** | **92** | **391** |

The 213-piece fixture is a temporary subset. Reuse it in the kart. Only four fixture pin colours differ from the kart, F154–157. The XML has 76 rows and 75 distinct part/colour pairs. Allocation reserves exact visible colours and allows substitutions for 312 hidden kart pieces according to the ledger. **32002** is ordered in colour 2, despite grey illustrations. Two of four remain available. No incompatible substitution or double allocation was established. [Catalogue and mould checks](EVIDENCE.md) include the reduced axle-hole cap plates. The receipt and actual moulds remain uninspected.

## V · Validation and documentation

| Confidence affected | Result |
|---|---|
| **Material for seating and assembly** | Core meshes remove top studs and some underside posts. The snap test accepts a stud inside a bounding box without checking every socket. Conversion samples selected poses and skips inserting the bumper axles. These omissions conceal the P0 and sequence findings. |
| **Material for future regressions** | Isolated controls catch a round pin in a keyed hole, a displaced motor pin, a detached bearing, overlapping offset pins and a contained box. Two exactly coincident axle pins in one keyed bore pass both checks. The independent fastener screen found no such pair in this build. |
| **Limited for travel and torque** | Gear projections confirm reach. An inverted rack still passes that projection check but fails a surface check. A shaft shifted 40 mm along its axis, well beyond its blind socket, still passes the named seating test. The reported 159.34° is supplementary to 20.66° at the modelled stop. The minimum-angle gate therefore tests the wrong quantity. Zero rack drift is assigned. Simulation uses the same prescribed transfer. Independent tooth and stop checks support the nominal mechanism. |
| **Material for cable instructions** | Plug envelopes are useful. Cable endpoints and the three **6536** guide locations do not describe the same installation. Hub metadata also places local bores 10 LDU too low. The real meshes support the exported pin heights. Stand page 2 says 93 instead of 92 pieces and page 12 overstates motor clearance by 1.6 mm. |

All 13 `ldraw.cad.test_kart` tests passed. Many assertions read saved reports. [Negative controls](controls.txt) show why this cannot certify assembly.

## Historical closure

| Earlier issue | Status in this export |
|---|---|
| 88013 pins in walls, unsupported bearings, centre shaft | **Confirmed corrected** at the four lower bores and tied bearing roof. |
| Pin-on-pin at the guides, duplicate at (−100,0,280), round outriggers in keyed holes | **Confirmed corrected**. Separated guides, one K146 through-pin, K158/165 axle pins. The upper rack bush issue is distinct. |
| Stop past toggle, loose guides, negative trail | **Confirmed corrected** in nominal geometry. Real play remains open. |
| Main cockpit grid, plate overlaps, disconnected seat, single-pin supports | **Confirmed corrected** at the primary supports. **Still present** as separate bolster and trim grid faults. |
| Prior full-brick pod overlap, stray exhaust duplicate, unattached exterior | **Confirmed corrected** at the old locations. Pod nose seating still fails. One exhaust connector is displaced 0.25 mm radially in CAD. Its precise fit is **inconclusive**. Preserve the intact donor unit. |
| Axles through caps, reversed decorative wheel, button force path and PF headroom | **Confirmed corrected** geometrically. Actual clutch, button return and cable restraint are **inconclusive**. |

The kart grid errors already exist in `544ed2d`. The rack stack also exists there 40 LDU farther aft. No evidence ties their introduction to the trail reversal. The stand stop is new relative to that kart comparison.

## P2 · Essential physical acceptance checks

1. **Loose steering first.** Check the pivot stack, then hand-cycle both ways. Require the arm to touch each stop before binding, with no tooth skip, rod lift or roof separation. Begin powered calibration gently with wheels raised. Check repeatable centre before expanding from ±15° to ±25° equivalent.
2. **Spin and retain.** Turn both gearboxes with wheels fitted, then all four wheels at lock. K65/119 input collars and K71/125 rims show nominal contacts at 192 of 360 phases per side. At most 0.16 mm outward relief clears the sampled contacts. Check for rub, end float, gear walk and cap pull-off before power.
3. **Close and service.** Confirm charging access, button return, plug seating and strain relief with steering at both limits. Check Mario, shell and seat retention. Keep excess lead out of gears, tyres and rack.
4. **Stand then floor.** Confirm four clear tyres and no rocking, first without Mario. Restrain the chassis for short low-power pulses, verify both motor directions and stop command, then try a slow hard-floor turn and recheck fasteners.

No P3 refinements are needed for this decision. The next milestone after the local corrections is physical construction and commissioning.
