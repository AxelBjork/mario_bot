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
    context_only: bool = False
    attach: tuple = ()  # Move a subassembly built in earlier steps into place.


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
):
    return Operation(title, take, instruction, context, view, note, spread, special, donor_module,
                     context_only, attach)


CHAPTERS = (
    (
        "Rear drive cages",
        (
            op(
                'Find the slow motor sockets',
                rear("motor"),
                'Use the circled socket on both motors.',
                note="Check the sockets at the same low power. The one that turns fewer times is the slow socket.",
                special="motor",
            ),
            op(
                'Pin the bottom rails to the motors',
                rear("motor rail 40", "gearbox cage rail 40", "motor pin 40/*"),
                'Use a 9L beam against each motor and a 15L beam outside it. Push the four blue pins in from the outside.',
                view=LOW_AFT,
            ),
            op(
                'Pin the top rails to the motors',
                rear("motor rail -40", "gearbox cage rail -40", "motor pin -40/*"),
                'Use a 9L beam against each motor and an 11L beam outside it. Push the four blue pins in from the outside.',
                view=AFT,
            ),
            op(
                'Add the 5L mounting tabs',
                rear("motor cage exit rail", "cage exit pin *"),
                'Pin each tab to the inside of a bottom rail. Leave the two front holes open.',
                view=(1.0, 0.85, 1.15),
            ),
            op(
                'Brace the front of each motor frame',
                rear("box vertical web *", "web pin *"),
                'Pin the two upright 5L beams between the top and bottom rails.',
                view=AFT,
            ),
            op(
                'Set the inner 13L rails in place',
                rear("bearing rail 160", "rear gearbox cross tie spacer"),
                'Set each long rail against the uprights. Hold the short spacer at the back.',
                view=AFT,
            ),
            op(
                'Pin on the upper 3L beams',
                rear("upper bearing web", "outer bearing inner web pin"),
                'Use the front hole of each 3L beam. Leave the rear hole open.',
                view=AFT,
            ),
        ),
    ),
    (
        "Rear 3:1 gearboxes",
        (
            op(
                'Place the two half bushes',
                rear("input thrust inner", "wheel inner collar"),
                'Place the two half bushes where the arrows point. Hold them there for the next step.',
                context=rear("motor", "bearing rail 160", "box vertical web *"),
                view=AFT,
                special="rear-stack",
            ),
            op(
                'Set the two gears in place',
                rear("pinion", "driven gear"),
                'Hold the small gear by the circled motor socket. Line up its teeth with the large gear.',
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar"),
                view=AFT,
            ),
            op(
                'Slide in both axles',
                rear("input axle", "wheel axle"),
                'Push the 6L axle into the motor. Stop the 8L axle flush with the inside half bush.',
                context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar", "pinion", "driven gear"),
                view=AFT,
                special="rear-stack",
            ),
            op(
                'Slide on the outer 13L rails',
                rear("bearing rail 200"),
                'Slide each rail over both axles.',
                context=rear("motor", "motor rail *", "gearbox cage rail *", "box vertical web *", "bearing rail 160", "rear gearbox cross tie spacer", "input axle", "wheel axle", "pinion", "driven gear"),
                view=AFT,
                spread=(55, 0, 0),
            ),
            op(
                'Pin both ends of each gearbox',
                rear("gearbox rear cross tie *", "gearbox front cross tie *"),
                'Push in the four blue pins on each side.',
                context=rear("motor", "motor rail *", "gearbox cage rail *", "box vertical web *", "bearing rail 160", "rear gearbox cross tie spacer", "input axle", "wheel axle", "pinion", "driven gear"),
                view=AFT,
                spread=(38, 0, 0),
            ),
            op(
                'Add the outer T braces',
                rear("outer bearing T", "outer bearing vertical spacer", "outer bearing round pin", "outer bearing brace pin", "outer bearing brace lower pin"),
                'Slide the T beam over the two axles. Fit the short upright spacer and push in the three pins.',
                context=rear("bearing rail 200", "upper bearing web", "gearbox cage rail -40", "input axle", "wheel axle"),
                view=AFT,
            ),
            op(
                'Add the outside half bushes',
                rear("input outer collar", "wheel outer collar"),
                'Push the bushes against the T beams. Turn both wheel axles by hand to check they spin freely.',
                context=rear("outer bearing T", "bearing rail 200", "input axle", "wheel axle"),
                view=AFT,
                note="Set the rear wheels aside until the wheels chapter.",
            ),
        ),
    ),
    (
        "Main chassis and rear bridge",
        (
            op(
                'Stack and pin the main rails',
                parts(C, "longitudinal rail *", "upper side rail *", "mid rail splice pin *"),
                'Stack one 9L beam over each 13L beam. Leave the blue pin sticking up on the left.',
                view=ISO,
            ),
            op(
                'Pin on the rear corner blocks',
                parts(C, "90-degree rear chassis joint *", "lower chassis joint pin *", "rear chassis tie *"),
                'Fit the blocks under the rails. Face their side holes outward.',
                view=LOW,
            ),
            op(
                'Join the rear drive units',
                parts(C, "rear chassis face pin *"),
                'Line up the tabs with the corner blocks. Push in two pins on each side.',
                context=rear("motor", "motor rail *", "gearbox cage rail *", "motor cage exit rail", "bearing rail 160", "bearing rail 200", "outer bearing T"),
                view=ISO,
                spread=(0.0, 0.0, 40.0),
            ),
            op(
                'Add the forward crossbeams',
                parts(C, "pinned middle cross tie *", "forward cross tie pin *"),
                'Pin both 11L beams to the underside.',
                view=LOW,
            ),
            op(
                'Pin on the side supports',
                parts(C, "pod outrigger *"),
                'Fit the L beams and the short straight beams. Push the axle end of each blue pin down into the L beam.',
                view=LOW,
            ),
            op(
                'Add the pod rails',
                parts(C, "pod side rail *"),
                'Press one 7L beam onto the pins on each side.',
                view=ISO,
                spread=(0, -38, 0),
            ),
            op(
                'Pin up the rear posts',
                parts(C, "rear bridge riser *"),
                'Pin two upright 3L beams to each inner gearbox rail.',
                context=rear("bearing rail 160", "rear gearbox cross tie spacer", "gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                'Add the connectors to the rear posts',
                parts(C, "rear bridge angle conn *"),
                'Face all four open holes up.',
                context=rear("bearing rail 160", "rear gearbox cross tie spacer", "gearbox cage rail -40"),
                view=AFT,
                spread=(0, -38, 0),
            ),
            op(
                'Lay the rear crossbeams in place',
                parts(C, "rear transom crossbeam *"),
                'Set both 13L beams across the four posts.',
                context=parts(C, "rear bridge riser *", "rear bridge angle conn *"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                'Pin the upper engine rails',
                parts(C, "rear bridge stack pin *", "rear engine upper rail *"),
                'Add both 5L rails and push the four blue pins straight down.',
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
                'Lay out the lower front beam',
                parts(F, "crossbar 0", "* end bearing 20"),
                'Put a 5L end beam at each end of the lower 15L beam.',
                view=ISO,
            ),
            op(
                'Stack the upper end beams',
                parts(F, "* end bearing -20", "crossbox through-pin *"),
                'Add the two upper 5L beams and pin through the stacks.',
                view=ISO,
                spread=(0, -38, 0),
            ),
            op(
                'Pin the upper front beam',
                parts(F, "crossbar -40", "crossbox upper lock pin *"),
                'Add the upper 15L beam. Keep the outside holes open for the steering axles.',
                view=ISO,
                spread=(0, -38, 0),
            ),
            op(
                'Set the front rails on the chassis',
                parts(F, "front longitudinal rail *", "front chassis spacer rail *"),
                'Stack the short spacers under the 9L rails.',
                context=parts(C, "longitudinal rail *", "pinned middle cross tie *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Lower the front beam assembly onto the rails',
                (),
                'Set the assembled front beams on the ends of the rails.',
                context=parts(C, "longitudinal rail *", "pinned middle cross tie *")
                + parts(F, "front longitudinal rail *", "front chassis spacer rail *"),
                attach=parts(F, "crossbar *", "* end bearing *", "crossbox through-pin *", "crossbox upper lock pin *"),
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Pin the front rails to the chassis',
                parts(C, "chassis front stack pin *"),
                'Push the four blue pins straight down into the rear ends of the rails.',
                context=parts(C, "longitudinal rail *", "pinned middle cross tie *"),
                spread=(0.0, -38.0, 0.0),
            ),
            op(
                'Pin on the nose supports',
                parts(F, "front nose dropper -1", "front nose dropper 1", "front nose dropper top pin *"),
                'Pin a 5L beam under each front rail.',
                context=parts(F, "front longitudinal rail *", "crossbar *"),
                view=LOW,
            ),
            op(
                'Pin on the lower nose beams',
                parts(F, "front nose lower crossbeam *", "front nose dropper bot pin *"),
                'Pin both 9L beams to the underside of the supports.',
                context=parts(F, "front longitudinal rail *", "crossbar *"),
                view=LOW,
                spread=(0, 35, 0),
            ),
            op(
                'Pin on the four angle connectors',
                parts(F, "front nose angle conn *", "front nose angle pin *"),
                'Point the side pins toward the middle.',
                context=parts(F, "front nose dropper *", "front nose lower crossbeam *"),
                view=ISO,
            ),
            op(
                'Fit the bumper rails',
                parts(F, "front bumper carrier rail *"),
                'Push one 7L rail onto each pair of pins.',
                context=parts(F, "front nose dropper *", "front nose lower crossbeam *"),
                view=ISO,
            ),
            op(
                'Build the rack bed',
                parts(F, "rack bed support strut *", "rack bed strut pin *", "rack bottom slide bed"),
                'Pin on the two short supports and set the 7L beam across them.',
                context=parts(C, "pinned middle cross tie *") + parts(F, "front longitudinal rail *", "crossbar *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Set the rear rack guide on its spacers',
                parts(F, "rack guide rail rear", "rack guide rear spacer *"),
                'Put a full bush under each end of the guide.',
                context=parts(F, "rack bottom slide bed", "rack bed support strut *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
                context_only=True,
            ),
            op(
                'Lock the rear guide with plain axles',
                parts(F, "rack guide rear lock axle *", "rack guide rear * retainer *"),
                'Use the plain 4L axles. Fit a half bush above and below each guide end.',
                context=parts(F, "rack bottom slide bed", "rack guide rail rear", "rack guide rear spacer *"),
                view=LOW_AFT,
                special="rack-guide",
                context_only=True,
            ),
            op(
                'Set the front rack guide on its spacers',
                parts(F, "rack guide rail front", "rack guide front spacer *"),
                'Put a full bush under each end of the front guide.',
                context=parts(F, "rack bottom slide bed", "rack bed support strut *", "rack guide rail rear"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
                context_only=True,
            ),
            op(
                'Lock the front guide with stopped axles',
                parts(F, "rack guide front lock axle *", "rack guide front bot retainer *"),
                'Seat the axle heads flush. Press the two half bushes on from below.',
                context=parts(F, "rack bottom slide bed", "rack guide rail front", "rack guide front spacer *"),
                view=LOW,
                special="rack-guide",
                context_only=True,
            ),
        ),
    ),
    (
        "Powered steering and column",
        (
            op(
                'Build the bottom of the rack',
                parts(S, "guided rack carrier plate 2x8", "guided rack slider beam 3M", "rack slider lock pin *"),
                'On the bench, pin the 3L slider under the plate.',
                view=LOW,
                context_only=True,
            ),
            op(
                'Add the rack gear and smooth tiles',
                parts(S, "guided linear gear rack 1x4", "rack upper glide tile *"),
                'Put the gear at the back and the two tiles in front. Face the teeth up.',
                context=parts(S, "guided rack carrier plate 2x8"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Drop the rack into its guides',
                (),
                'Lower the completed rack into the channel. Slide it left and right by hand.',
                context=parts(F, "rack bottom slide bed", "rack guide rail *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
                attach=parts(S, "guided *", "rack upper glide tile *", "rack slider lock pin *"),
                context_only=True,
            ),
            op(
                'Fit the front steering pivots',
                parts(S, "* knuckle", "* kingpin", "* lower kingpin bush"),
                'Point each wheel block’s axle hole out. Slide the 6L axle down and cap the bottom with a half bush.',
                context=parts(F, "* end bearing *", "crossbar *"),
                view=ISO,
                special="front-kingpin",
            ),
            op(
                'Stack the steering arms',
                parts(S, "* crank lower spacer -40", "* keyed arm *", "* upper kingpin bush"),
                'Slide on the full bushes and two elbows per side. Point the elbows back and inward. Cap with half bushes.',
                context=parts(F, "* end bearing *", "crossbar *") + parts(S, "* knuckle", "* kingpin"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                'Fit the steering links to the rack',
                parts(S, "* articulated tie rod 6M", "* rack pivot *"),
                'Use a 2L axle and a half bush above and below each link.',
                context=parts(F, "rack bottom slide bed", "rack guide rail *", "crossbar *")
                + parts(S, "guided *", "* keyed arm *", "* knuckle", "* kingpin"),
                view=TOP,
                note="Slide the rack by hand left and right across the full operating stroke. Verify symmetric wheel sweep and zero rubbing before mounting the motor cradle.",
            ),
            op(
                'Pin the links to the steering arms',
                parts(S, "* knuckle tie pin"),
                'Center the rack and point the wheel blocks straight ahead. Push in the short pins.',
                context=parts(F, "rack bottom slide bed", "rack guide rail *", "crossbar *")
                + parts(S, "guided *", "* keyed arm *", "* knuckle", "* kingpin"),
                view=TOP,
                note="Slide the rack both ways. Check that the links move freely.",
            ),
            op(
                'Pin on the motor mount brackets',
                parts(F, "cradle base *"),
                'Point the side pins toward the middle.',
                context=parts(F, "front longitudinal rail *", "front nose dropper *"),
                view=ISO,
            ),
            op(
                'Build the two lower motor mount legs',
                parts(F, "cradle leg bottom brick *", "cradle leg plate *"),
                'Push both bricks onto the side pins. Stack two plates on each brick.',
                context=parts(F, "front longitudinal rail *", "front nose dropper *"),
                view=ISO,
            ),
            op(
                'Pin the upper motor rails in place',
                parts(F, "88013 cradle spine *", "cradle leg top *"),
                'Add the 1 × 1 bricks with holes facing sideways. Pin an 11L rail to each pair.',
                context=parts(F, "cradle leg bottom brick *", "cradle leg plate *", "cradle base *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Hang the short straps from the rails',
                parts(F, "88013 rail vertical strap *", "88013 strap top pin *"),
                'Pin the four short beams to the outside of the 11L rails.',
                context=parts(F, "cradle leg bottom brick *", "cradle leg plate *", "cradle base *"),
                view=ISO,
            ),
            op(
                'Fit the lower motor rails',
                parts(F, "88013 motor lower rail *", "88013 strap bot pin *"),
                'Set the 9L rails inside the straps. Pin the rear straps to the 9L rails. Leave the other two holes open for the motor.',
                context=parts(F, "cradle leg bottom brick *", "cradle leg plate *", "cradle base *"),
                view=LOW,
            ),
            op(
                'Add the two steering stop pins',
                parts(F, "steering hard stop pin *"),
                'Push the pins into the rear holes shown. Leave their ends sticking in toward each other.',
                context=parts(F, "cradle leg bottom brick *", "cradle leg plate *", "cradle base *"),
                view=LOW,
            ),
            op(
                'Set the two gear bearings in place',
                parts(F, "pinion front bearing brick", "pinion rear bearing brick", "pinion bearing cheek *"),
                'Face the holes of both center bricks front to back. Fit the four side bricks as shown.',
                context=parts(F, "88013 cradle spine *", "cradle leg top *") + parts(S, "guided linear gear rack 1x4", "rack upper glide tile *"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                'Tie the bearings together with plates',
                parts(F, "pinion roof rear tie plate", "pinion roof front tie plate"),
                'Bridge the bearing bricks with the two lower plates.',
                context=parts(F, "88013 cradle spine *", "cradle leg top *") + parts(S, "guided linear gear rack 1x4", "rack upper glide tile *"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                'Finish the top of the gear housing',
                parts(F, "pinion roof side plate *", "column front anchor base plate"),
                'Add the two side plates and the small center plate.',
                context=parts(F, "88013 cradle spine *", "cradle leg top *") + parts(S, "guided linear gear rack 1x4", "rack upper glide tile *"),
                view=AFT,
                spread=(0.0, -45.0, 0.0),
            ),
            op(
                'Pin the steering motor between the rails',
                parts(S, "88013 centerline steering motor") + parts(F, "88013 mount pin *"),
                'Face the spinning socket toward the back. Use the four lower side holes shown.',
                context=parts(F, "88013 motor lower rail *", "88013 rail vertical strap *"),
                view=LOW,
                special="motor-mount",
                context_only=True,
            ),
            op(
                'Slide the axle through the steering gear',
                parts(S, "steering primary shaft", "steering 8T reinforced pinion", "steering shaft front spacer", "steering shaft hard stop arm"),
                'Center the rack. Hold the gear between the bearings. Slide the 7L axle in from the rear and through the spacer and red stop arm into the motor.',
                context=parts(F, "pinion *", "steering hard stop pin *", "88013 motor lower rail *") + parts(S, "88013 centerline steering motor", "guided linear gear rack 1x4"),
                view=ISO_L,
                special="pinion-mesh",
                note="Point the red stop arm down between the two stop pins.",
                context_only=True,
            ),
            op(
                'Cap the steering axle',
                parts(S, "steering shaft rear collar"),
                'Fit the half bush onto the back of the axle. Turn gently to check that the gear moves the rack.',
                context=parts(F, "pinion *") + parts(S, "steering primary shaft"),
                view=AFT,
                context_only=True,
            ),
            op(
                'Pin the short trim beams',
                parts(F, "* susp frame accent pin", "* susp frame accent beam"),
                'Pin the inside hole of each short beam to the top crossbeam.',
                context=parts(F, "crossbar *", "front longitudinal rail *", "88013 cradle spine *"),
                view=ISO,
            ),
            op(
                'Lock the front beam stack',
                parts(F, "front crossbox lock *"),
                'Slide a 5L axle through each stack. Add one half bush at each end.',
                context=parts(F, "crossbar *", "front longitudinal rail *", "88013 cradle spine *"),
                view=ISO,
            ),
            op(
                'Cap the ends of the trim beams',
                parts(F, "* susp frame accent collar*"),
                'Insert the two short axles and add the full bushes.',
                context=parts(F, "crossbar *", "front longitudinal rail *", "88013 cradle spine *"),
                view=ISO,
            ),
            op(
                'Build the steering wheel supports',
                parts(COL, "column riser *", "column front anchor *"),
                'Stack the three pairs of bricks on top of the gear housing.',
                context=parts(F, "pinion roof *", "column front anchor base plate", "88013 cradle spine *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Lock in the angled wheel mount',
                parts(COL, "column cross lock axle", "column anti-rotation axle", "column dashboard angle mount"),
                'Fit the angled connector between the two side bricks. Add the cross axle and the short front axle.',
                context=parts(F, "pinion roof *", "column front anchor base plate", "88013 cradle spine *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Fit the steering wheel',
                parts(COL, "steering column short axle 4M", "steering column dash collar", "original 2741 steering wheel"),
                'Slide the half bush onto the 4L axle. Fit the axle and push on the original steering wheel.',
                context=parts(COL, "column *"),
                view=AFT,
            ),
        ),
    ),
    (
        "Electronics, actuator and wiring",
        (
            op(
                'Fit the hub bay brackets',
                parts(H, "hub rear fork -1", "hub rear fork 1", "hub rear rail pin *", "hub right-angle dock *", "controller rail anchor *"),
                'Pin the two short beams at the rear. Fit the two corner blocks at the front.',
                context=parts(C, "longitudinal rail *", "upper side rail *", "90-degree rear chassis joint *"),
                view=ISO,
            ),
            op(
                'Attach the brackets to the hub on the bench',
                parts(H, "BuWizz hub", "hub vertical dock *", "hub pin *", "hub rear integrated pin *"),
                'Pin the four short beams to the lower side holes. Add both angle connectors at the rear.',
                view=LOW_AFT,
                special="hub-bench",
                context_only=True,
            ),
            op(
                'Lower the hub into the chassis',
                (),
                'Keep the power button and USB-C port up. Face the Powered Up ports toward the nose.',
                context=parts(C, "longitudinal rail *", "upper side rail *") + parts(H, "hub rear fork -1", "hub rear fork 1", "hub right-angle dock *"),
                view=ISO,
                spread=(0.0, -55.0, 0.0),
                attach=parts(H, "BuWizz hub", "hub vertical dock *", "hub pin *", "hub rear integrated pin *"),
                context_only=True,
            ),
            op(
                'Pin the hub to the chassis',
                parts(H, "hub rear fork pin *", "hub dock lower pin *"),
                'Press the two rear pins down. Slide the two front pins in from the sides.',
                context=parts(C, "longitudinal rail *") + parts(H, "BuWizz hub", "hub vertical dock *", "hub rear fork -1", "hub rear fork 1", "hub right-angle dock *", "hub rear integrated pin *"),
                view=LOW,
            ),
            op(
                'Fit the button mount',
                parts(H, "power button guide mount", "power button mount pin 260"),
                'Set the L beam onto the blue pin and add the second pin.',
                context=parts(C, "upper side rail -1", "longitudinal rail -1", "mid rail splice pin -1/280") + parts(H, "BuWizz hub"),
                view=ISO_L,
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Build the two button guides',
                parts(H, "power button * guide shaft", "power button * guide bot lock", "power button * stop collar"),
                'Fit both 4L axles and the half bushes under and above the mount.',
                context=parts(H, "power button guide mount"),
                view=ISO_L,
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Slide on the button bar',
                parts(H, "power button bridge bar", "power button * guide retainer"),
                'Slide the bar down over both axles. Cap their tips with half bushes.',
                context=parts(H, "power button guide mount", "power button * guide shaft", "power button * stop collar"),
                view=ISO_L,
                spread=(0.0, -45.0, 0.0),
                context_only=True,
            ),
            op(
                'Fit the red button plunger',
                parts(H, "power button plunger *"),
                'Fit the short red axle above the hub button. Lock it with a red half bush on each side of the bar.',
                context=parts(H, "BuWizz hub", "power button bridge bar", "power button * guide shaft"),
                view=ISO_L,
                special="button-plunger",
                context_only=True,
            ),
            op(
                'Add the yellow button cap',
                parts(H, "power button thumb *"),
                'Fit the axle and yellow cap at the outside end. Lock the axle underneath with the half bush.',
                context=parts(H, "BuWizz hub", "power button bridge bar", "power button plunger *", "power button * guide shaft"),
                view=ISO_L,
                note="Press the yellow cap to check that it moves freely and the USB-C port stays clear.",
                context_only=True,
            ),
            op(
                'Fit the three cable clips',
                parts(H, "cable clip *"),
                'Add one clip on each rear motor rail and one on the front right rail.',
                context=parts(C, "longitudinal rail *", "upper side rail *") + rear("motor rail -40") + parts(H, "BuWizz hub"),
                view=ISO,
            ),
            op(
                'Route the three motor cables',
                (),
                'Plug the rear motors into separate PF ports. Follow the teal line to PU Port 3.',
                special="wiring",
                note="With the wheels raised, check drive direction and steering before fitting bodywork. Leave slack around the rack and gears.",
            ),
        ),
    ),
    (
        "Cockpit, dashboard and seat pan",
        (
            op(
                'Pin down the seat supports',
                parts(CK, "* seat pedestal *"),
                'Push two stud pins into each rail. Add a brick and a plate on each pair.',
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                'Add the four seat mounting plates',
                parts(CK, "* seat mount jumper *"),
                'Set the four jumper plates on the supports as shown.',
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
                spread=(0, -38, 0),
            ),
            op(
                'Build the footwell ledges',
                parts(CK, "* fwd pedestal *", "* footwell ledge plate"),
                'Use two stud pins and two bricks per side. Press a ledge plate on top.',
                context=parts(C, "upper side rail *") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                'Build the two pedals',
                parts(CK, "* pedal *"),
                'Press the grey slopes onto the pedal plates.',
                context=parts(CK, "* pedestal *", "* footwell ledge plate") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                'Add the front cockpit trim',
                parts(CK, "* coaming tie plate", "* coaming fwd bow", "* coaming aft tile"),
                'Fit a plate, curved piece, and tile on each side.',
                context=parts(CK, "* pedestal *", "* footwell ledge plate") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                'Finish the right cockpit side',
                parts(CK, "* coaming mid *"),
                'Pin on the brick and add the plate and curved piece. Leave the left side open for the yellow button.',
                context=parts(CK, "* pedestal *", "* footwell ledge plate") + parts(H, "BuWizz hub", "power button *"),
                view=ISO,
            ),
            op(
                'Build the middle of the dashboard',
                parts(CK, "cockpit dash *"),
                'Stack the two plates and fit the small curved hood.',
                context=parts(COL, "column *", "steering column *") + parts(F, "pinion roof *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Attach the dashboard wings',
                parts(CK, "* dash wing plate", "* dash brow lock"),
                'Add the two wing plates and the two plates that lock them down.',
                context=parts(COL, "column *", "steering column *") + parts(F, "pinion roof *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Add the curved dashboard trim',
                parts(CK, "* dash brow bow", "* dash outer slope"),
                'Fit the curved pieces and outer slopes.',
                context=parts(COL, "column *", "steering column *") + parts(F, "pinion roof *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Add the two dashboard gauges',
                parts(CK, "* dash gauge *"),
                'Fit the two grey tiles and the small black hoods.',
                context=parts(COL, "column *", "steering column *") + parts(F, "pinion roof *"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Build the underside of the seat',
                parts(CK, "seat deck main pan", "seat deck spine tie", "seat deck spine riser"),
                'On the bench, fit the two plates to the large black seat plate.',
                view=LOW_AFT,
                context_only=True,
            ),
            op(
                'Finish the top of the seat',
                parts(CK, "seat deck front tile *", "seat deck bolster *"),
                'Add the two smooth tiles and build the two side pads.',
                view=ISO,
                context=parts(CK, "seat deck main pan"),
                context_only=True,
            ),
            op(
                "Clip the stock 72037 seat backrest positively onto the pan",
                parts(CK, "*(#*)*"),
                "Snap the two original donor 72037 black 1 × 2 open C-clip plates (#101/#102, 44861) onto the rear 2 × 2 spine riser, attach the donor 1 × 2 handle-bar plate (#1066, 48336) to the retained 40-piece black curved backrest, and clip the backrest positively into both C-clips along with the white side bolsters. "
                "Set this complete seat bucket aside—it snaps onto the four jumper studs together with Mario in Final Assembly so USB-C charging takes a single-module lift.",
                context=parts(CK, "seat deck *"),
                view=ISO,
                spread=(0.0, -45.0, 0.0),
                donor_module="72037 seat backrest & clips (43 pcs)",
            ),
        ),
    ),
    (
        "Side pods, rear engine and valance",
        (
            op(
                "Mount both bench-adapted original 72037 side pods",
                pods("pod rail stud pin *", "pod mount jumper *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                "Place two upward-facing Dark Bluish Gray stud pins into holes z=260 & z=280 of each black 7L pod side rail and top them with two black 1 × 2 jumper plates (15573) bridging the exact half-stud offset into stock underside plates #266/#272 (left) and #242/#245 (right). "
                "Remove only the conflicting internal stock pins (retaining white 1 × 6 tie plate #264/#240) on the bench, then snap each 100-piece pod shell straight onto its jumper studs.",
                context=parts(C, "pod side rail *", "pod outrigger *") + rear("gearbox cage rail -40"),
                view=ISO,
                special="pods-donor",
                donor_module="72037 side pod shells (2 × 100 pcs)",
            ),
            op(
                'Pin on the rear pod mounts',
                pods("pod rear pin *", "pod rear mount brick *"),
                'Pin two black blocks to the outside of each rear motor frame.',
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + rear("gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                'Build the blue pod skirts',
                pods("pod rear white belt", "pod rear blue *"),
                'Add the lower blue plates, blue bricks, and white strips.',
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + rear("gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                'Add the white pod curves',
                pods("pod rear white side bow *"),
                'Fit both white curved pieces on each side.',
                context=parts(LP, "*(#*)*") + parts(RP, "*(#*)*") + rear("gearbox cage rail -40"),
                view=AFT,
            ),
            op(
                'Bridge the rear pods with red plates',
                pods("pod rear red deck"),
                'Put one 4 × 4 red plate on each rear pod.',
                context=pods("pod rear mount brick *", "pod rear white *", "pod rear blue *"),
                view=AFT,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Finish the red rear pod tops',
                pods("pod rear red bow *"),
                'Add the four curved red pieces per side.',
                context=pods("pod rear mount brick *", "pod rear white *", "pod rear blue *"),
                view=AFT,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Fit the blue pod bases',
                pods("pod fwd pin *", "pod fwd blue base", "pod fwd blue chin"),
                'Push in the stud pins. Fit the long blue plates and the bricks underneath them.',
                context=parts(C, "pod side rail *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Build the blue front corners',
                pods("pod fwd blue riser", "pod fwd blue bow outer"),
                'Add a blue brick and an outside curve on each side.',
                context=parts(C, "pod side rail *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Add the white stripe',
                pods("pod fwd white *"),
                'Build the white layer on both blue corners.',
                context=parts(C, "pod side rail *") + parts(LP, "*(#*)*") + parts(RP, "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Cap both pod fronts in red',
                pods("pod fwd red *"),
                'Fit the two red curves on each pod.',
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
                "Install the symmetric twin exhausts",
                parts(EX, "*(#*)*"),
                "Verify both black angled manifold connectors (#881 left and #879 right, 32016) are seated symmetrically on the left and right engine manifold sockets. "
                "Seat both unsplit original 72037 twin exhaust barrels onto the engine manifold mounts with their yellow outlet rings symmetric outboard.",
                context=parts(RE, "*(#*)*"),
                view=AFT,
                spread=(0.0, -35.0, -35.0),
                donor_module="72037 twin exhausts (29 pcs)",
            ),
            op(
                'Fit the rear cover plates',
                parts(RE, "* rear shroud pin *", "* rear shroud plate"),
                'Push two stud pins into each rail and fit the black plates.',
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *") + rear("gearbox cage rail -40"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Finish the rear covers',
                parts(RE, "* rear shroud bow *", "* rear shroud fwd plate", "* rear brake accent"),
                'Add the black curves and the small red trim pieces.',
                context=parts(C, "rear engine upper rail *", "rear transom crossbeam *") + rear("gearbox cage rail -40"),
                view=AFT,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Pin the rear bumper base',
                parts(RE, "rear valance pin *", "rear valance white bar center", "* rear valance white mid", "* rear valance blue wing"),
                'Push in the six stud pins. Add the white base plates and blue wings.',
                context=parts(C, "rear transom crossbeam -180") + parts(RE, "* rear shroud *", "* rear brake accent"),
                view=AFT,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Finish the rear bumper trim',
                parts(RE, "rear valance white tile center", "* rear valance white trim", "* rear valance blue corner"),
                'Add the white pieces in the middle and the blue curves at the ends.',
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
                'Build the red nose walls',
                parts(FB, "* nose cheek base", "* nose cheek wall"),
                'Fit the long red plates and walls on both sides.',
                context=parts(F, "cradle leg top brick *", "88013 cradle spine *") + parts(FB, "*(#*)*"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Add the red nose curves',
                parts(FB, "* nose cheek bow *"),
                'Fit the two curved red pieces to the outside of each wall.',
                context=parts(F, "cradle leg top brick *", "88013 cradle spine *") + parts(FB, "*(#*)*"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Add the white shoulder plates',
                parts(FB, "* raised shoulder deck"),
                'Press one large white plate onto each red wall.',
                context=parts(FB, "* nose cheek *", "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Finish the white shoulder curves',
                parts(FB, "* raised shoulder bow *", "* shoulder nose taper"),
                'Add three matching curves and the smaller front piece per side.',
                context=parts(FB, "* nose cheek *", "*(#*)*"),
                view=ISO,
                spread=(0.0, -35.0, 0.0),
            ),
            op(
                'Join the shoulders to the dashboard',
                parts(FB, "* upper cowl wall", "* shoulder inner red fillet", "* shoulder fwd *"),
                'Add the red walls and the small red trim pieces on both sides.',
                context=parts(FB, "* raised shoulder *", "* nose cheek *") + parts(CK, "cockpit dash *", "* dash *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Build the bridge across the nose',
                parts(FB, "* cowl bridge *plate", "cowl bridge center plate", "cowl bridge center tie"),
                'Add the red side and center plates, then lock them together with the top plates.',
                context=parts(FB, "* raised shoulder *", "* nose cheek *") + parts(CK, "cockpit dash *", "* dash *"),
                view=ISO,
                spread=(0.0, -40.0, 0.0),
            ),
            op(
                'Finish the red bridge with curves',
                parts(FB, "* cowl bridge bow *", "cowl bridge center bow"),
                'Set all five curves on the bridge.',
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
                'Slide on the rear wheels',
                rear("rim", "tyre"),
                'Push each original wheel onto its axle until it reaches the inside half bush.',
                context=rear("wheel axle", "outer bearing T", "wheel outer collar"),
                view=AFT,
                special="rear-wheel",
            ),
            op(
                'Lock the rear wheels and add the caps',
                rear("wheel cap thrust collar", "rear hubcap adapter", "stock rear hubcap*"),
                'Fit the half bushes and round plates. Press both yellow caps flush.',
                context=rear("wheel axle", "outer bearing T", "wheel outer collar"),
                view=AFT,
                special="rear-wheel",
            ),
            op(
                'Fit the front wheels and axles',
                parts(S, "* spindle", "* spindle inner collar", "* spindle inner spacer", "* original rim", "* original tyre"),
                'Slide each axle in from the outside of its wheel. Add the full bush between the wheel and steering block, then fit the inside half bush.',
                context=parts(S, "* knuckle", "* kingpin") + parts(F, "* end bearing *"),
                view=ISO,
                special="front-stack",
            ),
            op(
                'Lock the front wheels and add the caps',
                parts(S, "* outer thrust collar", "* hubcap adapter", "* original yellow hubcap"),
                'Fit the outside half bushes and round plates. Press both yellow caps flush.',
                context=parts(S, "* knuckle", "* kingpin") + parts(F, "* end bearing *"),
                view=ISO,
                special="front-stack",
                note="Turn the steering both ways by hand. Check that the tyres clear the body.",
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
        print(f"  Step {idx:02d} [{ch:36s}] {op_item.title:54s} | +{custom_n:2d} custom, +{stock_n:3d} stock")
