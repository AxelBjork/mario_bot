"""Ordered small-increment workbench operations for LEGO 72037 RC V5 Milestone 3.

Every non-Mario placement in Kart() is assigned to exactly one step with strict
dependency checking (no missing pieces, no duplicates, no out-of-order context).
Intact original LEGO 72037 exterior shells are handled as bench-adapted donor
modules rather than broken down brick by brick.
"""
from dataclasses import dataclass
from fnmatch import fnmatchcase

C = "technic-chassis"
H = "hub-and-electronics"
F = "front-frame"
S = "front-steering"
COL = "steering-wheel-linkage"
FB = "front-bumper-shoulders"
FH = "front-hood"
LP = "left-pod"
RP = "right-pod"
CK = "cockpit"
RE = "rear-engine"
EX = "exhaust-assemblies"

MARIO_SECTIONS = ("mario-body", "mario-head", "mario-cap")

ISO = (1.0, -1.25, 1.15)
ISO_L = (-1.0, -1.25, 1.15)
AFT = (1.0, -1.25, -1.15)
AFT_L = (-1.0, -1.25, -1.15)
LOW = (1.0, 0.95, 1.15)
LOW_AFT = (1.0, 0.9, -1.0)
TOP = (0.0, -1.0, 0.0)
UP = (0.0, -1.0, 0.0)
FRONT_UP = (0.0, 0.0, 1.0)


def parts(section, *patterns):
    return tuple((section, pat) for pat in patterns)


def rear(*patterns):
    return tuple(
        rule
        for side in ("drive-left", "drive-right")
        for rule in parts(side, *(f"{side} {pat}" for pat in patterns))
    )


def pods(*patterns):
    return tuple(
        rule
        for side, sec in (("left", LP), ("right", RP))
        for rule in parts(sec, *(f"{side} {pat}" for pat in patterns))
    )


@dataclass(frozen=True)
class Operation:
    title: str
    take: tuple
    instruction: str
    context: tuple = ()
    view: tuple = ISO
    note: str = ""
    spread: tuple = ()
    special: str = ""
    donor_module: str = ""  # Non-empty when installing an intact/bench-adapted 72037 shell


def op(
    title,
    take,
    instruction,
    *,
    context=(),
    view=ISO,
    note="",
    spread=(),
    special="",
    donor_module="",
):
    return Operation(title, take, instruction, context, view, note, spread, special, donor_module)


