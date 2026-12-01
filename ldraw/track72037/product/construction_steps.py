"""Ordered workbench operations for the frozen product CAD placements."""
from dataclasses import dataclass
from fnmatch import fnmatchcase

C = "technic-chassis"
F = "front-frame"
S = "front-steering"
H = "hub-and-seat"
N = "retained-bodywork"
P = "body-panels"
E = "rear-engine"
D = "rear-engine-docks"
W = "cockpit"
M = "motor-fairing"

ISO = (1, -1.35, 1.15)
AFT = (1, -1.35, -1.15)
TOP = (0, -1, 0)
LOW = (1, .95, 1.2)
UP = (0, -1, 0)
FRONT_UP = (0, 0, 1)


def parts(section, *names):
    return tuple((section, name) for name in names)


def rear(*names):
    return tuple(rule for side in ("drive-left", "drive-right")
                 for rule in parts(side, *(f"{side} {name}" for name in names)))


def pods(*names):
    return tuple(rule for side in ("left", "right")
                 for rule in parts(f"{side}-pod", *(f"{side} {name}" for name in names)))


@dataclass(frozen=True)
class Operation:
    title: str
    take: tuple
    instruction: str
    context: tuple = ()
    view: tuple = ISO
    note: str = ""
    # Optional distance from the assembled point back along the insertion path.
    spread: tuple = ()
    special: str = ""


def op(title, take, instruction, *, context=(), view=ISO, note="", spread=(), special=""):
    return Operation(title, take, instruction, context, view, note, spread, special)


