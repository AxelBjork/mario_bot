"""Ordered LEGO-set-grade workbench build steps for LEGO 72037 RC V5 Milestone 3.

Every non-Mario placement in Kart() (1,268 pieces) is assigned to exactly one step
with strict dependency checking (zero missing pieces, zero duplicates, zero
out-of-order context). Steps follow single-layer LEGO Technic/System pacing so
pins and inner bricks are always visible before outer layers cover them.

Intact original LEGO 72037 exterior shells are prepared via illustrated bench-prep
pages (showing the exact donor parts to remove) with temporary openings for the lock axles.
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

ISO = (1.0, -1.10, 1.12)
ISO_L = (-1.0, -1.10, 1.12)
AFT = (1.0, -1.10, -1.12)
AFT_L = (-1.0, -1.10, -1.12)
LOW = (1.0, 0.92, 1.10)
LOW_L = (-1.0, 0.92, 1.10)
LOW_AFT = (1.0, 0.88, -1.05)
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
    donor_module: str = ""
    context_only: bool = False
    attach: tuple = ()
    paired: bool = False
    subassembly: str = ""
    zoom_focus: bool = False
    anchor: tuple = ()
    set_aside: bool = False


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
    context_only=False,
    attach=(),
    paired=False,
    subassembly="",
    zoom_focus=False,
    anchor=(),
    set_aside=False,
):
    return Operation(
        title=title,
        take=take,
        instruction=instruction,
        context=context,
        view=view,
        note=note,
        spread=spread,
        special=special,
        donor_module=donor_module,
        context_only=context_only,
        attach=attach,
        paired=paired,
        subassembly=subassembly,
        zoom_focus=zoom_focus,
        anchor=anchor,
        set_aside=set_aside,
    )


# Reusable patterns for completed bench subassemblies when attaching to the kart.
REAR_CAGE_BASE = rear(
    "motor",
    "motor rail *",
    "gearbox cage rail *",
    "motor pin *",
    "motor cage exit rail",
    "cage exit pin *",
    "box vertical web *",
    "web pin *",
    "upper bearing web",
    "outer bearing inner web pin",
)
REAR_DRIVE_ALL = rear("*")
FRONT_CROSSBOX_PARTS = parts(
    F,
    "crossbar *",
    "* end bearing *",
    "* crossbox upper cap",
    "crossbox through-pin *",
    "crossbox upper lock pin *",
    "crossbox lower lock pin *",
)
RACK_BED_SUBASSEMBLY = parts(
    F,
    "rack bed support strut *",
    "rack bed strut pin *",
    "rack bottom slide bed",
)
RACK_SLIDER_SUBASSEMBLY = parts(
    S,
    "guided *",
    "rack upper glide tile *",
    "rack slider lock pin *",
)
HUB_CRADLE_SUBASSEMBLY = parts(
    H,
    "BuWizz hub",
    "hub vertical dock *",
    "hub pin *",
    "hub rear integrated pin *",
    "hub rear fork *",
    "hub rear rail pin *",
    "hub dock lower pin *",
    "hub right-angle dock *",
    "controller rail anchor *",
)
JOINTS = parts(S, "* articulated tie rod 6M", "* rack pivot *")
MOTOR = parts(S, "88013 centerline steering motor")
LOWER_RAILS = MOTOR + parts(F, "88013 motor lower rail *", "88013 mount pin *")
CRADLE = LOWER_RAILS + parts(
    F, "88013 strap *", "88013 rail vertical strap *", "88013 cradle spine *",
    "cradle leg top *", "pinion bearing cheek */470",
)
STOP_BRACKETS = parts(F, "steering hard stop bracket *", "steering hard stop pin *")
BUTTON_BAR = parts(H, "power button bridge bar", "power button plunger *", "power button thumb *")

# Donor source IDs ordered from the exposed shoulder down to the axle corridor.
BUMPER_TRIM = (122, 123, 124, 127)
BUMPER_TOP = (125, 126, 375, *range(1322, 1335), 1391, 1392)
BUMPER_PANEL = (*range(698, 705), *range(706, 710), *range(715, 718),
                1281, 1395, 1396, 1397, 1520, 1522, 1523, 1524, 1859)
BUMPER_UNDER = (199, 697, 711)
BUMPER_CORE = (705, 710, 712, 713, 714)
BUMPER_LAYERS = (BUMPER_TOP, BUMPER_PANEL, BUMPER_TRIM, BUMPER_UNDER, BUMPER_CORE)


def bumper_layer(ids):
    return parts(FB, *(f"*(#{i})" for i in ids))


def open_bumper(name):
    if "(#" not in name:
        return False
    source_id = int(name.split("(#")[1].rstrip(")"))
    return all(source_id not in layer for layer in BUMPER_LAYERS)


OPEN_BUMPER = ((FB, open_bumper),)

REAR_POD_SKIRT_SUBASSEMBLY = pods(
    "pod rear blue *",
    "pod rear white *",
    "pod rear red *",
)
COWL_BRIDGE_SUBASSEMBLY = parts(
    FB,
    "* cowl bridge *",
    "cowl bridge *",
)


CHAPTERS = (
    # =========================================================================
    # CHAPTER 1: REAR DRIVE CAGES (Mirrored Left & Right bench subassemblies)
    # =========================================================================
    (
        "Rear drive cages",
        (
            op(
                "Identify the slower motor sockets",
                rear("motor"),
                "Hold the two BuWizz motors as mirror images. You will drive the gears from the circled rear socket on each motor.",
                note="Tip: If you want to verify first, test both sockets at the same low power — the socket that spins more slowly is the high-torque slow output.",
                special="motor",
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Align the 9L inner bottom rails",
                rear("motor rail 40"),
                "Hold the inner 9L rails against the bottom row of motor holes. Keep the outside faces open.",
                view=LOW_AFT,
                spread=(36, 0, 0),
                subassembly="LEFT & RIGHT DRIVE UNITS",
                paired=True,
            ),
            op(
                "Pin the inner bottom rails to the motors",
                rear("motor pin 40/*"),
                "Push each long end through the 9L rail first and into the motor. The collar stays outside the rail with one stud of pin exposed.",
                view=LOW_AFT,
                spread=(48, 0, 0),
                subassembly="LEFT & RIGHT DRIVE UNITS",
                paired=True,
            ),
            op(
                "Snap the 15L outer bottom rails onto the pins",
                rear("gearbox cage rail 40"),
                "Press one dark-grey 15L beam onto the protruding blue pins on each side. Notice the longer overhang points toward the front.",
                view=LOW_AFT,
                spread=(48, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Align the 9L inner top rails",
                rear("motor rail -40"),
                "Hold the inner 9L rails against the top row of motor holes. Keep the outside faces open.",
                view=AFT,
                spread=(36, 0, 0),
                subassembly="LEFT & RIGHT DRIVE UNITS",
                paired=True,
            ),
            op(
                "Pin the inner top rails to the motors",
                rear("motor pin -40/*"),
                "Push each long end through the 9L rail first and into the motor. The collar stays outside the rail with one stud of pin exposed.",
                view=AFT,
                spread=(48, 0, 0),
                subassembly="LEFT & RIGHT DRIVE UNITS",
                paired=True,
            ),
            op(
                "Snap the 11L outer top rails onto the pins",
                rear("gearbox cage rail -40"),
                "Press one dark-grey 11L beam onto the protruding top blue pins on each side.",
                view=AFT,
                spread=(48, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Add three black pins inside the front of each 15L rail",
                rear("cage exit pin *"),
                "Push three black 2L pins inward into the front holes of each 15L bottom rail, skipping the second hole from the front.",
                view=(1.0, 0.80, 1.12),
                spread=(-32, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Attach the 5L front mounting tabs",
                rear("motor cage exit rail"),
                "Press one dark-grey 5L beam onto the three inside pins on each side, leaving two open holes at the very front.",
                view=(1.0, 0.80, 1.12),
                spread=(-38, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Insert the four upright-frame pins on each side",
                rear("web pin *"),
                "Push two black 2L pins into the 11L top rail and two into the 15L bottom rail on each side.",
                view=ISO,
                spread=(32, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Attach the two upright 5L frame braces",
                rear("box vertical web *"),
                "Press two vertical dark-grey 5L beams onto the four pins on each side to tie the top and bottom rails together.",
                view=ISO,
                spread=(42, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
            op(
                "Pin on the upper 3L rear spacer beam",
                rear("outer bearing inner web pin", "upper bearing web"),
                "Push one black pin into the rear of each 11L top rail and press on a dark-grey 3L beam, leaving its back hole open.",
                view=AFT,
                spread=(38, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT DRIVE UNITS",
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 2: REAR 3:1 GEARBOXES (Mirrored Left & Right bench subassemblies)
    # =========================================================================
    (
        "Rear 3:1 gearboxes",
        (
            op(
                "Pin the inner 13L bearing rail onto the uprights",
                rear("bearing rail 160", "gearbox front cross tie *"),
                "Hold a black 13L beam behind the two upright 5L braces and push two blue 3L pins in (long end inward), leaving their short tips sticking out.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(42, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
            op(
                "Pin the 3L rear spacer onto the back of the 13L rail",
                rear("rear gearbox cross tie spacer", "gearbox rear cross tie *"),
                "Set a dark-grey 3L spacer against the back end of the 13L beam and lock it with two blue 3L pins, leaving their short tips sticking out.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(42, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
            op(
                "Place the two inner half bushes",
                rear("input thrust inner", "wheel inner collar"),
                "Set two light-grey half bushes on the inside of the 13L rail right in front of the motor socket and the rear wheel hole.",
                context=rear("motor", "bearing rail 160", "box vertical web *", "rear gearbox cross tie spacer"),
                view=AFT,
                special="rear-stack",
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
                context_only=True,
            ),
            op(
                "Hold the small 8T and large 24T gears in mesh",
                rear("pinion", "driven gear"),
                "Hold the small 8-tooth gear lined up with the circled motor socket and mesh the large 24-tooth gear behind it.",
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar", "rear gearbox cross tie spacer"),
                view=AFT,
                spread=(36, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
                context_only=True,
            ),
            op(
                "Slide in the 6L input axle and 8L wheel axle",
                rear("input axle", "wheel axle"),
                "Slide the black 6L axle all the way into the motor socket. Slide the black 8L axle through the large gear until it sits flush with the inner half bush.",
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar", "pinion", "driven gear", "rear gearbox cross tie spacer"),
                view=AFT,
                special="rear-stack",
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
                context_only=True,
            ),
            op(
                "Close each gearbox with the outer 13L rail",
                rear("bearing rail 200"),
                "Slide a black 13L beam over both axles and press it firmly onto all four protruding blue 3L pins.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(52, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
            op(
                "Insert the T-brace pins and 2L vertical spacer",
                rear("outer bearing vertical spacer", "outer bearing round pin", "outer bearing brace pin", "outer bearing brace lower pin"),
                "Fit the dark-grey 2L spacer above the 13L rail, push one blue 3L pin through the upper 3L beam and spacer, and add two black pins below it.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(42, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
            op(
                "Press on the outer T-braces",
                rear("outer bearing T"),
                "Slide each black 3 × 3 T-beam over both axles and press it firmly onto the three pins.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(48, 0, 0),
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
            op(
                "Lock both axles with outer half bushes",
                rear("input outer collar", "wheel outer collar"),
                "Press a light-grey half bush snugly against the T-beam on each axle. Spin both wheel axles by hand to verify smooth, free rotation.",
                context=REAR_CAGE_BASE,
                view=AFT,
                spread=(38, 0, 0),
                note="Both rear drive units are complete! Set them aside briefly while you start the central chassis rails.",
                paired=True,
                subassembly="LEFT & RIGHT GEARBOXES",
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 3: MAIN CHASSIS AND REAR BRIDGE
    # =========================================================================
    (
        "Main chassis and rear bridge",
        (
            op(
                "Place the splice pins in the two 13L main rails",
                parts(C, "longitudinal rail *", "mid rail splice pin *"),
                "Lay out two black 13L rails. Insert three black 2L pins and one blue 3L pin (on the left rail, long end pointing up).",
                view=ISO,
                spread=(0, -34, 0),
                anchor=parts(C, "longitudinal rail *"),
                context_only=True,
                subassembly="CHASSIS RAILS",
                note="Important: Keep the single blue 3L pin on the LEFT rail — its tall tip mounts the power button later.",
            ),
            op(
                "Press the two 9L upper rails onto the pins",
                parts(C, "upper side rail *"),
                "Press one dark-grey 9L beam down onto each 13L rail, leaving the blue pin sticking straight up on the left side.",
                context=parts(C, "longitudinal rail *", "mid rail splice pin *"),
                view=ISO,
                spread=(0, -40, 0),
                context_only=True,
                subassembly="CHASSIS RAILS",
            ),
            op(
                "Insert the rear corner-block pins",
                parts(C, "lower chassis joint pin *", "rear chassis tie *"),
                "Flip the two rails upside down and push two black 2L pins into the back end of each 13L rail.",
                context=parts(C, "longitudinal rail *", "upper side rail *", "mid rail splice pin *"),
                view=LOW,
                spread=(0, 32, 0),
                context_only=True,
                subassembly="CHASSIS RAILS",
            ),
            op(
                "Attach the two 3 × 3 rear corner blocks",
                parts(C, "90-degree rear chassis joint *"),
                "Press a dark-grey 3 × 3 perpendicular block onto each pair of pins, with the two open side holes facing outward.",
                context=parts(C, "longitudinal rail *", "upper side rail *", "mid rail splice pin *", "lower chassis joint pin *", "rear chassis tie *"),
                view=LOW,
                spread=(0, 40, 0),
                context_only=True,
                subassembly="CHASSIS RAILS",
            ),
            op(
                "Join both rear drive units to the main rails",
                parts(C, "rear chassis face pin *"),
                "Turn the rails right-side up. Align each rear drive unit's 5L tab with the corner block and push two black 2L pins in from the outside on each side.",
                context=parts(C, "longitudinal rail *", "upper side rail *", "90-degree rear chassis joint *")
                + rear("motor", "motor rail *", "gearbox cage rail *", "motor cage exit rail", "box vertical web *", "bearing rail *", "outer bearing T", "input axle", "wheel axle", "pinion", "driven gear", "input outer collar", "wheel outer collar", "rear gearbox cross tie spacer", "gearbox *"),
                view=ISO,
                spread=(0, 0, 36),
                special="join-drives",
            ),
            op(
                "Add the forward crossbeam pins underneath",
                parts(C, "forward cross tie pin *"),
                "Flip the chassis upside down and push four black 2L pins into the front holes of the two 13L rails.",
                view=LOW,
                spread=(0, 34, 0),
            ),
            op(
                "Snap on the two 11L forward crossbeams",
                parts(C, "pinned middle cross tie *"),
                "Press two dark-grey 11L beams onto the four underside pins to lock the left and right rails squarely together.",
                view=LOW,
                spread=(0, 44, 0),
            ),
            op(
                "Fit the L-shaped side-pod outriggers",
                parts(C, "pod outrigger */260", "pod outrigger inner pin */260", "pod outrigger outer pin */240"),
                "On each side, attach a black 2 × 4 L-beam with a blue axle-pin (axle end into the L-beam!) and add one black 2L pin pointing up at the outer corner.",
                view=LOW,
                spread=(0, 38, 0),
            ),
            op(
                "Fit the straight 5L side-pod outriggers",
                parts(C, "pod outrigger */300", "pod outrigger inner pin */300", "pod outrigger outer pin */300"),
                "Pin a black 5L beam parallel to each L-beam with one black pin into the chassis rail and one pin pointing up at the outer tip.",
                view=LOW,
                spread=(0, 38, 0),
            ),
            op(
                "Press on both 7L side-pod rails",
                parts(C, "pod side rail *"),
                "Turn the chassis right-side up and press a black 7L beam down onto the two outer pins on each side.",
                view=ISO,
                spread=(0, -40, 0),
            ),
            op(
                "Add four pins inside the inner rear gearbox rails",
                parts(C, "rear bridge riser pin *"),
                "Push two black 2L pins inward into the back of each inner 13L gearbox rail.",
                context=rear("bearing rail 160", "rear gearbox cross tie spacer"),
                view=AFT,
                spread=(0, -30, 0),
                zoom_focus=True,
            ),
            op(
                "Attach the four upright 3L rear bridge posts",
                parts(C, "rear bridge riser -1/*", "rear bridge riser 1/*"),
                "Press four vertical black 3L beams onto those four pins.",
                context=parts(C, "rear bridge riser pin *") + rear("bearing rail 160", "rear gearbox cross tie spacer"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Fit the four right-angle connectors atop the posts",
                parts(C, "rear bridge angle conn *"),
                "Press a black right-angle pin connector onto the top hole of each upright post, with all four open holes facing straight up.",
                context=parts(C, "rear bridge riser -1/*", "rear bridge riser 1/*") + rear("bearing rail 160"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Pin the two 13L rear crossbeams across the posts",
                parts(C, "rear transom crossbeam *", "rear bridge stack pin *"),
                "Set both black 13L beams across the four connectors and push four light-grey 3L pins straight down (long end first), leaving their short tips sticking up.",
                context=parts(C, "rear bridge riser -1/*", "rear bridge riser 1/*", "rear bridge angle conn *"),
                view=AFT,
                spread=(0, -44, 0),
                zoom_focus=True,
            ),
            op(
                "Snap on the two 5L upper engine rails",
                parts(C, "rear engine upper rail *"),
                "Press one black 5L beam down onto each pair of protruding light-grey 3L pins.",
                context=parts(C, "rear transom crossbeam *", "rear bridge stack pin *", "rear bridge angle conn *"),
                view=AFT,
                spread=(0, -42, 0),
                zoom_focus=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 4: FRONT FRAME AND RACK CHANNEL
    # =========================================================================
    (
        "Front frame and rack channel",
        (
            op(
                "Build the lower front crossbeam and tie bar",
                parts(F, "crossbar 0", "crossbar lower tie", "crossbar lower tie pin *", "* end bearing 20"),
                "On the bench, pin the black 9L lower tie bar beneath the center of the dark-grey 15L beam using two black 2L pins, and set two dark-grey 5L beams under its outer ends (leaving one hole sticking out at each end).",
                view=ISO,
                context_only=True,
                subassembly="FRONT CROSSBOX SUBASSEMBLY",
            ),
            op(
                "Push four 3L pins and two 2L lock pins into the lower stack",
                parts(F, "crossbox through-pin *", "crossbox lower lock pin *"),
                "Push four light-grey 3L pins straight down through the 15L and 5L beams (leaving short tips sticking up), plus two black 2L pins locking the middle holes of the lower 5L beams.",
                context=parts(F, "crossbar 0", "crossbar lower tie", "* end bearing 20"),
                view=ISO,
                spread=(0, -38, 0),
                context_only=True,
                subassembly="FRONT CROSSBOX SUBASSEMBLY",
            ),
            op(
                "Stack the two upper 5L end bearings",
                parts(F, "* end bearing -20"),
                "Press two dark-grey 5L beams down onto the four protruding light-grey pins.",
                context=parts(F, "crossbar 0", "crossbar lower tie", "* end bearing 20", "crossbox through-pin *", "crossbox lower lock pin *"),
                view=ISO,
                spread=(0, -40, 0),
                context_only=True,
                subassembly="FRONT CROSSBOX SUBASSEMBLY",
            ),
            op(
                "Add the two dark-grey 3L upper crossbox caps",
                parts(F, "crossbox upper lock pin *", "* crossbox upper cap"),
                "Insert two black 2L pins into the middle holes of the upper 5L beams and press a dark-grey 3L cap beam onto each pin pointing inward. Keep the outer end holes open for the steering kingpins.",
                context=parts(F, "crossbar 0", "crossbar lower tie", "* end bearing *", "crossbox through-pin *"),
                view=ISO,
                spread=(0, -42, 0),
                context_only=True,
                subassembly="FRONT CROSSBOX SUBASSEMBLY",
            ),
            op(
                "Pin the two 3L front spacers onto the chassis",
                parts(F, "front chassis spacer rail *") + parts(C, "chassis front stack pin *"),
                "Set two black 3L spacers across the two 11L crossbeams and push four light-grey 3L pins straight down (long end first), leaving their short tips sticking up.",
                context=parts(C, "longitudinal rail *", "pinned middle cross tie *"),
                view=ISO,
                spread=(0, -40, 0),
                zoom_focus=True,
            ),
            op(
                "Press the two 9L front rails onto the pins",
                parts(F, "front longitudinal rail *"),
                "Press two black 9L beams down onto the four protruding light-grey pins so they extend forward from the nose.",
                context=parts(C, "pinned middle cross tie *", "chassis front stack pin *") + parts(F, "front chassis spacer rail *"),
                view=ISO,
                spread=(0, -44, 0),
                zoom_focus=True,
            ),
            op(
                "Slide the front crossbox onto the front rails",
                (),
                "From the front, slide the crossbox back along both open 9L rails. Nest the rails between the crossbar and upper caps before adding either lock axle.",
                context=parts(C, "pinned middle cross tie *") + parts(F, "front longitudinal rail *", "front chassis spacer rail *"),
                attach=FRONT_CROSSBOX_PARTS,
                view=ISO,
                spread=(0, 0, 100),
                zoom_focus=True,
            ),
            op(
                "Lock the front crossbox to the rails with two 5L axles",
                parts(F, "front crossbox lock *"),
                "Drop a black 5L axle straight down through each 3L upper cap, 9L front rail, 15L crossbar, and 9L lower tie bar. Lock both top and bottom tips with light-grey half bushes.",
                context=parts(F, "crossbar *", "* crossbox upper cap", "* end bearing *", "front longitudinal rail *"),
                view=ISO,
                special="front-lock-axles",
                zoom_focus=True,
            ),
            op(
                "Attach the two 3L nose droppers under the front rails",
                parts(F, "front nose dropper -1", "front nose dropper 1", "front nose dropper pin *"),
                "Flip the kart upside down. Hold one black 3L nose dropper under the forward tip of each 9L front rail and push a light-grey 3L pin through the middle hole (leaving the rear hole open for the motor-cradle pin).",
                context=parts(F, "front longitudinal rail *", "crossbar *"),
                view=LOW,
                spread=(0, 38, 0),
                zoom_focus=True,
            ),
            op(
                "Add two pins under the nose droppers",
                parts(F, "front nose dropper bot pin *"),
                "Push one black 2L pin into the frontmost underside hole of each 3L nose dropper.",
                context=parts(F, "front longitudinal rail *", "front nose dropper -1", "front nose dropper 1", "front nose dropper pin *"),
                view=LOW,
                spread=(0, 34, 0),
                zoom_focus=True,
            ),
            op(
                "Attach the two 9L lower nose crossbeams",
                parts(F, "front nose lower crossbeam *"),
                "Press two black 9L beams across the underside pins to frame the lower front bumper mount.",
                context=parts(F, "front longitudinal rail *", "front nose dropper *", "front nose dropper bot pin *"),
                view=LOW,
                spread=(0, 44, 0),
                zoom_focus=True,
            ),
            op(
                "Pin on the four bumper angle connectors",
                parts(F, "front nose angle pin *", "front nose angle conn *"),
                "Turn the kart right-side up. Pin four black right-angle connectors onto the lower nose beams with their horizontal pins pointing inward toward the centerline.",
                context=parts(F, "front nose dropper *", "front nose lower crossbeam *", "front longitudinal rail *"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Slide on the two 5L front bumper carrier rails",
                parts(F, "front bumper carrier rail *"),
                "Press one black 5L beam onto each pair of inward-pointing pins. These two rails will carry the front bumper later.",
                context=parts(F, "front nose dropper *", "front nose lower crossbeam *", "front nose angle conn *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Build the steering rack slide bed on the bench",
                RACK_BED_SUBASSEMBLY,
                "On the bench, pin two black 3L support struts underneath the ends of a dark-grey 7L beam using two black 2L pins.",
                view=LOW,
                spread=(0, 32, 0),
                anchor=parts(F, "rack bottom slide bed"),
                context_only=True,
                subassembly="RACK BED SUBASSEMBLY",
            ),
            op(
                "Set the rack slide bed onto the chassis",
                (),
                "Place the assembled rack slide bed forward of the 11L crossbeam so its rear strut holes line up with the front 11L crossbeam.",
                context=parts(C, "pinned middle cross tie *") + parts(F, "front longitudinal rail *", "crossbar *"),
                attach=RACK_BED_SUBASSEMBLY,
                view=ISO,
                spread=(0, -42, 0),
                zoom_focus=True,
            ),
            op(
                "Place the rear rack guide rail on two full bushes",
                parts(F, "rack guide rail rear", "rack guide rear spacer *"),
                "Set two light-grey full bushes on the back corners of the rack bed and rest a dark-grey thin 7L beam across them.",
                context=parts(C, "pinned middle cross tie *") + RACK_BED_SUBASSEMBLY,
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Lock the rear rack guide with plain 4L axles",
                parts(F, "rack guide rear lock axle *", "rack guide rear * retainer *"),
                "Slide two black 4L axles straight down through the guide rail, bushes, and 11L crossbeam. Cap both top and bottom ends with light-grey half bushes.",
                context=parts(C, "pinned middle cross tie *") + RACK_BED_SUBASSEMBLY + parts(F, "rack guide rail rear", "rack guide rear spacer *"),
                view=LOW_AFT,
                special="rack-guide",
                context_only=True,
            ),
            op(
                "Place the front rack guide rail and lower 7L tie bar",
                parts(F, "rack guide rail front", "rack guide front spacer *", "rack guide front lower tie"),
                "Set two light-grey full bushes on the front corners of the rack bed, rest the second dark-grey thin 7L beam across them, and hold the black 7L tie bar directly underneath the struts.",
                context=parts(C, "pinned middle cross tie *") + RACK_BED_SUBASSEMBLY + parts(F, "rack guide rail rear", "rack guide rear *"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Lock the front rack guide with stopped 4L axles",
                parts(F, "rack guide front lock axle *", "rack guide front bot retainer *"),
                "Drop two dark-grey 4L stopped axles down from above until their heads sit flush on the guide rail, passing through the lower 7L tie bar, then cap both tips underneath with half bushes.",
                context=parts(C, "pinned middle cross tie *") + RACK_BED_SUBASSEMBLY + parts(F, "rack guide rail front", "rack guide front spacer *", "rack guide front lower tie"),
                view=LOW,
                special="rack-guide",
                context_only=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 5: POWERED STEERING AND COLUMN
    # =========================================================================
    (
        "Powered steering and column",
        (
            op(
                "Insert three stud pins into the 3L rack slider",
                parts(S, "guided rack slider beam 3M", "rack slider lock pin *"),
                "On the bench, push three light-grey half-pins into a light-grey 3L beam with their studs all facing up.",
                view=ISO,
                spread=(0, -30, 0),
                anchor=parts(S, "guided rack slider beam 3M"),
                context_only=True,
                subassembly="STEERING RACK SUBASSEMBLY",
            ),
            op(
                "Press the 2 × 8 Technic plate onto the slider",
                parts(S, "guided rack carrier plate 2x8"),
                "Center a black 2 × 8 Technic plate straight down onto the three studs.",
                context=parts(S, "guided rack slider beam 3M", "rack slider lock pin *"),
                view=ISO,
                spread=(0, -38, 0),
                context_only=True,
                subassembly="STEERING RACK SUBASSEMBLY",
            ),
            op(
                "Attach the 1 × 4 gear rack and two smooth tiles",
                parts(S, "guided linear gear rack 1x4", "rack upper glide tile *"),
                "Press the black 1 × 4 gear rack onto the back center studs (teeth up) and snap two light-grey 1 × 2 smooth tiles in front of it.",
                context=parts(S, "guided rack slider beam 3M", "rack slider lock pin *", "guided rack carrier plate 2x8"),
                view=ISO,
                spread=(0, -40, 0),
                context_only=True,
                subassembly="STEERING RACK SUBASSEMBLY",
            ),
            op(
                "Fit both rods on the loose rack",
                JOINTS,
                "Fit each rod below the plate before adding the lower half bush. Test one joint first using the illustrated A/B comparison at the end of this guide.",
                context=RACK_SLIDER_SUBASSEMBLY,
                view=ISO,
                subassembly="STEERING RACK SUBASSEMBLY",
                context_only=True,
                special="front-tie-rods",
                note="A is shown throughout. Choose one configuration for both pivots. Check seating, free rotation and retention before closing the guides.",
            ),
            op(
                "Drop the steering rack into its channel",
                (),
                "Lower the rack with both rods extended straight down between the two thin guide rails. Slide it left and right by hand to check smooth travel.",
                context=parts(F, "rack bottom slide bed", "rack guide rail *", "rack guide * spacer *", "rack guide * retainer *"),
                attach=RACK_SLIDER_SUBASSEMBLY + JOINTS,
                view=ISO,
                spread=(0, -44, 0),
                zoom_focus=True,
            ),
            op(
                "Fit both reversed front steering knuckles and 6L kingpins",
                parts(S, "* knuckle", "* kingpin", "* lower kingpin bush"),
                "Hold each 42003 steering block between the 5L end bearings with its wheel-axle hole TRAILING BEHIND the kingpin (for +8 mm positive trail) and pointing outward. Drop a 6L axle down through the stack and lock the bottom with a half bush.",
                context=parts(F, "* end bearing *", "crossbar *"),
                view=ISO,
                special="front-kingpin",
                paired=True,
                context_only=True,
            ),
            op(
                "Seat the outer tie pins in the rod ends",
                parts(S, "* knuckle tie pin"),
                "Centre the rack. Fit the SHORT end of each tan 32002 down into the outer rod hole. Leave its collar on top and long end up for the two arms.",
                context=JOINTS + parts(S, "* kingpin", "* knuckle"),
                view=ISO,
                spread=(0, -36, 0),
                context_only=True,
            ),
            op(
                "Stack the spacers and steering arms on the kingpins",
                parts(S, "* crank lower spacer -40", "* keyed arm *", "* upper kingpin bush"),
                "With the knuckles straight, slide on each full bush. Lower both keyed arms over the kingpin and protruding rod pin together. Cap the kingpin and hand-cycle both ways.",
                context=JOINTS + parts(S, "* knuckle tie pin") + parts(F, "* end bearing *", "crossbar *") + parts(S, "* knuckle", "* kingpin", "* lower kingpin bush"),
                view=ISO,
                special="steering-arms",
                zoom_focus=True,
            ),
            op(
                "Add four pins on top of the front rails",
                parts(F, "cradle base rail pin *"),
                "Push two light-grey 3L pins straight down through the rear cradle holes (locking into the 3L nose droppers underneath) and two black 2L pins into the front holes of the 9L rails.",
                context=parts(F, "front longitudinal rail *", "front nose dropper *", "crossbar *"),
                view=ISO,
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Fit the angles to the loose motor legs",
                parts(F, "cradle leg bottom brick *", "cradle base angle conn *"),
                "From outside, seat two angle connectors in the side of each 1 × 4 Technic brick. Leave the vertical holes open.",
                view=LOW,
                spread=(32, 0, 0),
                subassembly="CRADLE FEET",
                context_only=True,
                paired=True,
                anchor=parts(F, "cradle leg bottom brick *"),
            ),
            op(
                "Lower the motor feet over the rail pins",
                (),
                "Press the two paired connectors on each foot down together onto the exposed pins. Both bricks sit on the inboard side.",
                context=parts(F, "front longitudinal rail *", "cradle base rail pin *"),
                view=ISO,
                spread=(0, -46, 0),
                attach=parts(F, "cradle leg bottom brick *", "cradle base angle conn *"),
                zoom_focus=True,
            ),
            op(
                "Stack the first layer of 1 × 4 plates on the legs",
                parts(F, "cradle leg plate lower *"),
                "Press one black 1 × 4 plate onto each 1 × 4 Technic brick.",
                context=parts(F, "front longitudinal rail *", "cradle base *", "cradle leg bottom brick *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Stack the second layer of 1 × 4 plates on the legs",
                parts(F, "cradle leg plate upper *"),
                "Add a second black 1 × 4 plate on top of each leg.",
                context=parts(F, "front longitudinal rail *", "cradle base *", "cradle leg bottom brick *", "cradle leg plate lower *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Start the two forward motor pins",
                MOTOR + parts(F, "88013 mount pin */630"),
                "Point the output to the rear. Insert the two black 2L pins into the forward lower side holes. Leave the collars against the motor faces.",
                view=LOW,
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                special="motor-mount",
            ),
            op(
                "Fit the lower 9L rails",
                parts(F, "88013 motor lower rail *"),
                "Press the rails inward over the black pin ends. Keep the lower holes near the output open.",
                context=MOTOR + parts(F, "88013 mount pin */630"),
                view=LOW,
                spread=(36, 0, 0),
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                paired=True,
            ),
            op(
                "Seat the blue 3L pins and front strap pins",
                parts(F, "88013 mount pin */490", "88013 strap bot pin *"),
                "At the output end, push the long blue ends through the rails into the motor. Fit black strap pins at the front strap holes. All four collars sit outside the rails.",
                context=MOTOR + parts(F, "88013 mount pin */630", "88013 motor lower rail *"),
                view=LOW,
                spread=(48, 0, 0),
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                paired=True,
            ),
            op(
                "Pin the loose upper rails from both faces",
                parts(F, "88013 cradle spine *", "88013 strap top pin *", "cradle leg top pin *", "pinion bearing cheek pin *"),
                "On each loose 7L rail put one pin in the rear end from inside for the bearing cheek. Fit the four other pins from outside for the legs and straps.",
                view=AFT,
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                special="cradle-pins",
            ),
            op(
                "Seat the cheek bricks and top leg bricks",
                parts(F, "cradle leg top brick *", "pinion bearing cheek -1/470", "pinion bearing cheek 1/470"),
                "Push the end cheeks onto the inner tips and the two leg bricks onto the outer pins between the strap positions. Keep all studs up.",
                context=parts(F, "88013 cradle spine *", "88013 strap top pin *", "cradle leg top pin *", "pinion bearing cheek pin *"),
                view=AFT,
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                special="cradle-pins",
            ),
            op(
                "Join the upper and lower rails with straps",
                parts(F, "88013 rail vertical strap *"),
                "Hold each prepared 7L rail above its 9L rail. Press both 2L straps inward over the exposed pin pairs before mounting the motor on its legs.",
                context=LOWER_RAILS + parts(F, "88013 strap *", "88013 cradle spine *", "cradle leg top *", "pinion bearing cheek */470"),
                view=AFT,
                spread=(36, 0, 0),
                subassembly="STEERING MOTOR CRADLE",
                context_only=True,
                paired=True,
            ),
            op(
                "Seat the complete motor cradle",
                (),
                "Lower the motor and both rail pairs together. Press the four top leg bricks onto the plates. Check the tie rods and rack still move under the rails.",
                context=parts(F, "cradle leg plate *") + RACK_SLIDER_SUBASSEMBLY + JOINTS,
                view=AFT,
                spread=(0, -80, 0),
                attach=CRADLE,
                zoom_focus=True,
            ),
            op(
                "Align the loose bearing bricks",
                parts(F, "pinion bearing cheek */430", "pinion front bearing brick", "pinion rear bearing brick"),
                "Hold the rear cheeks and two centre bearings loosely in position, with the centre holes facing front to back. Leave the roof open.",
                context=parts(F, "88013 cradle spine *", "pinion bearing cheek */470") + RACK_SLIDER_SUBASSEMBLY,
                view=AFT,
                spread=(0, -40, 0),
                context_only=True,
            ),
            op(
                "Set the 8T pinion before closing the roof",
                parts(S, "steering 8T reinforced pinion"),
                "Centre the rack. Set the 8T gear between the bearings, teeth engaged. Use the 7L shaft from the rear as a temporary alignment tool if needed.",
                context=parts(F, "pinion * bearing brick", "pinion bearing cheek *") + RACK_SLIDER_SUBASSEMBLY,
                view=AFT,
                spread=(0, -46, 0),
                context_only=True,
            ),
            op(
                "Bridge the bearings around the pinion",
                parts(F, "pinion roof side rail *", "pinion roof center pad *"),
                "Bridge the cheeks with the two 1 × 4 plates and cap the centre bricks with 1 × 1 plates. Keep the gear in mesh.",
                context=parts(F, "pinion * bearing brick", "pinion bearing cheek *") + parts(S, "steering 8T reinforced pinion", "guided *"),
                view=AFT,
                spread=(0, -42, 0),
                context_only=True,
            ),
            op(
                "Lock the top of the gear housing with three 1 × 3 ties",
                parts(F, "pinion roof tie *", "pinion roof column pad *"),
                "Press three black 1 × 3 plates crosswise across the roof rails and add two black 1 × 1 pads at the back corners to support the steering column.",
                context=parts(S, "steering 8T reinforced pinion") + parts(F, "88013 cradle spine *", "pinion front bearing brick", "pinion rear bearing brick", "pinion bearing cheek *", "pinion roof side rail *", "pinion roof center pad *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Hang the two right-angle rear roof anchors",
                parts(F, "steering hard stop top stud pin *", "steering hard stop top conn *"),
                "Push two dark-grey half-pins (studs facing up) into the underside of the back ends of the 1 × 4 roof rails and press a black right-angle connector onto each pin with its horizontal pin pointing outward.",
                context=parts(F, "pinion bearing cheek *", "pinion roof side rail *", "pinion front bearing brick", "pinion rear bearing brick"),
                view=LOW_AFT,
                spread=(0, 32, 0),
                zoom_focus=True,
            ),
            op(
                "Fit the rear cheek axle-pins",
                parts(F, "steering hard stop brk pin *"),
                "Press the round ends of the blue axle-pins inward into the rear cheeks. Leave their cross ends and the black anchor pins exposed.",
                context=parts(F, "pinion bearing cheek *", "pinion roof side rail *", "steering hard stop top *"),
                view=AFT,
                spread=(36, 0, 0),
                paired=True,
                context_only=True,
            ),
            op(
                "Start the stop pins on the inside faces",
                STOP_BRACKETS,
                "On the bench, push each black pin outwards into the bottom hole of the loose L-beam from its inner face. The projecting tips must face one another.",
                view=LOW_AFT,
                spread=(-32, 0, 0),
                subassembly="STOP BRACKETS",
                context_only=True,
                paired=True,
                anchor=parts(F, "steering hard stop bracket *"),
            ),
            op(
                "Press on both prepared stop brackets",
                (),
                "Slide each bracket in from the side over the blue axle and black anchor. The short bends point down. Keep both black stop tips inboard.",
                context=parts(F, "pinion bearing cheek *", "pinion roof side rail *", "steering hard stop top *", "steering hard stop brk pin *"),
                view=AFT,
                spread=(40, 0, 0),
                attach=STOP_BRACKETS,
                paired=True,
            ),
            op(
                "Slide the 7L axle through the steering gear, spacers, and stop arm",
                parts(S, "steering primary shaft", "steering shaft front spacer", "steering shaft rear spacer", "steering shaft hard stop arm"),
                "Retain the gear in mesh. Withdraw any alignment shaft. Thread the 7L axle from the rear through the upright red arm, both bushes, rear bearing, gear and front bearing into the motor.",
                context=parts(F, "pinion *", "steering hard stop *", "88013 motor lower rail *", "88013 cradle spine *")
                + parts(S, "steering 8T reinforced pinion", "88013 centerline steering motor", "guided linear gear rack 1x4"),
                view=ISO_L,
                special="pinion-mesh",
                note="With the rack centred the red arm must point up. Turn slowly each way. Both stops must engage before binding or linkage toggle.",
                context_only=True,
            ),
            op(
                "Stack the lower steering-column support bricks",
                parts(COL, "column riser lower brick *", "column front anchor lower"),
                "Press three plain black 1 × 1 bricks onto the top of the gear housing in a triangle as shown.",
                context=parts(F, "pinion roof *", "88013 cradle spine *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Stack the upper Technic bricks for the column",
                parts(COL, "column riser side brick *", "column front anchor brick"),
                "Top the three bricks with three black 1 × 1 Technic bricks: the two side holes face SIDEWAYS, and the front brick's hole faces FRONT-TO-BACK.",
                context=parts(F, "pinion roof *") + parts(COL, "column riser lower brick *", "column front anchor lower"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Lock in the angled steering-wheel mount",
                parts(COL, "column cross lock axle", "column anti-rotation axle", "column dashboard angle mount"),
                "Hold the dark-grey 135° angled connector between the two side bricks. Lock it with the black 3L axle sideways and the short black 2L axle into the front brick.",
                context=parts(COL, "column riser *", "column front anchor *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Attach the original steering wheel",
                parts(COL, "steering column short axle 4M", "steering column dash collar", "original 2741 steering wheel"),
                "Slide a light-grey half bush onto a black 4L axle, insert the axle into the angled connector, and press on the original 72037 black steering wheel.",
                context=parts(COL, "column *"),
                view=AFT,
                special="steering-wheel",
                zoom_focus=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 6: ELECTRONICS, POWER BUTTON AND WIRING
    # =========================================================================
    (
        "Electronics, power button and wiring",
        (
            op(
                "Pin the four 2L mounting ears onto the BuWizz hub",
                parts(H, "BuWizz hub", "hub pin *", "hub vertical dock *"),
                "On the bench, push four black 2L pins into the lower side holes of the BuWizz 3.0 Pro hub and press a dark-grey 2L liftarm onto each pin.",
                view=LOW_AFT,
                special="hub-bench",
                paired=True,
                context_only=True,
                subassembly="BUWIZZ HUB SUBASSEMBLY",
            ),
            op(
                "Add two rear angle connectors to the hub ears",
                parts(H, "hub rear integrated pin *"),
                "Press a dark-grey right-angle connector onto the bottom hole of each rear 2L ear, with its vertical hole facing straight up.",
                context=parts(H, "BuWizz hub", "hub pin *", "hub vertical dock *"),
                view=LOW_AFT,
                spread=(34, 0, 0),
                paired=True,
                context_only=True,
                subassembly="BUWIZZ HUB SUBASSEMBLY",
            ),
            op(
                "Start the upper and side pins on the ears",
                parts(H, "hub rear fork pin *", "hub dock lower pin *"),
                "Push the rear pins down into the loose angle connectors from above. Push the front pair inward into the lower ear holes from outside.",
                context=parts(H, "BuWizz hub", "hub vertical dock *", "hub rear integrated pin *", "hub pin *"),
                view=LOW_AFT,
                subassembly="BUWIZZ HUB SUBASSEMBLY",
                context_only=True,
                special="hub-pins",
            ),
            op(
                "Fit the rear forks and front docks",
                parts(H, "hub rear fork -1", "hub rear fork 1", "hub right-angle dock *"),
                "Lower the 3L left and 2L right forks over the upward pins. Press the front corner docks inward onto the side pins.",
                context=parts(H, "BuWizz hub", "hub vertical dock *", "hub rear integrated pin *", "hub pin *", "hub rear fork pin *", "hub dock lower pin *"),
                view=AFT,
                subassembly="BUWIZZ HUB SUBASSEMBLY",
                context_only=True,
                special="hub-pins",
            ),
            op(
                "Start all four upward chassis pins",
                parts(H, "hub rear rail pin *", "controller rail anchor *"),
                "Press the pins down into the loose forks and corner docks from their top faces. All four tips must project up.",
                context=parts(H, "BuWizz hub", "hub vertical dock *", "hub rear integrated pin *", "hub rear fork *", "hub right-angle dock *", "hub dock lower pin *", "hub pin *"),
                view=ISO,
                spread=(0, -40, 0),
                subassembly="BUWIZZ HUB SUBASSEMBLY",
                context_only=True,
            ),
            op(
                "Raise the complete hub from below",
                (),
                "Support the chassis. Offer the hub from beneath, power button up and PU ports forward. Align all four pins with the rails before pressing home. Keep the bridge off.",
                context=parts(C, "longitudinal rail *", "upper side rail *"),
                view=LOW,
                spread=(0, 104, 0),
                attach=HUB_CRADLE_SUBASSEMBLY,
                zoom_focus=True,
            ),
            op(
                "Mount the L-shaped power-button bracket",
                parts(H, "power button mount pin 260", "power button guide mount"),
                "Push one black pin into the left upper rail next to the tall blue pin, then press the dark-grey 2 × 4 L-beam straight down over both pins.",
                context=parts(C, "upper side rail -1", "longitudinal rail -1", "mid rail splice pin -1/280") + parts(H, "BuWizz hub"),
                view=ISO_L,
                spread=(0, -40, 0),
                zoom_focus=True,
            ),
            op(
                "Install the two 4L power-button guide shafts",
                parts(H, "power button * guide shaft", "power button * guide bot lock", "power button * stop collar"),
                "Slide two black 4L axles down through the L-beam, placing one light-grey half bush underneath and one right on top of the L-beam on each axle.",
                context=parts(C, "upper side rail -1", "mid rail splice pin -1/280") + parts(H, "BuWizz hub", "power button guide mount", "power button mount pin 260"),
                view=(-0.95, -0.32, 0.85),
                special="button-guides",
                context_only=True,
            ),
            op(
                "Fit the three black 6536 connectors",
                parts(H, "cable clip *"),
                "Pin one connector to each rear motor top rail and one to the front right rail. These closed holes are reference points. Keep the leads alongside and check restraint separately.",
                context=parts(C, "longitudinal rail *", "upper side rail *") + rear("motor rail -40") + parts(H, "BuWizz hub"),
                view=ISO,
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Route the leads before closing the button bridge",
                (),
                "Plug left drive into PF 1 (orange), right into PF 0 (purple), steering into PU 3 (teal). Dress the left lead below the moving bar, between its guides. Check motor directions.",
                view=ISO,
                special="wiring",
                note="Check slack at each boot. Keep loops clear of gears, tyres and rack at both locks. Lift Mario and seat for plug access.",
            ),
            op(
                "Build the plunger on the loose bar",
                parts(H, "power button bridge bar", "power button plunger *"),
                "Insert the red 2L axle at the hub end of the loose 6L bar. Press one red half bush above and one below while both faces are accessible.",
                view=ISO_L,
                subassembly="BUTTON BRIDGE",
                context_only=True,
                special="button-plunger",
            ),
            op(
                "Add the yellow thumb pad",
                parts(H, "power button thumb *"),
                "Fit the black axle at the outside end. Lock the yellow full bush on top and the half bush underneath.",
                context=parts(H, "power button bridge bar", "power button plunger *"),
                view=ISO_L,
                subassembly="BUTTON BRIDGE",
                context_only=True,
                special="button-thumb",
            ),
            op(
                "Lower the assembled bar onto the guides",
                (),
                "Slip both open holes over the guide shafts. Centre the red plunger over the switch and check that the bar clears the left cable.",
                context=parts(H, "BuWizz hub", "power button guide mount", "power button * guide shaft", "power button * stop collar"),
                view=ISO_L,
                spread=(0, -54, 0),
                attach=BUTTON_BAR,
                zoom_focus=True,
            ),
            op(
                "Cap both guide shafts last",
                parts(H, "power button * guide retainer"),
                "Press a half bush onto each guide tip. Leave the bar free to slide. Check switch operation, return and cable clearance before fitting the seat.",
                context=BUTTON_BAR + parts(H, "BuWizz hub", "power button * guide shaft", "power button * stop collar"),
                view=ISO_L,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 7: COCKPIT FLOOR, PEDALS AND QUICK-LIFT SEAT
    # =========================================================================
    (
        "Cockpit floor and quick-lift seat",
        (
            op(
                "Insert four stud pins for the seat pedestals",
                parts(CK, "* seat pedestal pin *"),
                "Push two dark-grey stud pins straight down into the middle of each upper chassis rail.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -32, 0),
                zoom_focus=True,
            ),
            op(
                "Press two 1 × 2 bricks onto the seat stud pins",
                parts(CK, "* seat pedestal brick"),
                "Press one black 1 × 2 brick onto each pair of stud pins.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *") + parts(CK, "* seat pedestal pin *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Top each seat pedestal with a 2 × 2 plate",
                parts(CK, "* seat pedestal plate"),
                "Press one black 2 × 2 plate onto each 1 × 2 brick, overhanging inward toward the hub.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *") + parts(CK, "* seat pedestal pin *", "* seat pedestal brick"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Add the four seat mounting jumper plates",
                parts(CK, "* seat mount jumper *"),
                "Press two black 1 × 2 jumper plates onto each pedestal plate. The quick-lift Mario seat will snap onto these four center studs.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *") + parts(CK, "* seat pedestal *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Insert four stud pins for the footwell ledges",
                parts(CK, "* fwd pedestal pin *"),
                "Push two dark-grey stud pins into the front half of each upper chassis rail.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *") + parts(CK, "* seat *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -32, 0),
                zoom_focus=True,
            ),
            op(
                "Press four 1 × 1 bricks onto the footwell pins",
                parts(CK, "* fwd pedestal brick *"),
                "Press one black 1 × 1 brick onto each of the four front stud pins.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub") + parts(CK, "* fwd pedestal pin *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Bridge each pair of bricks with a 1 × 4 ledge plate",
                parts(CK, "* footwell ledge plate"),
                "Press one dark-grey 1 × 4 plate across each front pair of 1 × 1 bricks.",
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub") + parts(CK, "* fwd pedestal *"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the two footwell pedal plates",
                parts(CK, "* pedal floor plate"),
                "Press one dark-grey 2 × 3 plate onto the front end of each ledge, overhanging inward into the footwell.",
                context=parts(CK, "* fwd pedestal *", "* footwell ledge plate") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Press the two grey pedal slopes onto the plates",
                parts(CK, "* pedal slope"),
                "Add one light-grey 1 × 1 cheese slope onto the inner edge of each pedal plate, sloping down toward the seat.",
                context=parts(CK, "* footwell ledge plate", "* pedal floor plate") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Add the two black cockpit side trim plates",
                parts(CK, "* coaming tie plate"),
                "Press one black 2 × 3 plate onto the outer side of each footwell ledge.",
                context=parts(CK, "* footwell ledge plate", "* pedal *") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Finish the front cockpit side trim",
                parts(CK, "* coaming fwd bow", "* coaming aft tile"),
                "Press a black 2 × 2 curved slope in front and a black 1 × 2 smooth tile behind it on each side.",
                context=parts(CK, "* footwell ledge plate", "* coaming tie plate", "* pedal *") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Build the right cockpit side wall",
                parts(CK, "* coaming mid pin *", "* coaming mid brick"),
                "On the RIGHT side only (leaving the left side clear for the yellow power button), push two stud pins into the rail and press on a black 1 × 2 brick.",
                context=parts(C, "upper side rail 1") + parts(CK, "right seat pedestal *", "right coaming tie plate", "right coaming fwd bow", "right coaming aft tile") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Cap the right cockpit side wall",
                parts(CK, "* coaming mid plate", "* coaming mid bow"),
                "Press a black 2 × 3 plate onto that right-side brick, then top it with a black 2 × 2 curved slope.",
                context=parts(C, "upper side rail 1") + parts(CK, "right seat pedestal *", "right coaming tie plate", "right coaming mid brick") + parts(H, "BuWizz hub"),
                view=(0.95, -1.55, 0.85),
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Start the removable seat pan on the bench",
                parts(CK, "seat deck main pan", "seat deck spine tie"),
                "On the bench, flip the black 6 × 8 plate upside down and press a black 2 × 4 plate onto the back center underside so two rows overhang the rear.",
                view=LOW_AFT,
                spread=(0, 32, 0),
                anchor=parts(CK, "seat deck main pan"),
                context_only=True,
                subassembly="QUICK-LIFT SEAT BUCKET",
                set_aside=True,
            ),
            op(
                "Add the seat spine riser, tiles and side bridges",
                parts(CK, "seat deck spine riser", "seat deck front tile *", "seat deck bolster bridge *"),
                "Flip the seat pan right-side up. Add the 2 × 2 rear riser plate, two 1 × 2 front smooth tiles, and two 2 × 3 side bolster bridge plates.",
                context=parts(CK, "seat deck main pan", "seat deck spine tie"),
                view=ISO,
                spread=(0, -38, 0),
                context_only=True,
                subassembly="QUICK-LIFT SEAT BUCKET",
                set_aside=True,
            ),
            op(
                "Stack the two side bolster pads",
                parts(CK, "seat deck bolster pad *"),
                "Press a black 2 × 2 plate onto the outer edge of each side bolster bridge.",
                context=parts(CK, "seat deck main pan", "seat deck spine tie", "seat deck spine riser", "seat deck front tile *", "seat deck bolster bridge *"),
                view=ISO,
                spread=(0, -36, 0),
                context_only=True,
                subassembly="QUICK-LIFT SEAT BUCKET",
                set_aside=True,
            ),
            op(
                "Clip the retained 72037 backrest onto the seat pan",
                parts(CK, "*(#*)*"),
                "Snap the two donor black 1 × 2 C-clip plates onto the rear 2 × 2 riser, press the donor grey 1 × 2 bar plate onto the back of the curved 72037 seat back, then clip on the backrest. Seat the two white caps separately, half a stud forward of the black pads.",
                context=parts(CK, "seat deck *"),
                view=ISO,
                spread=(0, -44, 0),
                donor_module="72037 seat back (43 pcs)",
                note="Set this finished seat bucket aside for Mario — snapping it onto the four jumper studs is the last step so you can lift Mario off cleanly to charge the USB-C battery.",
                context_only=True,
                subassembly="QUICK-LIFT SEAT BUCKET",
                set_aside=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 8: SIDE PODS, REAR ENGINE AND VALANCE
    # =========================================================================
    (
        "Side pods, rear engine and valance",
        (
            op(
                "Prepare both original 72037 side pods on the bench",
                (),
                "Turn both retained 72037 side pods over to view their inner/underside faces. Remove ONLY the 10 highlighted red-orange pieces on each pod (keep the outer red, white, and blue curved shell intact!).",
                view=ISO,
                special="bench-prep-pods",
                note="Starting from a brand-new 72037 box? Build Bags 6 (steps 180–245) from the official LEGO manual first, then remove the highlighted inner pieces shown above.",
                context_only=True,
            ),
            op(
                "Insert four stud pins into the side-pod rails",
                pods("pod rail stud pin *"),
                "Push two dark-grey stud pins straight down into the middle holes of each black 7L pod side rail.",
                context=parts(C, "pod side rail *", "pod outrigger *"),
                view=ISO,
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Snap four jumper plates onto the pod rails",
                pods("pod mount jumper *"),
                "Press two black 1 × 2 jumper plates onto each pair of stud pins (notice the rear jumper steps slightly outward and the front one steps slightly inward).",
                context=parts(C, "pod side rail *", "pod outrigger *") + pods("pod rail stud pin *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Mount both bench-adapted 72037 side pods",
                parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                "Slide each adapted 72037 side pod straight inward and press it down cleanly onto its two black jumper studs.",
                context=parts(C, "pod side rail *", "pod outrigger *") + pods("pod rail stud pin *", "pod mount jumper *"),
                view=ISO,
                special="pods-donor",
                donor_module="72037 side pods (2×100)",
                paired=True,
                zoom_focus=True,
            ),
            op(
                "Pin the four rear pod mount bricks onto the motor cages",
                pods("pod rear pin *", "pod rear mount brick *"),
                "On each side, push two black 2L pins outward from the upper rear motor rail and press two black 1 × 1 Technic bricks onto them (studs pointing up).",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + rear("gearbox cage rail -40"),
                view=AFT,
                spread=(34, 0, 0),
                paired=True,
                zoom_focus=True,
            ),
            op(
                "Build the blue base of both rear pod extensions",
                pods("pod rear blue lower plate", "pod rear blue skirt"),
                "On the bench, stack a blue 2 × 4 brick on top of a blue 2 × 4 plate for each side.",
                view=AFT,
                spread=(0, -34, 0),
                anchor=pods("pod rear blue lower plate"),
                paired=True,
                context_only=True,
                subassembly="REAR POD EXTENSIONS (LEFT & RIGHT)",
            ),
            op(
                "Add the white belt and curved side trim",
                pods("pod rear white belt", "pod rear white side bow *"),
                "Press a white 1 × 4 brick along the inner edge and two white 2 × 2 curved slopes along the outer edge of each blue block.",
                context=pods("pod rear blue lower plate", "pod rear blue skirt"),
                view=AFT,
                spread=(0, -36, 0),
                paired=True,
                context_only=True,
                subassembly="REAR POD EXTENSIONS (LEFT & RIGHT)",
            ),
            op(
                "Add the red 4 × 4 top plates to the rear extensions",
                pods("pod rear red deck"),
                "Press a red 4 × 4 plate onto each white 1 × 4 brick so two rows overhang inward (those inward studs will snap onto the kart!).",
                context=pods("pod rear blue *", "pod rear white *"),
                view=AFT,
                spread=(0, -38, 0),
                paired=True,
                context_only=True,
                subassembly="REAR POD EXTENSIONS (LEFT & RIGHT)",
            ),
            op(
                "Cap both rear extensions with red curved slopes",
                pods("pod rear red bow *"),
                "Cover each red 4 × 4 plate with four red 2 × 2 curved slopes, sloping downward toward the outside.",
                context=pods("pod rear blue *", "pod rear white *", "pod rear red deck"),
                view=AFT,
                spread=(0, -38, 0),
                paired=True,
                context_only=True,
                subassembly="REAR POD EXTENSIONS (LEFT & RIGHT)",
            ),
            op(
                "Snap both rear pod extensions onto the kart",
                (),
                "Lower the left and right rear pod extensions straight down onto the two black 1 × 1 mount bricks behind each side pod.",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + pods("pod rear mount brick *") + rear("gearbox cage rail -40"),
                attach=REAR_POD_SKIRT_SUBASSEMBLY,
                view=AFT,
                spread=(0, -44, 0),
                paired=True,
                zoom_focus=True,
            ),
            op(
                "Insert four stud pins for the front pod noses",
                pods("pod fwd pin *"),
                "Push two dark-grey stud pins straight down into the front end of each 7L pod side rail.",
                context=parts(C, "pod side rail *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0, -32, 0),
                zoom_focus=True,
            ),
            op(
                "Attach the blue front pod base plates and chins",
                pods("pod fwd blue base", "pod fwd blue chin"),
                "Press a blue 2 × 4 brick under the outer end of each blue 2 × 6 plate, then snap the pair down onto the two front stud pins on each side.",
                context=parts(C, "pod side rail *") + pods("pod fwd pin *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Build the blue front pod corners",
                pods("pod fwd blue riser", "pod fwd blue bow outer"),
                "Press a blue 2 × 3 brick and a blue 2 × 2 curved slope onto each blue base plate.",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + pods("pod fwd blue base", "pod fwd blue chin"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Add the lower white stripe on both pod fronts",
                pods("pod fwd white belt", "pod fwd white bow outer"),
                "Press a white 2 × 4 plate and a white 1 × 2 curved outer slope onto each blue corner.",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + pods("pod fwd blue *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Add the upper white plates on both pod fronts",
                pods("pod fwd white upper"),
                "Press a white 2 × 3 plate on top of each white stripe.",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + pods("pod fwd blue *", "pod fwd white belt", "pod fwd white bow outer"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Cap both front pod noses in red",
                pods("pod fwd red *"),
                "Finish each front pod corner with one red 2 × 2 curved slope (outer) and one red 1 × 2 curved slope (inner).",
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + pods("pod fwd blue *", "pod fwd white *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Insert four stud pins into the upper engine rails",
                parts(RE, "* rear shroud pin *"),
                "Push two dark-grey stud pins straight down into each black 5L upper engine rail.",
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *"),
                view=AFT,
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Press the black rear motor cover plates onto the pins",
                parts(RE, "* rear shroud plate"),
                "Press one black 2 × 4 plate onto each pair of stud pins.",
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *") + parts(RE, "* rear shroud pin *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the forward plates, rear curves and brake lights",
                parts(RE, "* rear shroud fwd plate", "* rear shroud bow aft", "* rear brake accent"),
                "On each side, add a black 2 × 2 plate at the front, a black 2 × 2 curved slope in the middle, and a red 1 × 2 curved brake accent at the back.",
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *") + parts(RE, "* rear shroud plate"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the upper black motor cover curves",
                parts(RE, "* rear shroud bow fwd"),
                "Press a black 2 × 2 curved slope onto each forward 2 × 2 plate.",
                context=parts(C, "rear engine upper rail *") + parts(RE, "* rear shroud plate", "* rear shroud fwd plate", "* rear shroud bow aft", "* rear brake accent"),
                view=AFT,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Insert six stud pins along the rear bumper beam",
                parts(RE, "rear valance pin *"),
                "Push six dark-grey stud pins evenly along the rear black 13L transom crossbeam.",
                context=parts(C, "rear transom crossbeam -180") + parts(RE, "* rear shroud *", "* rear brake accent"),
                view=AFT,
                spread=(0, -32, 0),
                zoom_focus=True,
            ),
            op(
                "Add the white and blue rear bumper base plates",
                parts(RE, "rear valance white bar center", "* rear valance white mid", "* rear valance blue wing"),
                "Press a white 1 × 3 plate in the center, a white 1 × 2 plate on each side of it, and a blue 1 × 2 plate at both outer ends.",
                context=parts(C, "rear transom crossbeam -180") + parts(RE, "rear valance pin *", "* rear brake accent"),
                view=AFT,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Finish the rear bumper with white and blue trim",
                parts(RE, "rear valance white tile center", "* rear valance white trim", "* rear valance blue corner"),
                "Press a white 1 × 3 smooth tile in the middle, two white 1 × 2 curved slopes beside it, and two blue 1 × 2 curved slopes at the outer corners.",
                context=parts(C, "rear transom crossbeam -180") + parts(RE, "rear valance white bar center", "* rear valance white mid", "* rear valance blue wing"),
                view=AFT,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Fit the rear engine mounting plate",
                parts(RE, "* engine mount pin 40", "engine center mount plate"),
                "Push two dark-grey stud pins into the forward black 13L rear crossbeam and press a black 2 × 6 plate across them.",
                context=parts(C, "rear transom crossbeam *", "rear engine upper rail *") + parts(RE, "* rear shroud *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Seat the intact 72037 rear engine block",
                parts(RE, "*(#*)*"),
                "Lower the complete, intact 72037 rear engine block straight down onto the black 2 × 6 mount plate.",
                context=parts(C, "rear transom crossbeam *", "rear engine upper rail *") + parts(RE, "engine center mount plate", "* rear shroud *"),
                view=AFT,
                spread=(0, -52, 0),
                donor_module="72037 rear engine (106 pcs)",
                note="Starting from a new box? Build Bag 4 (steps 141–158) in the official LEGO 72037 manual — no modifications needed!",
                zoom_focus=True,
            ),
            op(
                "Attach the twin 72037 exhaust barrels",
                parts(EX, "*(#*)*"),
                "Seat both intact twin exhausts symmetrically onto the left and right engine manifold connectors with their yellow rings angled outward.",
                context=parts(RE, "*(#*)*"),
                view=AFT,
                spread=(0, -34, -36),
                donor_module="72037 twin exhausts (29 pcs)",
                note="Starting from a new box? Build Bag 5 (steps 159–179) in the official LEGO 72037 manual — no modifications needed!",
                zoom_focus=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 9: FRONT BUMPER, SHOULDERS, DASHBOARD AND HOOD
    # =========================================================================
    (
        "Front bumper, dashboard and hood",
        (
            op(
                "Prepare the 72037 front bumper & shoulders on the bench",
                (),
                "Remove the 29 highlighted internal parts. Keep the other 178 parts. Temporarily open the right side in the next five views to clear both axle paths.",
                view=ISO,
                special="bench-prep-bumper",
                note="Starting from a new box? Build Bag 8 (steps 306–358) in the official LEGO 72037 manual first, then remove the highlighted inner parts shown above.",
                context_only=True,
            ),
            op(
                "Lift the right shoulder and loose tiles",
                (),
                "With the nose forward, lift off the right white shoulder with its two mounts. Take the square and round tiles too. Set these 18 pieces aside.",
                view=ISO,
                special="open-bumper-0",
                context_only=True,
            ),
            op(
                "Release the right outer face",
                (),
                "Ease the 23-piece side panel straight out to the right off the side studs. Keep the hinged details together.",
                view=ISO,
                special="open-bumper-1",
                context_only=True,
            ),
            op(
                "Lift the four top trim pieces",
                (),
                "Keep these two plates and two tiles as one flat unit. You will slide the inner edge under the motor rail when refitting.",
                view=ISO,
                special="open-bumper-2",
                context_only=True,
            ),
            op(
                "Free the right underside",
                (),
                "From below, release the grey 1 × 3 brick and the two blue lower pieces. Keep all three for refitting.",
                view=LOW,
                special="open-bumper-3",
                context_only=True,
            ),
            op(
                "Expose both lock paths",
                (),
                "Lift off the five highlighted support pieces, including the blue 1 × 4 brick. Leave the two central Technic bricks in place.",
                view=ISO,
                special="open-bumper-4",
                context_only=True,
            ),
            op(
                "Slide the adapted front bumper onto the carrier rails",
                OPEN_BUMPER,
                "With the right side open, slide the remaining shell back onto the two carrier rails. Align both pairs of holes in the central Technic bricks.",
                context=parts(F, "front bumper carrier rail *", "front nose lower crossbeam *", "88013 cradle spine *"),
                view=ISO,
                spread=(0, 0, 110),
                donor_module="Open bumper (125 pcs)",
                zoom_focus=True,
            ),
            op(
                "Lock the front bumper with two 5L axles and spacers",
                parts(F, "front bumper lock *"),
                "Feed each 5L axle from the open right side. Hold a half bush in each gap between rail and central brick as the tip reaches it. Centre both axles before replacing the shell.",
                context=parts(F, "front bumper carrier rail *", "front nose lower crossbeam *") + OPEN_BUMPER,
                view=LOW,
                special="bumper-lock",
                zoom_focus=True,
            ),
            op(
                "Rebuild the inner right support",
                bumper_layer(BUMPER_CORE),
                "Seat the blue 1 × 4 brick first. Replace the bracket and top plates, keeping the side studs facing out.",
                context=parts(F, "front bumper lock *") + OPEN_BUMPER,
                view=ISO,
                spread=(0, -52, 0),
                donor_module="Support group (5 pcs)",
                zoom_focus=True,
            ),
            op(
                "Refit the right underside",
                bumper_layer(BUMPER_UNDER),
                "Press the grey 1 × 3 brick and two lower pieces back up from below. Check both axles stay centred.",
                context=parts(F, "front bumper lock *") + OPEN_BUMPER,
                view=LOW,
                spread=(0, 50, 0),
                donor_module="Lower group (3 pcs)",
                zoom_focus=True,
            ),
            op(
                "Slide the trim under the motor rail",
                bumper_layer(BUMPER_TRIM),
                "Lower the flat trim one stud to the right of its seat. With a plate and a half of height to spare, slide it left beneath the 9L motor rail. Press straight down onto the studs.",
                context=parts(F, "88013 motor lower rail 1") + bumper_layer(BUMPER_CORE),
                view=ISO,
                special="bumper-trim",
                donor_module="Top trim (4 pcs)",
            ),
            op(
                "Close the right outer panel",
                bumper_layer(BUMPER_PANEL),
                "Press the side panel in from the right onto the exposed side studs. Support the inner brick as you press.",
                context=parts(F, "front bumper lock *") + OPEN_BUMPER,
                view=ISO,
                spread=(54, 0, 0),
                donor_module="Outer panel (23 pcs)",
                zoom_focus=True,
            ),
            op(
                "Restore the right shoulder",
                bumper_layer(BUMPER_TOP),
                "Restore the square and round tiles, then fit the white shoulder with its two mounts. Check against the left side.",
                context=parts(F, "front bumper lock *") + OPEN_BUMPER,
                view=ISO,
                spread=(0, -60, 0),
                donor_module="Shoulder group (18 pcs)",
                zoom_focus=True,
            ),
            op(
                "Add the red 2 × 8 nose cheek base plates",
                parts(FB, "* nose cheek base"),
                "Turn the kart right-side up. Press two long red 2 × 8 plates along the top of the front motor-cradle bricks.",
                context=parts(F, "cradle leg top brick *", "88013 cradle spine *") + parts(FB, "*(#*)*"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Stack the red 1 × 8 nose walls",
                parts(FB, "* nose cheek wall"),
                "Press one red 1 × 8 brick along the inner edge of each red 2 × 8 base plate.",
                context=parts(FB, "* nose cheek base", "*(#*)*"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the four red double-curved nose trim pieces",
                parts(FB, "* nose cheek bow *"),
                "Press two red 1 × 4 double curved slopes along the outer edge of each nose wall.",
                context=parts(FB, "* nose cheek base", "* nose cheek wall", "*(#*)*"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Press on the two white 4 × 6 shoulder plates",
                parts(FB, "* raised shoulder deck"),
                "Press one large white 4 × 6 plate onto the top of each red nose wall.",
                context=parts(FB, "* nose cheek *", "*(#*)*"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the white curved shoulder trim",
                parts(FB, "* raised shoulder bow *", "* shoulder nose taper"),
                "Press three white 2 × 2 curved slopes along the outer edge of each shoulder plate and one white 1 × 2 curved taper at the front tip.",
                context=parts(FB, "* raised shoulder deck", "* nose cheek *", "*(#*)*"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Add the red upper cowl walls",
                parts(FB, "* upper cowl wall"),
                "Press one red 1 × 4 brick along the inner back edge of each white shoulder plate.",
                context=parts(FB, "* raised shoulder *", "* nose cheek *") + parts(COL, "column *"),
                view=ISO,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the red shoulder side and front fillets",
                parts(FB, "* shoulder inner red fillet", "* shoulder fwd *"),
                "Press one red 1 × 4 double curve beside each cowl wall and two red 1 × 2 curved slopes in front of it on each side.",
                context=parts(FB, "* raised shoulder *", "* upper cowl wall") + parts(COL, "column *"),
                view=ISO,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Press on the center and side dashboard base plates",
                parts(CK, "cockpit dash center plate", "* dash wing plate"),
                "Press the black 2 × 3 center plate across the steering-column bricks and press two black 2 × 4 wing plates onto the tops of the two red cowl walls.",
                context=parts(COL, "column *", "steering column *") + parts(FB, "* upper cowl wall", "* raised shoulder *"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Lock the dashboard with its upper brow plates",
                parts(CK, "cockpit dash center riser", "* dash brow lock"),
                "Stack a black 2 × 3 plate on the center and one black 2 × 3 plate onto each dashboard wing.",
                context=parts(COL, "column *", "steering column *") + parts(CK, "cockpit dash center plate", "* dash wing plate"),
                view=AFT,
                spread=(0, -38, 0),
                zoom_focus=True,
            ),
            op(
                "Add the curved black dashboard trim",
                parts(CK, "cockpit dash center binnacle", "* dash brow bow", "* dash outer slope"),
                "Press the center 1 × 2 curved hood, two 2 × 2 curved brow slopes, and two 1 × 2 outer slopes onto the dashboard.",
                context=parts(COL, "column *", "steering column *") + parts(CK, "cockpit dash center plate", "cockpit dash center riser", "* dash wing plate", "* dash brow lock"),
                view=AFT,
                spread=(0, -36, 0),
                zoom_focus=True,
            ),
            op(
                "Add the two dashboard gauges and hoods",
                parts(CK, "* dash gauge *"),
                "Press two light-grey 1 × 1 smooth gauge tiles and two black 1 × 1 cheese-slope hoods onto the dashboard.",
                context=parts(COL, "column *", "steering column *") + parts(CK, "cockpit dash *", "* dash wing plate", "* dash brow *"),
                view=AFT,
                spread=(0, -34, 0),
                zoom_focus=True,
            ),
            op(
                "Build the red nose bridge base on the bench",
                parts(FB, "* cowl bridge *plate", "cowl bridge center plate", "cowl bridge center tie"),
                "On the bench, line up the three lower red plates (2 × 2, 2 × 3, 2 × 2) and bridge them together on top with two 2 × 3 plates and one center 1 × 2 plate.",
                view=ISO,
                spread=(0, -34, 0),
                anchor=parts(FB, "* cowl bridge side plate", "cowl bridge center plate"),
                context_only=True,
                subassembly="RED COWL BRIDGE SUBASSEMBLY",
            ),
            op(
                "Top the red nose bridge with curved slopes",
                parts(FB, "* cowl bridge bow *", "cowl bridge center bow"),
                "Cover the top of the bridge with two 2 × 2 curved slopes and three 1 × 2 curved slopes.",
                context=parts(FB, "* cowl bridge *plate", "cowl bridge center plate", "cowl bridge center tie"),
                view=ISO,
                spread=(0, -36, 0),
                context_only=True,
                subassembly="RED COWL BRIDGE SUBASSEMBLY",
            ),
            op(
                "Press the red nose bridge onto the cowl",
                (),
                "Press the completed red bridge straight down across the two red cowl walls right in front of the black dashboard.",
                context=parts(FB, "* upper cowl wall", "* raised shoulder *") + parts(CK, "cockpit dash *", "* dash *"),
                attach=COWL_BRIDGE_SUBASSEMBLY,
                view=ISO,
                spread=(0, -44, 0),
                zoom_focus=True,
            ),
            op(
                "Prepare the original 72037 red front hood on the bench",
                (),
                "Turn the intact 72037 red front hood upside down. Remove ONLY the 19 highlighted red-orange spine bricks from the rear underside (keep the front M-badge shell and forward hinge intact!).",
                view=LOW_AFT,
                special="bench-prep-hood",
                note="Starting from a new box? Build Bag 7 (steps 253–305) in the official LEGO 72037 manual first, then remove the highlighted rear underside bricks shown above.",
                context_only=True,
            ),
            op(
                "Attach the compact 2 × 2 hinge tie plate under the hood",
                parts(FH, "front hood hinge tie plate"),
                "With the adapted red hood still upside down, press a black 2 × 2 plate across the front hinge bricks to reinforce it while staying clear of the steering motor.",
                view=LOW_AFT,
                special="hood-hinge-tie",
                context_only=True,
                subassembly="RED FRONT HOOD PREP",
            ),
            op(
                "Engage the removable hood at both ball joints",
                parts(FH, "*(#*)*"),
                "Align the hollow studs with both inclined bars, then seat the hood gently. For removal, support the hood, release both ball joints or follow the bar angle, then lift away.",
                context=parts(FB, "*(#*)*", "* nose cheek *", "* raised shoulder *", "* cowl bridge *", "cowl bridge *")
                + parts(S, "88013 centerline steering motor"),
                view=ISO,
                spread=(0, -64, 0),
                donor_module="72037 red hood (107 pcs)",
                zoom_focus=True,
            ),
        ),
    ),
    # =========================================================================
    # CHAPTER 10: FLUSH-HUBCAP WHEELS
    # =========================================================================
    (
        "Flush-hubcap wheels",
        (
            op(
                "Slide on both wide rear wheels",
                rear("rim", "tyre"),
                "Push each original wide 72037 rear wheel onto its rear axle until it seats gently against the inner half bush.",
                context=rear("wheel axle", "outer bearing T", "wheel outer collar"),
                view=AFT,
                special="rear-wheel",
                paired=True,
                context_only=True,
            ),
            op(
                "Lock the rear wheels and press on the yellow hubcaps",
                rear("wheel cap thrust collar", "rear hubcap adapter", "stock rear hubcap*"),
                "Slide on a light-grey half bush, press on a 2 × 2 round axle plate, and snap the printed yellow rear hubcap flush onto the rim.",
                context=rear("wheel axle", "outer bearing T", "wheel outer collar", "rim", "tyre"),
                view=AFT,
                special="rear-wheel",
                paired=True,
                context_only=True,
            ),
            op(
                "Fit both front wheels and 5.5L stopped axles",
                parts(S, "* spindle", "* spindle inner collar", "* spindle inner spacer", "* original rim", "* original tyre"),
                "Slide each dark-grey 5.5L stopped axle in from the outside of a narrow front wheel, slip a full bush between the wheel and steering knuckle, and cap the inside end with a half bush.",
                context=parts(S, "* knuckle", "* kingpin") + parts(F, "* end bearing *"),
                view=ISO,
                special="front-stack",
                paired=True,
                context_only=True,
            ),
            op(
                "Lock the front wheels and press on the yellow hubcaps",
                parts(S, "* outer thrust collar", "* hubcap adapter", "* original yellow hubcap"),
                "Slide on an outer half bush, press on a 2 × 2 round axle plate, and snap each printed yellow front hubcap flush.",
                context=parts(S, "* knuckle", "* kingpin", "* spindle*", "* original rim", "* original tyre") + parts(F, "* end bearing *"),
                view=ISO,
                special="front-stack",
                note="Final rolling check: Turn the front wheels full left and full right by hand and spin all four wheels — check that every tyre clears the bodywork cleanly.",
                paired=True,
                context_only=True,
            ),
        ),
    ),
)


def select(ordered, rules):
    """Select placements matching any (section, fnmatch_pattern) rule in deterministic model order."""
    out = []
    seen = set()
    for sec, p in ordered:
        if any(r_sec == sec and (r_pat(p.name) if callable(r_pat) else fnmatchcase(p.name, r_pat)) for r_sec, r_pat in rules):
            if p.name not in seen:
                out.append(p)
                seen.add(p.name)
    return out


def build_plan(kart, chapters=CHAPTERS):
    """Validate 100% exact placement coverage and return ordered (chapter, Operation, new, previous) list."""
    ordered = [
        (sec, p)
        for sec, plist in kart.sections.items()
        if sec not in MARIO_SECTIONS
        for p in plist
    ]
    accounted = set()
    plan = []
    for chapter, operations in chapters:
        recent = []
        for step in operations:
            for rule in (*step.take, *step.context, *step.attach):
                if not select(ordered, (rule,)):
                    raise ValueError(f"{step.title}: no such placement matches {rule!r}")
            new = select(ordered, step.take)
            names = {p.name for p in new}
            if names & accounted or len(names) != len(new):
                raise ValueError(f"{step.title}: repeated placement {sorted(names & accounted)}")
            extra = select(ordered, step.context + step.attach)
            unbuilt = [p.name for p in extra if p.name not in accounted]
            if unbuilt:
                raise ValueError(f"{step.title}: unbuilt context {unbuilt[:6]}")
            shown = extra if step.context_only else [*extra, *recent]
            previous = list({p.name: p for p in shown}.values())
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
        print(f"  Step {idx:03d} [{ch:36s}] {op_item.title:54s} | +{custom_n:2d} custom, +{stock_n:3d} stock")