CHAPTERS = (
    (
        "Rear drive cages",
        (
            op(
                "Identify both slower BuWizz outputs",
                rear("motor"),
                "Lay both BuWizz drive motors with their mounting channels above and below each case and the two red output sockets facing outboard. "
                "The circled outer socket (nearest the rounded tip, rearward when mounted) is the slower, higher-torque output used for the 3:1 drive.",
                note="Before fitting gears, mark both red sockets and count turns over equal timed intervals at the same low PWM on each actual motor. "
                "Confirm the circled outer socket makes fewer turns and record the result.",
                special="motor",
            ),
            op(
                "Pin the lower motor and cage rails",
                rear("motor rail 40", "gearbox cage rail 40", "motor pin 40/*"),
                "Hold a 9L liftarm against the lower motor channel and a 15L liftarm immediately outboard beside it. "
                "Align all four pin holes shown and push four 3L friction pins inward from the outer face on each mirrored module.",
                view=LOW_AFT,
            ),
            op(
                "Pin the upper motor and cage rails",
                rear("motor rail -40", "gearbox cage rail -40", "motor pin -40/*"),
                "Repeat along the upper motor channel using a 9L liftarm against the motor and an 11L liftarm outboard. "
                "Lock all four stations with 3L friction pins, keeping the space outside the red motor sockets open for the gears.",
                view=AFT,
            ),
            op(
                "Fit the 5L forward chassis exit tabs",
                rear("motor cage exit rail", "cage exit pin *"),
                "Attach a 5L liftarm inboard of the forward end of each lower 15L cage rail using three 2L friction pins. "
                "Leave the two forward-most holes free; they will bolt directly into the main chassis rear joints.",
                view=(1.0, 0.85, 1.15),
            ),
            op(
                "Brace the front of each motor cage",
                rear("box vertical web *", "web pin *"),
                "Fit two vertical 5L liftarms one hole pitch apart between the upper and lower cage rails ahead of the motor outputs. "
                "Pin both top and bottom ends into the outer cage rails using four 2L friction pins per side.",
                view=AFT,
            ),
            op(
                "Position the inner 13L bearing rail",
                rear("bearing rail 160", "rear gearbox cross tie spacer"),
                "Set the first 13L liftarm horizontally along the centerline against the two upright 5L webs, aligned with the red motor sockets. "
                "Hold the short 3L cross-tie spacer at the rear end; the outer 13L rail will trap both pieces once shafts are loaded.",
                view=AFT,
            ),
            op(
                "Pin the upper bearing web",
                rear("upper bearing web", "outer bearing inner web pin"),
                "Pin a 3L liftarm outboard of the upper 11L cage rail directly above the input-gear bay using one 2L friction pin. "
                "Leave its rear hole open for the outer T-bearing brace in Step 12.",
                view=AFT,
            ),
        ),
    ),
    (
        "Rear 3:1 gearboxes",
        (
            op(
                "Load the two inboard half bushes",
                rear("input thrust inner", "wheel inner collar"),
                "Place one light-grey half bush on the motor side of both the input bore and the wheel-axle bore (two holes farther aft). "
                "Hold them seated against the inner 13L rail as you position the gears next.",
                context=rear("motor", "bearing rail 160", "box vertical web *"),
                view=AFT,
                special="rear-stack",
            ),
            op(
                "Position the 8T pinion and 24T gear",
                rear("pinion", "driven gear"),
                "Hold the reinforced 8T pinion inline with the circled slower motor socket and the 24T spur gear two holes farther aft. "
                "Verify both gears lie in the same plane and mesh cleanly without tooth-tip binding.",
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar"),
                view=AFT,
            ),
            op(
                "Slide in the 6L input and 10L wheel axles",
                rear("input axle", "wheel axle"),
                "From outside each cage, slide the 6L axle through the 8T pinion and inner half bush fully into the circled slower motor socket. "
                "Slide the 10L wheel axle through the 24T gear and rear inner half bush until its inner tip sits flush inside the inner half bush.",
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar", "pinion", "driven gear"),
                view=AFT,
                special="rear-stack",
            ),
            op(
                "Close each gearbox with the outer 13L rail",
                rear("bearing rail 200", "gearbox rear cross tie *", "gearbox front cross tie *"),
                "Slide the second 13L liftarm over both protruding axles against the vertical webs and rear 3L spacer. "
                "Lock the front and rear of the gearbox sandwich with four 3L friction pins per side.",
                context=rear("motor", "motor rail *", "gearbox cage rail *", "box vertical web *", "bearing rail 160", "rear gearbox cross tie spacer", "input axle", "wheel axle", "pinion", "driven gear"),
                view=AFT,
            ),
            op(
                "Fit the outer T-bearing brace",
                rear("outer bearing T", "outer bearing vertical spacer", "outer bearing round pin", "outer bearing brace pin", "outer bearing brace lower pin"),
                "Slide the T-shaped liftarm over both shafts outside the 13L rail so it spans both the input and wheel axles. "
                "Place the vertical 2L spacer between the rail and the upper web, and lock the T-bearing with two 2L pins and one 3L pin per side.",
                context=rear("bearing rail 200", "upper bearing web", "gearbox cage rail -40", "input axle", "wheel axle"),
                view=AFT,
            ),
            op(
                "Retain both shafts and spin-test",
                rear("input outer collar", "wheel outer collar"),
                "Press one light-grey half bush onto each axle flush against the outer face of the T-bearing. "
                "Turn each wheel axle by hand to confirm smooth 3:1 rotation and zero binding before joining the chassis. Keep the rear wheels aside until Step 62.",
                context=rear("outer bearing T", "bearing rail 200", "input axle", "wheel axle"),
                view=AFT,
                note="Keep both rear drive modules left/right mirrored. Do not fit the rear tyres yet so the rear valance and engine mount cleanly.",
            ),
        ),
    ),
    (
        "Main chassis and rear bridge",
        (
            op(
                "Stack the left and right main chassis rails",
                parts(C, "longitudinal rail *", "upper side rail *", "mid rail splice pin *"),
                "Lay the two black 13L longitudinal rails parallel with vertical holes facing up, and stack a dark-grey 9L upper rail above each rear half. "
                "Lock each stacked pair using two 2L friction pins.",
                view=ISO,
            ),
            op(
                "Pin the rear 3 × 3 chassis joints",
                parts(C, "90-degree rear chassis joint *", "lower chassis joint pin *", "rear chassis tie *"),
                "Pin one 3 × 3 perpendicular connector block underneath the rear end of each 13L rail using two 2L pins per side. "
                "Orient each block's two transverse holes pointing outboard so the rear drive cages pin directly into them.",
                view=LOW,
            ),
            op(
                "Join both rear drive cages to the chassis",
                parts(C, "rear chassis face pin *"),
                "Bring the completed left and right rear drive modules against the outside of the 3 × 3 rear joints. "
                "Align the two open holes in each 5L exit tab with the 3 × 3 block and lock each side with two 2L friction pins.",
                context=rear("motor", "motor rail *", "gearbox cage rail *", "motor cage exit rail", "bearing rail 160", "bearing rail 200", "outer bearing T"),
                view=ISO,
                spread=(0.0, 0.0, 40.0),
            ),
            op(
                "Pin the two forward 11L cross ties",
                parts(C, "pinned middle cross tie *", "forward cross tie pin *"),
                "Bridge the underside of the forward chassis rails with two dark-grey 11L cross ties spaced one hole pitch apart. "
                "Pin each end vertically upward into the 13L longitudinal rails using four 2L friction pins.",
                view=LOW,
            ),
            op(
                "Add the left and right side-pod outriggers",
                parts(C, "pod outrigger *", "pod side rail *"),
                "Pin a black 2 × 4 L-shaped outrigger (32140) beneath the rear mid-section and a 5L outrigger forward on each side, then bridge each pair with a black 7L pod side rail on top. "
                "The L-beam's rearward outer pin leaves holes z=260 and z=280 open on top for direct jumper-plate pod mounts.",
                view=ISO,
            ),
            op(
                "Fit the rear engine bridge risers",
                parts(C, "rear bridge riser *", "rear bridge angle conn *"),
                "At the aft end of each rear gearbox cage, pin two vertical 3L black risers onto the inboard face of the inner 13L bearing rail. "
                "Press a right-angle pin connector into the top hole of each riser with its vertical bore facing up.",
                context=rear("bearing rail 160", "rear gearbox cross tie spacer", "gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                "Install the rear transom crossbeams and upper rails",
                parts(C, "rear transom crossbeam *", "rear bridge stack pin *", "rear engine upper rail *"),
                "Set two black 13L transom crossbeams across the top of the four right-angle connectors, then stack a black 5L upper engine rail on each side. "
                "Lock all four corners straight down through the stack using four 3L friction pins.",
                context=parts(C, "rear bridge riser *", "rear bridge angle conn *"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
        ),
    ),
    (
        "Front frame and rack channel",
        (
            op(
                "Build the double-bearing front crossbox",
                parts(F, "crossbar *", "* end bearing *", "crossbox through-pin *", "crossbox upper lock pin *"),
                "Build the narrow front Ackermann crossbox from two 15L crossbars and four 5L end bearing beams. "
                "Tie the upper and lower 5L end bearings vertically with four 3L pins and lock the upper crossbar with two 2L pins. "
                "Keep the outermost kingpin bores on all four 5L end beams open.",
                view=ISO,
            ),
            op(
                "Join the front crossbox onto the main chassis",
                (*parts(F, "front longitudinal rail *", "front chassis spacer rail *", "front crossbox lock pin *"),
                 *parts(C, "chassis front stack pin *")),
                "Set a black 3L spacer rail on each end of the two forward 11L cross ties and place the black 9L front longitudinal rails above them. "
                "Seat the front crossbox onto the rails and lock the rear joints with four 3L vertical stack pins and two 3L crossbox pins.",
                context=parts(C, "longitudinal rail *", "pinned middle cross tie *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                "Fit the front nose droppers and lower crossbeams",
                parts(F, "front nose dropper *", "front nose lower crossbeam *"),
                "Pin a black 5L nose dropper beneath the forward projection of each 9L front rail using three 2L pins per side. "
                "Bridge underneath the droppers with two black 9L lower crossbeams pinned upward with four 2L pins.",
                context=parts(F, "front longitudinal rail *", "crossbar *"),
                view=LOW,
            ),
            op(
                "Add the front bumper carrier rails",
                parts(F, "front nose angle conn *", "front nose angle pin *", "front bumper carrier rail *"),
                "Pin four black right-angle connectors upward on the two lower 9L crossbeams with their pins pointing inboard. "
                "Mount a black 7L bumper carrier rail onto each pair of pins. Leave the front carrier holes open for the bumper lock axles in Step 57.",
                context=parts(F, "front nose dropper *", "front nose lower crossbeam *"),
                view=ISO,
            ),
            op(
                "Build the guided rack slide channel",
                parts(F, "rack bed support strut *", "rack bed strut pin *", "rack bottom slide bed",
                      "rack guide rail *", "rack guide * spacer *", "rack guide * lock axle *"),
                "Pin the two 3L rack bed struts onto the forward cross ties and lay the dark-grey 7L bottom slide bed across them. "
                "Place four full bushes above the outer holes, set the two thin 7L guide rails front and back, and lock all four corners with vertical 3L axles.",
                context=parts(C, "pinned middle cross tie *") + parts(F, "front longitudinal rail *", "crossbar *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Fit the red mechanical steering hard stops",
                parts(F, "rack hard stop *"),
                "Press one red 3/4 frictionless pin upward into the center outer hole on each end of the 7L bottom slide bed and cap each tip with a red half bush. "
                "These two red stops physically arrest the linear rack symmetrically at ±29.1° equivalent steering.",
                context=parts(F, "rack bottom slide bed", "rack guide rail *"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
        ),
    ),
    (
        "Powered steering and column",
        (
            op(
                "Assemble and seat the guided linear rack",
                parts(S, "guided linear gear rack 1x4", "guided rack carrier plate 2x8",
                      "guided rack slider beam 3M", "rack slider lock pin *"),
                "Press the black 1 × 4 gear rack (teeth facing UP) centered onto the rear stud row of the 2 × 8 Technic carrier plate. "
                "Pin the light-grey 3L slider beam centered beneath the carrier plate using three half pins with studs. "
                "Drop the assembly into the slide channel and confirm it slides effortlessly left and right between the two red stops.",
                context=parts(F, "rack bottom slide bed", "rack guide rail *", "rack hard stop *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                "Fit the front knuckles and 6L kingpins",
                parts(S, "* knuckle", "* kingpin", "* lower kingpin bush"),
                "Hold each axle-and-pin cross block knuckle between the upper and lower 5L end bearings with its axle bore pointing outboard. "
                "Drop a 6L kingpin axle straight down through both bearings and the knuckle, then cap the bottom tip with a light-grey half bush.",
                context=parts(F, "* end bearing *", "crossbar *"),
                view=ISO,
                special="front-kingpin",
            ),
            op(
                "Add the double keyed Ackermann steering arms",
                parts(S, "* crank lower spacer -40", "* keyed arm *", "* upper kingpin bush"),
                "Slide one full bush onto each kingpin above the upper end bearing, then press two thin 3 × 3 keyed elbow arms onto each kingpin pointing aft and inward. "
                "Lock the top of each 6L kingpin with a light-grey half bush flush with the axle tip.",
                context=parts(F, "* end bearing *", "crossbar *") + parts(S, "* knuckle", "* kingpin"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                "Connect the rack to both kingpins with 6M tie rods",
                parts(S, "* articulated tie rod 6M", "* rack pivot pin", "* knuckle tie pin"),
                "Center the rack in its channel and align both knuckles straight ahead. "
                "Join each outer end of the 2 × 8 rack carrier to its paired Ackermann crank arm using a thin 6M link, a 3/4 frictionless pin at the rack, and a smooth 2L pivot pin at the knuckle.",
                context=parts(F, "rack bottom slide bed", "rack guide rail *", "rack hard stop *", "crossbar *")
                + parts(S, "guided *", "* keyed arm *", "* knuckle", "* kingpin"),
                view=TOP,
                note="Slide the rack by hand left and right to both red hard stops. Verify symmetric wheel sweep and zero rubbing before mounting the pinion housing.",
            ),
            op(
                "Build the 88013 steering cradle lower legs",
                parts(F, "cradle base *", "cradle leg bottom brick *", "cradle leg plate *"),
                "Pin four black right-angle connectors onto the two 9L front rails with their horizontal pins pointing inboard. "
                "Slide a black 1 × 4 Technic brick onto each pair of pins and top each brick with two stacked 1 × 4 black plates.",
                context=parts(F, "front longitudinal rail *", "front nose dropper *"),
                view=ISO,
            ),
            op(
                "Pin the 11L steering motor spines",
                parts(F, "88013 cradle spine *", "cradle leg top *"),
                "Snap two black 1 × 1 Technic bricks (bores running left–right) onto each stacked leg tower. "
                "Pin a black 11L cradle spine inboard against each pair of 1 × 1 bricks using two 2L pins per side, extending forward for the 88013 motor and aft for the pinion housing.",
                context=parts(F, "cradle leg bottom brick *", "cradle leg plate *", "cradle base *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Build the double-bearing 6541 pinion housing",
                parts(F, "pinion front bearing brick", "pinion rear bearing brick",
                      "pinion bearing cheek *", "pinion roof *"),
                "Pin two flanking 1 × 1 Technic bricks inside the rear end of the 11L spines, capturing the front Z-bore 1 × 1 bearing brick between them. "
                "Add the rear Z-bore bearing brick and 1 × 1 corner cheeks behind it, then bridge the entire housing solidly with the two 1 × 3 side plates and 1 × 3 + 2 × 3 roof plates.",
                context=parts(F, "88013 cradle spine *", "cradle leg top *") + parts(S, "guided linear gear rack 1x4"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                "Install the 88013 motor, 7L shaft and 8T pinion",
                (*parts(S, "88013 centerline steering motor", "steering primary shaft",
                        "steering 8T reinforced pinion", "steering shaft * collar"),
                 *parts(F, "88013 mount pin *")),
                "Center the rack straight ahead. Seat the horizontal 88013 Powered Up L motor between the two 11L spines with its rotary hub facing aft and pin all four genuine side holes with 2L pins. "
                "Hold the reinforced 8T pinion between the two 6541 bearings (positively meshing with the 3743 rack below), slip the front half bush into the gap ahead of the front bearing, push the 7L axle from the rear straight through into the 88013 hub, and lock the rear tail with the second half bush.",
                context=parts(F, "88013 cradle spine *", "pinion *", "rack hard stop *")
                + parts(S, "guided linear gear rack 1x4", "guided rack carrier plate 2x8"),
                view=ISO_L,
                special="pinion-mesh",
                note="CAD verifies +1.77 mm positive radial tooth interlock between the 8T pinion and 3743 rack. Check smooth hand feel before wiring.",
            ),
            op(
                "Add the open-wheel bay framing accents",
                parts(F, "* susp frame accent *"),
                "Pin one dark-grey 3L beam above each side of the upper front crossbar using a 2L pin, then press a short 2L axle and dark-grey full bush into its outboard hole. "
                "These accents deliberately frame the open front wheel bays with over 8 mm clearance at full lock.",
                context=parts(F, "crossbar -40", "88013 cradle spine *"),
                view=ISO,
            ),
            op(
                "Build the 45° decorative column dashboard mount",
                parts(COL, "column riser *", "column front anchor *", "column cross lock axle",
                      "column anti-rotation axle", "column dashboard angle mount"),
                "Stack three black 1 × 1 bricks and three 1 × 1 Technic bricks on the pinion housing roof to form a solid three-point mount. "
                "Capture the dark-grey 45° angle connector (#4, 32192) between the two side bricks with a 3L cross axle and lock its forward socket with a 2L anti-rotation axle into the front brick.",
                context=parts(F, "pinion roof *", "88013 cradle spine *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Fit the short steering column and original 2741 wheel",
                parts(COL, "steering column short axle 5M", "steering column dash collar", "original 2741 steering wheel"),
                "Slide a light-grey half bush onto the 5L black axle, insert the lower end cleanly into the 45° socket of the angle mount, and press the original LEGO 72037 steering wheel onto the upper end.",
                context=parts(COL, "column *"),
                view=AFT,
                note="Per Milestone 3, the decorative steering column is rigidly integrated into the dashboard and independent of the powered steering drive.",
            ),
        ),
    ),
    (
        "Electronics, actuator and wiring",
        (
            op(
                "Build the rear BuWizz 3.0 Pro docks",
                parts(H, "hub vertical dock */180", "hub pin */180", "hub rear *"),
                "Pin the left (3L) and right (2L) rear fork beams beneath the rear end of the main chassis rails, drop a right-angle connector down from each fork, and attach a vertical 2L dock with an inward-facing 2L pin on each side.",
                context=parts(C, "longitudinal rail *", "upper side rail *", "90-degree rear chassis joint *"),
                view=ISO,
            ),
            op(
                "Build the front BuWizz 3.0 Pro docks",
                parts(H, "hub vertical dock */340", "hub pin */340", "hub right-angle dock *",
                      "hub dock lower pin *", "controller rail anchor *"),
                "Pin one 3 × 3 perpendicular block beneath each main chassis rail forward of the hub bay, then pin a vertical 2L dock and inward-facing 2L pin to each block.",
                context=parts(C, "longitudinal rail *", "upper side rail *") + parts(H, "hub vertical dock */180", "hub rear *"),
                view=ISO,
            ),
            op(
                "Seat the BuWizz 3.0 Pro controller",
                parts(H, "BuWizz hub"),
                "Lower the BuWizz 3.0 Pro into the central bay with its USB-C charging port and power button facing up and its four Powered Up ports toward the front. "
                "Press all four lower mounting holes cleanly onto the four inward-facing dock pins.",
                context=parts(C, "longitudinal rail *", "upper side rail *") + parts(H, "hub *"),
                view=ISO,
                spread=(0.0, -55.0, 0.0),
            ),
            op(
                "Assemble the left-side power-button actuator",
                parts(H, "power button *"),
                "Pin the dark-grey 2L keyed guide mount (60483) onto the left upper chassis rail with one 2L pin at z=280 and push the stationary 4L guide shaft (3705) vertically through its keyed bore into the rail below. "
                "Slide the 7L bridge bar onto the shaft at y=-46 (2.4 mm downward stroke to hard stop), cap the top of the guide shaft with a half-bush retention stop (1.2 mm upward travel), fit the red 2L plunger axle + cap (0.2 mm rest clearance above the BuWizz button dome), and fit the yellow thumb pad outboard.",
                context=parts(C, "upper side rail -1", "longitudinal rail -1") + parts(H, "BuWizz hub"),
                view=ISO_L,
                spread=(0.0, -45.0, 0.0),
                note="Press the yellow thumb pad gently: confirm ~1.2 mm tactile click onto the BuWizz silicone dome, hard over-travel stop at 2.4 mm on the 60483 mount, and positive upward stop on the top half bush.",
            ),
            op(
                "Install the three anchored cable clips",
                parts(H, "cable clip *"),
                "Pin two axle-and-pin sleeves (6536) onto the left and right upper rear motor rails to guide the two Power Functions drive leads. "
                "Pin the third sleeve onto the forward right upper chassis rail to retain the 88013 Powered Up steering lead.",
                context=parts(C, "upper side rail *") + rear("motor rail -40") + parts(H, "BuWizz hub"),
                view=ISO,
            ),
            op(
                "Route leads and bench-test open chassis",
                (),
                "Plug each BuWizz drive motor into its own Power Functions port and clip the slack through the left and right 6536 sleeves. "
                "Route the 88013 Powered Up lead neatly through the right-hand chassis window, under the rack bed, through the front right clip, and into a Powered Up port. "
                "With wheels off the ground, verify drive directions, slower sockets, and steering centering (±92.2° motor target, start at ±15° eq) before installing bodywork.",
                special="wiring",
                note="CAD routing lines verify >= 16 mm bend radii and zero plug/gear crossings. Confirm real cable slack and steering endpoints on the bench before proceeding.",
            ),
        ),
    ),
    (
        "Cockpit, dashboard and seat pan",
        (
            op(
                "Fit the seat pedestals and footwell ledges",
                parts(CK, "* seat pedestal *", "* fwd pedestal *", "* footwell ledge plate"),
                "Insert four upward-facing stud pins into the left and right upper chassis rails (two at the seat bay, two forward), cap each with a black 1 × 1 brick, and top the rear pair with 2 × 2 black plates and the forward pair with dark-grey 1 × 4 footwell ledges.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                "Add the racing pedals and cockpit side coaming",
                parts(CK, "* pedal *", "* coaming *"),
                "Build the dark-grey pedal plates with light-grey 1 × 1 cheese-slope racing pedals on the forward footwell ledges. "
                "Finish the left and right forward coaming walls with black 2 × 3 tie plates, 2 × 2 curved bows, and 1 × 2 tiles, and add the right-side mid coaming plate & bow—leaving the matching left-side pocket open for the yellow power-button thumb pad.",
                context=parts(CK, "* pedestal *", "* footwell ledge plate") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                "Build the black dashboard binnacle and gauge bezel",
                parts(CK, "cockpit dash *", "* dash *"),
                "Seat the stacked black 2 × 3 center plates and 1 × 2 curved binnacle hood across the top of the steering-column anchor bricks, add the left and right 2 × 4 wing plates, brow lock plates, 2 × 2 curved bows, outer 1 × 2 slopes, gauge hoods (54200), and light-grey 1 × 1 gauge tiles.",
                context=parts(COL, "column *", "steering column *") + parts(F, "pinion roof *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Build the removable quick-lift seat pan",
                parts(CK, "seat deck *"),
                "On the bench, assemble the unified removable seat pan from the black 4 × 8 main pan, underside center 2 × 4 spine tie + 2 × 2 spine riser (clearing both BuWizz drive motors while locking the rear deck with 4 positive studs), front 2 × 8 lip with smooth tiles, side bolster bridges + pads, and the rear 2 × 8 tie/riser bars topped with smooth backrest pads.",
                view=ISO,
            ),
            op(
                "Mount the stock 72037 seat backrest onto the pan",
                parts(CK, "*(#*)*"),
                "Attach the retained 40-piece black curved backrest and side bolsters from original LEGO 72037 squarely onto the rear riser of your quick-lift seat pan. "
                "Set this complete seat bucket aside—it snaps onto the four chassis seat pedestals together with Mario in Final Assembly so USB-C charging takes a single-module lift.",
                context=parts(CK, "seat deck *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
                donor_module="72037 seat backrest (40 pcs)",
            ),
        ),
    ),
    (
        "Side pods, rear engine and valance",
        (
            op(
                "Mount both bench-adapted original 72037 side pods",
                pods("pod rail stud pin *", "pod mount jumper *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                "Place two upward-facing stud pins into holes z=260 & z=280 of each black 7L pod side rail and top them with two black 1 × 2 jumper plates (15573) bridging the exact half-stud offset into stock underside plates #266/#272 (left) and #242/#245 (right). "
                "Remove only the conflicting internal stock pins (retaining white 1 × 6 tie plate #264/#240) on the bench, then snap each 100-piece pod shell straight onto its jumper studs.",
                context=parts(C, "pod side rail *", "pod outrigger *") + rear("gearbox cage rail -40"),
                view=ISO,
                special="pods-donor",
                donor_module="72037 side pod shells (2 × 100 pcs)",
            ),
            op(
                "Add the rear pod mounts and white/blue skirts",
                pods("pod rear pin *", "pod rear mount brick *", "pod rear white *", "pod rear blue *"),
                "Pin two black 1 × 1 Technic bricks outboard onto each upper rear gearbox cage rail (closing the rear motor-cage gap cleanly). "
                "Stack the white 2 × 4 belt brick, blue 2 × 4 skirt brick, blue 2 × 4 lower plate, and two white 2 × 2 outer side bows on each side.",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + rear("gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                "Cap the rear side-pod extensions in red",
                pods("pod rear red *"),
                "Bridge each rear pod skirt and its two black mounting bricks with a red 4 × 4 plate, then finish the contoured top surface with four red 2 × 2 curved slopes per side.",
                context=pods("pod rear mount brick *", "pod rear white *", "pod rear blue *"),
                view=AFT,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                "Build the full-height forward side-pod aero noses",
                pods("pod fwd *"),
                "Insert two upward-facing stud pins into the forward holes of each black 7L pod side rail. "
                "Build each full-height leading nose matching the stock side-pod profile from a blue 2 × 6 base, underside 2 × 4 blue chin brick, 2 × 4 blue riser, outer blue 2 × 2 bow, stepped white mid-belt + 1 × 2 outer slope, and red 2 × 2 + 1 × 2 curved top caps.",
                context=parts(C, "pod side rail *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                "Mount the intact original 72037 rear engine block",
                (*parts(RE, "* engine mount pin 40", "engine center mount plate"), *parts(RE, "*(#*)*")),
                "Insert two upward-facing stud pins into the forward black 13L rear transom crossbeam and bridge them with the black 2 × 6 engine mount plate. "
                "Seat the complete, unsplit 106-piece original 72037 engine housing (including its twin hinged intake caps) cleanly onto the mount plate.",
                context=parts(C, "rear transom crossbeam *", "rear engine upper rail *"),
                view=AFT,
                spread=(0.0, -50.0, 0.0),
                donor_module="72037 rear engine block (106 pcs)",
            ),
            op(
                "Install the twin exhausts with right manifold mirror",
                parts(EX, "right exhaust manifold connector (32016 mirror)", "*(#*)*"),
                "Add the symmetric black angled connector (32016) to the right manifold socket to mirror the original left side. "
                "Seat both unsplit original 72037 twin exhaust barrels onto the engine manifold mounts with their yellow outlet rings symmetric outboard.",
                context=parts(RE, "*(#*)*"),
                view=AFT,
                spread=(0.0, -35.0, -35.0),
                donor_module="72037 twin exhausts (29 pcs)",
            ),
            op(
                "Add the grounded black rear shrouds and brake accents",
                parts(RE, "* rear shroud *", "* rear brake accent"),
                "Pin two upward-facing stud pins into each black 5L rear engine upper rail, cap each side with a black 2 × 4 shroud plate, aft 2 × 2 black bow, stepped forward 2 × 2 plate + bow, and red 1 × 2 rear brake accent.",
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *") + rear("gearbox cage rail -40"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Finish the flush blue and white rear valance",
                parts(RE, "rear valance *", "* rear valance *"),
                "Insert six upward-facing stud pins along the rearmost 13L transom crossbeam. "
                "Snap on the white 1 × 3 center plate + smooth 1 × 3 tile, paired white 1 × 2 mid plates + curved slopes, and outer blue 1 × 2 wings + curved corners for a continuous gap-free rear valance.",
                context=parts(C, "rear transom crossbeam -180") + parts(RE, "* rear shroud *", "* rear brake accent"),
                view=AFT,
                spread=(0.0, -35.0, 0.0),
            ),
        ),
    ),
    (
        "Front bumper, fairings and hood",
        (
            op(
                "Slide on the intact stock bumper and lock with 5L axles",
                (*parts(FB, "*(#*)*"), *parts(F, "front bumper lock *")),
                "Remove only the internal stock front-axle remnants from the intact, unsplit 178-piece blue lower bumper and white front shoulders on the bench. "
                "Slide the intact shell straight aft onto the two black 7L bumper carrier rails, then lock it permanently by passing both 5L axles and four light-grey half-bush spacers horizontally through the carrier rails and stock #115/#365 Technic bricks.",
                context=parts(F, "front bumper carrier rail *", "front nose lower crossbeam *", "88013 cradle spine *"),
                view=ISO,
                spread=(0.0, 0.0, 65.0),
                donor_module="72037 bumper & shoulders (178 pcs)",
            ),
            op(
                "Build the continuous red inner nose fairing",
                parts(FB, "* nose cheek *"),
                "Snap the continuous red 2 × 8 fairing base plates onto both 88013 cradle top brick pairs (z=510 & z=570), build the unbroken 1 × 8 red inner walls, and finish both outer lower cheeks with paired sleek 1 × 4 double-curved red bows (93273).",
                context=parts(F, "cradle leg top brick *", "88013 cradle spine *") + parts(FB, "*(#*)*"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Build the continuous sculpted white shoulders",
                parts(FB, "* raised shoulder *", "* shoulder nose taper"),
                "Lock one monolithic white 4 × 6 shoulder deck (3032) onto each red nose wall spanning from the dashboard back to the nose, top the outer edge with three flush white 2 × 2 curved bows per side, and add the forward white 1 × 2 nose taper slope strictly inboard of the exposed front tyres (> 8 mm calibration clearance).",
                context=parts(FB, "* nose cheek *", "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                "Build the vertical red hood-to-dashboard cowl ramp",
                parts(FB, "* upper cowl wall", "* shoulder inner red fillet", "* shoulder fwd *", "* cowl bridge *", "cowl bridge *"),
                "Build the 1 × 4 red vertical cowl walls locking the white shoulders directly up into the black dashboard wings, finish the inner shoulder step with sleek red 1 × 4 & 1 × 2 curved fillets, and bridge the central cowl ramp across the nose with interlocked red plates and curved bows closing the hood-to-dashboard gap.",
                context=parts(FB, "* raised shoulder *", "* nose cheek *") + parts(CK, "cockpit dash *", "* dash *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                "Bench-adapt and drop on the removable red front hood",
                parts(FH, "front hood hinge tie plate", "*(#*)*"),
                "Remove the conflicting rear internal underside hinge spine bricks from the intact 107-piece red front hood on the bench (retaining forward hinge bricks #1406/#1442/#1445/#1446) and install the compact black 2 × 2 hinge tie plate so it clears the horizontal 88013 motor while engaging the stock towball hinge cleanly. "
                "Drop the complete red hood straight downward onto the nose and cowl—it lifts vertically as a single service module.",
                context=parts(FB, "*(#*)*", "* nose cheek *", "* raised shoulder *", "cowl bridge *")
                + parts(S, "88013 centerline steering motor"),
                view=ISO,
                spread=(0.0, -65.0, 0.0),
                donor_module="72037 red front hood (107 pcs)",
            ),
        ),
    ),
    (
        "Flush-hubcap wheels",
        (
            op(
                "Fit both rear donor wheels and flush yellow hubcaps",
                rear("rim", "tyre", "wheel cap thrust collar", "rear hubcap adapter", "stock rear hubcap*"),
                "Slide each original large rear tyre and rim onto its 10L wheel axle flush against the outer half bush. "
                "Add the light-grey outer thrust half bush, round 2 × 2 axle plate adapter, and snap the printed yellow rear hubcap flush onto the adapter.",
                context=rear("wheel axle", "outer bearing T", "wheel outer collar"),
                view=AFT,
                special="rear-wheel",
            ),
            op(
                "Fit both front spindles, wheels and flush hubcaps",
                parts(S, "* spindle", "* spindle inner collar", "* spindle inner spacer",
                      "* original rim", "* original tyre", "* outer thrust collar",
                      "* hubcap adapter", "* original yellow hubcap"),
                "Pass each 6L front spindle through its knuckle with one light-grey inner half bush inboard and one full bush spacer outboard. "
                "Slide on the original front rim + tyre, outer half bush, round 2 × 2 plate adapter, and printed yellow front hubcap flush. "
                "Sweep the steering through full lock and confirm > 8 mm tyre clearance everywhere.",
                context=parts(S, "* knuckle", "* kingpin") + parts(F, "* end bearing *"),
                view=ISO,
                special="front-stack",
            ),
        ),
    ),
)


def select(ordered, rules):
    """Select placements matching any (section, fnmatch_pattern) rule in deterministic model order."""
    out = []
    seen = set()
    for sec, p in ordered:
        if any(r_sec == sec and fnmatchcase(p.name, r_pat) for r_sec, r_pat in rules):
            if p.name not in seen:
                out.append(p)
                seen.add(p.name)
    return out


def build_plan(kart):
    """Validate 100% exact placement coverage and return ordered (chapter, Operation, new, previous) list."""
    ordered = [
        (sec, p)
        for sec, plist in kart.sections.items()
        if sec not in MARIO_SECTIONS
        for p in plist
    ]
    accounted = set()
    plan = []
    for chapter, operations in CHAPTERS:
        recent = []
        for step in operations:
            for rule in (*step.take, *step.context):
                if not select(ordered, (rule,)):
                    raise ValueError(f"{step.title}: no such placement matches {rule!r}")
            new = select(ordered, step.take)
            names = {p.name for p in new}
            if names & accounted or len(names) != len(new):
                raise ValueError(f"{step.title}: repeated placement {sorted(names & accounted)}")
            extra = select(ordered, step.context)
            unbuilt = [p.name for p in extra if p.name not in accounted]
            if unbuilt:
                raise ValueError(f"{step.title}: unbuilt context {unbuilt[:6]}")
            previous = list({p.name: p for p in [*extra, *recent]}.values())
            plan.append((chapter, step, new, previous))
            recent.extend(new)
            accounted.update(names)

    expected = {p.name for _, p in ordered}
    if accounted != expected:
        missing = sorted(expected - accounted)
        raise ValueError(f"Unassigned instruction placements ({len(missing)}): {missing[:15]}")
    return plan


if __name__ == "__main__":
    from ldraw.cad.model import Kart
    k = Kart()
    plan = build_plan(k)
    print(f"Verified 100% coverage across {len(plan)} steps in {len(CHAPTERS)} chapters!")
    for idx, (ch, op_item, new, prev) in enumerate(plan, 1):
        custom_n = sum(1 for p in new if "(#" not in p.name)
        stock_n = len(new) - custom_n
        print(f"  Step {idx:02d} [{ch:36s}] {op_item.title:54s} | +{custom_n:2d} custom, +{stock_n:3d} stock")