CHAPTERS = (
    ("Rear drive cages", (
        op("Identify both slow outputs", rear("motor"),
           "Lay the motors with the mounting channels above and below each case. The red sockets face the wheels. "
           "The circled socket is the rearward, outer output in this orientation.",
           note="Before fitting gears, compare both sockets at the same low power for the same timed interval on each motor. "
                "The circled socket must make fewer turns. Record the result with your motors.", special="motor"),
        op("Pin the lower cage rails", rear("motor rail 40", "gearbox cage rail 40", "motor pin 40/*"),
           "Put a 9L beam on the lower motor channel and a 15L beam beside it, farther outboard. "
           "Align the four pin sites in the drawings. Push the four 3L pins inward from the exposed face at each motor.",
           view=(1, .9, -1)),
        op("Pin the upper cage rails", rear("motor rail -40", "gearbox cage rail -40", "motor pin -40/*"),
           "Repeat on the upper motor channel with a 9L and an 11L beam. Match the upper and lower beams to the illustrated motor holes. "
           "Leave the open space directly outside the red sockets clear for the gears.", view=AFT),
        op("Fit the 5L chassis tabs", rear("motor cage exit rail", "cage exit pin *"),
           "Add a 5L beam at the forward end beside the lower cage rail. Use the first, second and fourth holes of the 5L beam, counting from the motor end. "
           "Keep the two free holes available for the frame joint.", view=(1, .85, 1.15)),
        op("Brace the front of each cage", rear("box vertical web *", "web pin *"),
           "Hold two 5L beams upright between the upper and lower cage rails. Put the beams one hole pitch apart. "
           "Pin the top and bottom ends with the short 2L pins.", view=AFT),
        op("Set the inner bearing rails", rear("bearing rail 160", "rear gearbox cross tie spacer"),
           "Set the first 13L rail halfway between the top and bottom cage rails, against the upright webs. "
           "Set the 3L spacer at the rear cross-tie holes. Hold these pieces while loading the shafts. The next 13L rail will trap them.", view=AFT),
        op("Pin the upper bearing web", rear("upper bearing web", "outer bearing inner web pin"),
           "Pin a 3L beam beside the upper cage rail immediately forward of the short-axle line. "
           "Leave its rear hole open for the outer brace pin.", view=AFT),
    )),
    ("Rear gearboxes", (
        op("Load the two inboard half bushes", rear("input thrust inner", "wheel inner collar"),
           "Place one half bush on the motor side of each of the two bearing holes shown. "
           "Hold them in place as you load the gears and axles in the next two steps.",
           context=rear("motor", "bearing rail 160", "box vertical web *"), view=AFT, special="rear-stack"),
        op("Position the 8T and 24T gears", rear("pinion", "driven gear"),
           "Hold the 8T pinion in line with the selected motor socket. Place the 24T gear two holes farther aft. "
           "The gears lie in the same plane. Turn one slightly if the teeth meet tip to tip.",
           context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar"), view=AFT),
        op("Slide in the two shafts", rear("input axle", "wheel axle"),
           "From outside each cage, slide the 6L axle through the 8T gear and inner half bush into the slow motor socket. "
           "Slide the 12L axle through the 24T gear and its support. Keep the longer end of the 12L axle pointing outboard.",
           context=rear("motor", "bearing rail 160", "input thrust inner", "wheel inner collar"), view=AFT, special="rear-stack"),
        op("Close the middle bearing rails", rear("bearing rail 200", "gearbox rear cross tie *", "gearbox front cross tie *"),
           "Thread the second 13L rail over both shafts before pinning it. Drive two 3L cross ties through the front webs and two through the rear spacer. "
           "Support the inner rail as you push the pins through.",
           context=rear("bearing rail 160", "rear gearbox cross tie spacer", "box vertical web *"), view=AFT),
        op("Fit each outer T bearing", rear("outer bearing T", "outer bearing vertical spacer", "outer bearing round pin"),
           "Offer the T bearing from the outside so its two shaft holes slide onto the axles and its stem projects upward. "
           "Place the short upright spacer beside the stem and fit the short round pin at the centre of the T.",
           context=rear("upper bearing web", "gearbox cage rail -40"), view=AFT),
        op("Brace the outer T bearings", rear("outer bearing brace pin", "outer bearing brace lower pin"),
           "Push the upper 3L pin through the T stem and upright spacer into the upper web. "
           "Add the short 2L pin at the lower brace hole shown. Support the T as the pins seat.",
           context=rear("upper bearing web", "gearbox cage rail -40"), view=AFT),
        op("Retain and test the shafts", rear("input outer collar", "wheel outer collar"),
           "Slide a half bush onto each axle from outside the T bearing. Turn the 12L axle in both directions. "
           "Both gears should stay in mesh and turn freely. Leave enough end clearance for free motion.",
           context=rear("bearing rail 200", "outer bearing T"), view=AFT),
    )),
    ("Main frame", (
        op("Join the two long rails", parts(C, "longitudinal rail *", "pinned middle cross tie *", "forward cross tie pin *"),
           "Lay the two 13L rails parallel. Put the 11L crossmembers below them in the two forward positions shown. "
           "Use a 2L pin at each crossing. Count the crossmember positions one and three hole pitches behind the front end of each 13L rail.",
           view=TOP, special="rail"),
        op("Add the upper side rails", parts(C, "upper side rail *", "mid rail splice pin *"),
           "Lay one 9L beam on top of the rear section of each 13L rail. Its rear tip extends two holes behind the 13L. "
           "Pin through the two overlapping holes shown on each side.", view=TOP, special="rail"),
        op("Fit the rear angle blocks", parts(C, "90-degree rear chassis joint *", "lower chassis joint pin *", "rear chassis tie *"),
           "Place each 3 × 3 block below the rear end of its 13L rail. Fit the vertical pins before mating the drive cages. "
           "The horizontal holes at the outside of each block receive the motor tab pins.", view=LOW),
        op("Attach the two gearbox cages", parts(C, "rear chassis face pin *"),
           "Bring both modules up behind the rails. The wheel shafts point outward and the gears sit at the rear. "
           "Align the two free tab holes to the 3 × 3 block on each side and seat the four pins from the outside.",
           context=rear("motor", "gearbox cage rail 40", "motor cage exit rail", "outer bearing T", "wheel axle"), view=LOW,
           note="The grey rear assemblies were built earlier. Only the four joint pins are added here."),
    )),
    ("Front bearings and stops", (
        op("Fit the lower front bearings", parts(F, "* end bearing 20"),
           "Hold a 5L beam across the underside of each forward rail tip. The pivot for each front wheel will go through the outer end of its beam. "
           "The next two steps capture the beams in the stack.", context=parts(C,"longitudinal rail *"), view=LOW),
        op("Stack the upper front bearings", parts(F, "* end bearing -20", "front outboard sandwich spacer *", "crossbar -40"),
           "Fit each 1L round spacer near the outer end of its lower bearing beam. Place the matching upper 5L bearing above it, "
           "then lay the long 15L crossbar across the top. Keep all vertical holes aligned for the next step.",
           context=parts(C,"longitudinal rail *"), spread=(0,-34,0)),
        op("Pin both front bearing stacks", parts(F, "crossbox through-pin *"),
           "Fit two blue 3L pins per side. The inner pin passes through the rail tip. The outer pin passes through the round spacer. "
           "Press the stack faces together and leave the far-outboard kingpin holes free.",
           context=parts(C,"longitudinal rail *"), view=(1,-1.7,-.85)),
        op("Fit the two stop carriers", parts(F, "* stop carrier", "* stop carrier through-pin"),
           "Put one 3L carrier above each side of the crossbar. Its free stop hole points one pitch forward of the crossbar. "
           "Pass the blue carrier pin down through the rear hole of each carrier and the beams below.", view=TOP),
        op("Seat the two hard stops", parts(F, "* hard stop", "* stop carrier pin"),
           "Mount a round stop on the forward hole of each carrier. Push the 2L pin through the round stop and the carrier. "
           "Adjust the parts until both stops sit flat.", spread=(0,-28,0)),
    )),
    ("Direct-link steering", (
        op("Capture the front knuckles", parts(S,"* knuckle","* kingpin","* lower kingpin bush"),
           "Place each knuckle between its two 5L bearings with the horizontal spindle hole one pitch forward of the pivot line. "
           "Insert the 10L left and 7L right kingpins from the top. Retain each beneath the lower beam with a half bush.",
           context=parts(F,"* end bearing *","crossbar -40"), view=(1,-1.5,1.3), special="kingpins"),
        op("Space the lower crank positions", parts(S,"* crank lower spacer *"),
           "Slide two full bushes down each kingpin above the upper bearing. The paired arms will sit on top of these bushes.",
           context=parts(F,"* end bearing *","crossbar -40","* hard stop"), spread=(0,-36,0)),
        op("Fit the keyed arms", parts(S,"* keyed arm *"),
           "Slide two thin L arms onto each kingpin by their keyed holes. Point the long branches rearward and the short elbows inward. "
           "Align them as viewed from above with both front spindles straight.",
           context=parts(F,"* end bearing *","crossbar -40","* hard stop"), view=TOP, special="arms"),
        op("Retain the right arm stack", parts(S,"right upper kingpin bush","left crank upper spacer *"),
           "Press a half bush down onto the right stack. Fit two full bushes above the left arms. "
           "The left axle protrudes farther to engage the steering motor.", context=parts(F,"* end bearing *","crossbar -40"), spread=(0,-30,0)),
        op("Build the tie beam", parts(S,"tie backbone","tie extension *","tie splice *"),
           "Lay the long 15L beam across the back of the arms. Pin a 3L extension under each end using two 2L friction pins. "
           "Each short beam has one open hole beyond the long beam.", view=LOW, special="tie"),
        op("Join the tie beam to the arms", parts(S,"tie pivot left","tie pivot right"),
           "Bring the tie beam over the paired crank arms. Align the spare outer hole in each extension with the arm hole shown. "
           "Fit one smooth 2L pin per end. Sweep the linkage gently by hand before fitting the motor.", view=(1,-1.65,-1),
           note="Use smooth pins at the moving pivots. The four splice pins fitted one step earlier stay fixed."),
        op("Pin the lower motor tower", parts(S,"motor tower crossbar -60","motor tower crossbar -80","motor tower pin */-60"),
           "Stack two 5L crossbars on the left half of the 15L beam. Align the left and right ends as shown. "
           "Pin these first two layers down through the base with the two blue pins.", context=parts(F,"crossbar -40"), view=ISO),
        op("Close the upper tower", parts(S,"motor tower crossbar -100","motor tower crossbar -120","motor tower pin */-100"),
           "Stack the next two 5L bars directly above the first pair. Secure the two new layers at the two rightmost pin locations shown. "
           "Keep the left locations open for the top bridge.", context=parts(F,"crossbar -40"), view=AFT),
        op("Pin on the motor bridge", parts(S,"motor face bridge","motor tower pin */-120"),
           "Lay the 11L bridge across the tower. Its long projecting end reaches over the left kingpin. "
           "Fasten the bridge to the tower with the two blue pins near the left end of the 5L stack.",
           context=parts(F,"crossbar -40"), view=AFT),
        op("Fit and pin the 88013", parts(S,"88013 motor","motor face pin *"),
           "Hold the front wheels straight. Line up the underside of the motor with the long left kingpin, lower it onto the bridge, "
           "and seat the two short mounting pins. Leave the lead free at the top.",
           context=parts(F,"crossbar -40"), spread=(0,-42,0),
           note="With the motor unpowered, check the stop faces and move the linkage gently. Remove the motor if you need to inspect free linkage movement."),
    )),
    ("Original wheels", (
        op("Thread the front spindles", parts(S,"* spindle","* spindle inner collar","* spindle inner spacer"),
           "Pass one 7L axle across each knuckle. Put a half bush on the inner end and a full bush outside the knuckle. "
           "Check both axle ends against the drawing before fitting a rim.", context=parts(S,"* knuckle"), special="front-stack"),
        op("Mount the small wheel pairs", parts(S,"* original rim","* original tyre","* outer thrust collar"),
           "Fit each small tyre over its original rim and seat the bead all the way around. Slide the wheel up to its inner full bush. "
           "Slide the outer full bush onto the axle with enough end clearance for the wheel to spin.",
           context=parts(S,"* knuckle"), special="front-stack"),
        op("Fit both front hubcaps", parts(S,"* hubcap adapter","* original yellow hubcap"),
           "Slide a keyed 2 × 2 round brick onto each axle outside the full bush. Snap the small yellow stock cap onto those studs. "
           "Gently tug each cap and turn each wheel by hand.", context=parts(S,"* knuckle"), special="front-stack"),
        op("Mount the large wheel pairs", rear("rim","tyre","wheel cap thrust collar"),
           "Seat the large tyres on their original rims. Slide the wheels onto the long rear shafts against the inboard half bushes. "
           "Finish each outside face with a full bush against the rim shoulder.",
           context=rear("outer bearing T","wheel axle","wheel outer collar"), special="rear-wheel"),
        op("Fit both rear hubcaps", rear("rear hubcap adapter","stock rear hubcap *"),
           "Slide a keyed 2 × 2 round brick onto each rear axle and snap on the matching large yellow dish. "
           "Check that the cap is fully seated and that the wheel turns freely against its thrust stack.",
           context=rear("outer bearing T","wheel axle","wheel outer collar"), special="rear-wheel"),
    )),
    ("Controller and cable routing", (
        op("Pin the front controller blocks", parts(H,"hub right-angle dock *","controller rail anchor *"),
           "Fit a 3 × 3 block below each main rail at the forward controller station. Orient both towards the centre of the kart. "
           "Fit the vertical rail pin at each end.", context=parts(C,"longitudinal rail *","pinned middle cross tie *"), view=LOW),
        op("Add the front upright docks", parts(H,"hub vertical dock */340","hub dock lower pin *"),
           "Hold a short 2L beam vertically at each front controller block. Pin its lower hole to the angle block from the side. "
           "Leave the upper holes free for the controller.", context=parts(C,"longitudinal rail *"), view=ISO),
        op("Pin the rear controller forks", parts(H,"hub rear fork -1","hub rear fork 1","hub rear rail pin *"),
           "Fit the horizontal 3L fork on the left and the shorter 2L fork on the right. "
           "Pin their outer ends under the 9L side rails at the rear controller station.", context=parts(C,"upper side rail *","longitudinal rail *"), view=LOW),
        op("Fit the rear upright docks", parts(H,"hub vertical dock */180","hub rear integrated pin *","hub rear fork pin *"),
           "Join the inboard end of each rear fork to its upright 2L beam with the right-angle connector. "
           "Engage the horizontal built-in pin at the foot of the upright. Pin the connector vertically to the fork.",
           context=parts(C,"upper side rail *","longitudinal rail *"), view=LOW),
        op("Lower and pin the controller", parts(H,"BuWizz hub","hub pin *"),
           "Lower the BuWizz between all four upright docks. Match the case and port orientations to the drawing. "
           "Line up the controller holes with the upper dock holes and press in four short pins from the outer sides.",
           context=parts(C,"upper side rail *","longitudinal rail *"), spread=(0,-50,0)),
        op("Route the three motor leads", (),
           "With power off, route each rear PF lead to a separate PF port. Run the 88013 Powered Up lead around the outside of the left tower "
           "and back along the chassis. Leave a relaxed bend at each plug and hold slack against the stationary frame.",
           note="Use the drawing as a routing corridor. Verify the actual lengths and restraints with your hardware. Keep all leads clear of both gears, the tyres and the moving tie beam.", special="wiring"),
        op("Bench-check the rolling chassis", (),
           "Raise both rear wheels. Test the drive channels individually at low power and confirm that forward throttle drives both wheels forward. "
           "Check low-power centering and begin at approximately ±15° equivalent steering. Confirm the kart stops on a Bluetooth disconnect before a floor test.",
           note="Stop for binding, gear skipping, trapped leads or unexpected movement. Use the commissioning checklist in the package to record the checks.", special="chassis"),
    )),
    ("Seat and service access", (
        op("Install the four seat posts", parts(H,"seat half pin *","seat post *"),
           "Seat four upward-facing stud pins in the upper side rails. Add one 1 × 1 brick to each pin. "
           "Use the two holes shown on each side, leaving one open hole between the posts.",
           context=parts(C,"upper side rail *","longitudinal rail *")+parts(H,"BuWizz hub"), view=(1,-1.7,1.2)),
        op("Shim and bridge the seat posts", parts(H,"seat shim *","seat transverse studded plate"),
           "Stack two 1 × 1 plates on each post. Fit the 4 × 12 seat bridge across all four stacks. "
           "Press it down evenly, then confirm the plate lifts off for service.", context=parts(C,"upper side rail *")+parts(H,"BuWizz hub"), spread=(0,-25,0)),
        op("Fit the removable seat deck", parts(H,"left setback plate","right setback plate","removable 6x4 seat deck"),
           "Lay the longer plate to the left and the narrower one to the right as shown. "
           "Place the removable 4 × 6 seat deck across them, towards the rear, with its exposed studs facing up.",
           context=parts(H,"BuWizz hub"), view=(1,-1.7,-1),
           note="Lift Mario, the deck and the plates over the controller for button and charging access. Check access with the actual USB-C connector."),
    )),
    ("Front body and cockpit", (
        op("Pin on the nose extensions", parts(F,"nose extension *", "removable nose mount beam"),
           "Fit two forward-facing 5L extensions under the front crossbar at the shown positions. "
           "Pin their rear joints, then pin the 9L bumper beam across their forward ends.",
           context=parts(F,"crossbar -40","* end bearing *"), view=LOW),
        op("Add the nose stud carrier", parts(N,"nose stud pin *","nose lower donor layer"),
           "Insert the three half pins into the top of the bumper beam, leaving one free hole between each pair. "
           "Seat the 4 × 8 plate onto the exposed studs with the position shown.", context=parts(F,"removable nose mount beam","nose extension *"), view=TOP),
        op("Layer the blue bumper and decks", parts("hood","Blue wraparound bumper","Red bonnet deck","Red nose tip deck"),
           "Set the wide blue bumper on the nose carrier. Fit the deeper red bonnet deck towards the axle and the shallow red tip deck ahead of it. "
           "Use the top view to check the overhang and seam.", context=parts(N,"nose lower donor layer"), view=TOP),
        op("Build the bonnet shoulders", parts("hood","White curved bonnet shoulder *","Red bonnet cheek foot *"),
           "Fit the white curved shoulder slopes at the two outer positions. Put the red cheek bricks one stud inboard from the shoulders. "
           "Keep the central front deck clear for the badge support.", view=ISO),
        op("Close the bonnet and add the badge", parts("hood","Curve of red hood *","Red lift for badge","Upper red badge bed","Donor M nose emblem"),
           "Fit both red curved panels onto the cheek bricks. Stack the two centre bricks on the front deck and place the stock printed badge on top. "
           "Orient the M for a viewer standing in front of the kart.", view=ISO),
        op("Raise the decorative column post", parts(W,"Column offset jumper","Column backing *","Column perforated anchor"),
           "Put the jumper towards the right side of the bonnet deck. Stack three 1 × 1 bricks on its centre stud. "
           "Cap the post with the perforated 1 × 1 Technic brick, with the hole running left to right.",
           context=parts("hood","*"), view=AFT),
        op("Fit the decorative steering wheel", parts(W,"Decorative column anchor pin","Column keyed sleeve","One-piece steering wheel axle","Original decorative steering wheel"),
           "Pin the keyed sleeve to the transverse hole in the column post. Fit the original steering wheel to one end of the 10L axle, then slide the free "
           "end through the sleeve. Angle the assembly down towards the hood as shown, with the wheel facing the driver.", view=AFT,
           note="This separate column carries only the decorative steering wheel. Check its position at Mario dry-fit."),
    )),
    ("Side pods, fairing and exhausts", (
        op("Add the four pod saddles", parts(P,"pod saddle *"),
           "Place two studded half pins in the forward portion of each upper rail. Fit a small plate onto each stud with the plate extending outboard. "
           "Use the two matching rail holes shown on both sides.", context=parts(C,"upper side rail *","longitudinal rail *"), view=TOP),
        op("Layer the blue pod bases", pods("blue pod undertray","blue sill floor"),
           "Set one 4 × 8 blue undertray onto each pair of stud saddles. Place the second matching blue plate directly on top. "
           "Check that the long edges run fore and aft.", context=parts(P,"*"), view=ISO),
        op("Build the pod walls and stripes", pods("blue panel bottom stripe","white panel belt line","black pod inner wall","black pod rear wall"),
           "Stack a white strip onto a blue strip at the outside edge of each pod. "
           "Put the two black 2 × 4 supports towards the inner edge under the future red covers. Mirror these positions left and right.", view=(1,-1.75,1.25)),
        op("Fit the curved red pod covers", pods("red cover subframe","red curved cover","red trailing edge","red leading edge"),
           "Fit a red plate across each set of walls. Add its large red curved panel and the two small curved pieces at the outer ends. "
           "Check the small slopes face opposite ways at the front and back.", view=ISO,
           note="For service, lift the seat plates and exhaust deck before lifting a pod. Verify the tyre and cable gaps on the real kart."),
        op("Pin the motor fairing rails", parts(M,"Fairing motor pin *","Fairing top beam *","Fairing stud pin *"),
           "Use the two top motor holes straddling its lead exit. Fit the two short pins and red 3L beams extending forward. "
           "Use one upward-facing stud pin at the free end of each beam.", context=parts(S,"88013 motor"), view=AFT),
        op("Add the red motor fascia", parts(M,"Open back fairing cap","Fascia downward bracket","Steering fascia red panel"),
           "Seat the small red cap onto the two studs. Place the downward bracket on the forward edge. "
           "Press the tall red panel onto its four sideways studs. Check the lead can pass between the two rails.", context=parts(S,"88013 motor"), view=ISO),
        op("Pin the two exhaust mounts", parts(D,"*"),
           "Find the open horizontal bore of each gearbox cage shown by the marker. Fit the right-angle connectors with their free holes facing up. "
           "Fit an upward-facing stud pin into each connector.", context=rear("motor","motor rail -40","gearbox cage rail -40"), view=(1,-1.5,1.5), special="exhaust"),
        op("Bridge both exhaust platforms", parts(E,"* exhaust dock deck","Rear black engine deck"),
           "Place one small dock deck over each stud pin. Bridge them with the long black deck. "
           "The assembly should lift off both dock studs together for drivetrain access.", context=parts(D,"*"), view=AFT),
        op("Build the two exhaust stacks", parts(E,"Exhaust black outer collar *","Exhaust metallic aft barrel *"),
           "Place a black collar at each end of the deck, then fit a silver round brick onto each collar. "
           "Use the assembled view to check that both stacks line up across the kart.", view=AFT),
        op("Finish the rear engine deck", parts(E,"Exhaust yellow bezel *","Exhaust dark outlet *","Dark curved engine cover *","Engine rail silver inset"),
           "Cap each barrel with a yellow round plate and a dark round tile. Place the two dark slopes between the stacks, "
           "then fit the thin silver tile along the rail between them as shown.", view=(1,-1.7,-1)),
    )),
)


def select(placements, rules):
    return [p for section, p in placements if any(group == section and fnmatchcase(p.name, name)
                                                for group, name in rules)]
