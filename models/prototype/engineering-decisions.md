# Bench prototype engineering decisions

## Accepted geometry

Bench prototype carries over the dual BuWizz drives, reinforced 8T/24T gearbox cages, 16 mm gear centres, three bearings per side with a 24 mm span, 16 mm tyre-centre overhang and all four stock wheel and cap interfaces. It preserves the direct 88013 crank, steering stops and ±22° modeled command range. Nominal ground clearance remains 10.402 mm. The independent physical record starts empty. Chassis, drivetrain, wheel retention and steering validation use the carried-over CAD checks.

## Drive socket identification

The independent physical photo shows two red sockets on the long flat face. The outer socket sits nearest the rounded tip, away from the raised housing and cable exit. The published bench test reports about 1,150 rpm and 0.11 N·m at the outer socket versus 1,530 rpm and 0.05 N·m at the inner socket under its test conditions. The LDraw output primitives lie at local X = −40 and 0 LDU. In both cage transforms the −40 LDU socket faces outboard, is rearward relative to the second socket, and is coaxial with the 8T input shaft. The assembly guide labels this feature. Confirm both physical motors at equal low PWM before closing the cages. [Independent photo and measurements](https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor) · [LDraw t1190c01.dat](https://library.ldraw.org/parts/26903)

## Bounded donor pass

| Candidate | Decision | Mechanical purchases saved |
| --- | --- | ---: |
| 6541 donor 1×1 Technic bricks | Use four at the upper tier of the seat columns. The LDraw geometry gives the same 20 × 20 LDU footprint, 24 LDU brick height and centred stud. The four lower blocks stay 3005 and all now come from the donor. The eight column interfaces register one stud each and the model retains both seat load paths. | 2 |
| 43093 friction axle pins | Existing candidate friction pin joints use two or more round seats. The axle half of 43093 needs a keyed seat for the intended joint. The steering followers also need the existing axial reach, keyed stack, and a free tie-bar pivot. | 0 |
| 59605 angled thin beams | BrickLink 32056. The second leg adds an envelope and the 10 LDU thickness cannot stand in for the existing 20 LDU bearing or brace layer without stacking and repinning. The motor bridge and steering crank positions retain their existing keyed and round connections. | 0 |
| 18654 1L round connectors | The 2L outer bearing spacer braces two different holes. Two loose 1L connectors remove the web tying those holes together. The motor docks likewise depend on the 3L hole grid. | 0 |
| 2730, 1680 and other donor studded structure | Their bore grids and envelopes do not provide a direct equivalent to the pinned longitudinal rails or the long aligned bearing rails. | 0 |
| Original seat surround and electronic mounts | Reuse the donor setback plate and 6×4 deck. Keep the 4×12 transverse plate spanning all four columns and the existing four separate hub docks. Rebuilding the transverse support from narrower donor stock would add joints across the removable seat. The original decorative seat surround does not give the needed access path on the current controller layout. | 0 |

Only the 6541 substitution entered a full assembly check. The other proposals were screened by connection geometry and the number and placement of parts required. CAD shows connected load paths and no new solid intersections. Seat retention and strength remain physical checks. [59605 / BrickLink 32056](https://www.bricklink.com/v2/catalog/catalogitem.page?P=32056)

## Fit, access and acceptance

The full 795-piece donor Mario is used on the bench. The existing CAD includes the bottom interface and portions of the lower torso, legs, shoes and hand cuffs, supported by clearance envelopes. The sampled envelopes are clear, with the three seat plates lifted for charging and button access. The actual hands and shoe shells, leg pose, cable bends and seat clutch need the illustrated dry-fit. The existing removable nose remains available after rolling-chassis tests. Larger stock shells follow the donor-only trials in [bodywork.md](bodywork.md).

Prototype CAD acceptance covers mechanism geometry, modeled insertion paths and the envelope screens. The procurement status comes from matching the MPD, donor allocations, BOMs and wanted-list XML. Physical assembly, fit, driving and Bluetooth behavior are recorded independently. `build_ready` remains false.
