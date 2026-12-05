"""LEGO 72037 RC V5 Milestone 3 complete integrated vehicle:
Positive-mesh Option C steering + zero-interference Stage D/E bodywork & cockpit + front-end styling variants.
"""
from collections import defaultdict
from dataclasses import replace
import math
from pathlib import Path
import numpy as np

from ldraw.cad.mounts import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, BEAM_Z_HOLE_X
from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.chassis import Chassis
from ldraw.cad.steering import (
    SteeringKinematics,
    build_steering_subassembly_parts,
    pose_steering_part,
)
from ldraw.cad.stock import KartLibrary, build_stock_reference, write_mpd


# Internal stock side-pod mounting brackets/plates/pins replaced by M3 chassis pod mounts
# Note: #240 (right) & #264 (left) 3666.dat 1x6 plates are RETAINED so our 15573 jumpers -> #242/#266 -> #240/#264
# couple BOTH intact 79-pc stock side pods directly into the main verified LEGO snap graph!
CONFLICTING_POD_INNER_IDS = {
    86, 87, 90, 94, 219, 222, 223, 224, 241, 243, 248, 265, 267, 269,
    467, 659, 660, 675, 1006, 1016,
}
# Internal grey/black stock hood hinge spine bricks (and asymmetric DBIX hinge clips / 88013 clearance slopes)
# removed from the hollow underside of the red front hood to package horizontal 88013 cleanly.
# Note: #1406, #1442, #1445, #1446 (Z=697..713, well ahead of 88013 Z<=650!) are RETAINED so the original stock
# towball hinge (#363/#369 <-> #1979/#1975 <-> #1466/#1465 <-> #1442/#1445/#1406/#1446) snaps front-hood cleanly!
CONFLICTING_HOOD_INNER_IDS = {
    750, 788, 1387, 1393, 1394, 1403, 1404, 1405, 1425, 1426, 1427, 1428, 1429,
    1430, 1431, 1433, 1434, 1435, 1436, 1437, 1438, 1439, 1440, 1441,
    1443, 1444, 1447, 1519, 1525, 1977, 1978,
}
# Stock front-axle / central-tunnel remnants previously grouped into blue-lower-bumper (z < 455 or 88013 zone)
CONFLICTING_BUMPER_INNER_IDS = CONFLICTING_HOOD_INNER_IDS | {
    117, 128, 347, 348, 349, 353, 356, 357, 359, 360, 362, 366, 367, 371, 372, 373, 374,
}

# 89678.dat (Technic Pin 1/2 with Stud): local X in [-20..0] is pin, [0..+4] is stud.
# axes(-Y, X, Z) maps local +X -> -Y (stud UP) and local -X -> +Y (pin DOWN into horizontal beam)!
PIN_STUD_UP = axes(-Y, X, Z)


def _source_id(name: str) -> int | None:
    if "(#" in name and name.endswith(")"):
        try:
            return int(name.rsplit("(#", 1)[1][:-1])
        except ValueError:
            return None
    return None


class Kart:
    """Complete integrated LEGO 72037 RC V5 Milestone 3 vehicle.

    Parameters
    ----------
    library : KartLibrary | None
        LDraw library instance.
    front_styling : str
        Localized front-end styling refinement around exposed front wheels (Section 12):
        - "alt_a": Alternative A — Sculpted central body & raised inboard white shoulders.
        - "alt_b": Alternative B — Framed open-wheel design (exposed mechanics, sculpted pod/bumper edges).
        - "hybrid": Selected M3 hybrid combining sculpted central nose/shoulders + framed open-wheel edges.
    """

    wheelbase_mm = 224.0
    front_track_mm = 184.0
    rear_track_mm = 208.0
    steer_limit_deg = 25.0

    def __init__(self, library=None, *, front_styling: str = "hybrid"):
        if front_styling not in ("alt_a", "alt_b", "hybrid"):
            raise ValueError(f"Unknown front_styling={front_styling!r}; expected 'alt_a', 'alt_b', or 'hybrid'")
        self.front_styling = front_styling
        self.lib = library or KartLibrary(Path("build/ldraw/library/ldraw"))
        _, _, _, _, _, _, self.stock_sections = build_stock_reference()
        self.chassis = Chassis(self.lib)
        self.rear_z = self.chassis.rear_z                # -80 LDU
        self.front_pivot_z = self.chassis.front_pivot_z  # 460 LDU
        self.front_wheel_z = self.chassis.front_wheel_z  # 480 LDU
        self.front_shift = self.chassis.front_shift      # (0, 20, 460)
        self.sections = defaultdict(list)
        self.movable_service_parts = set()
        self.service_modules = {}

        # Mechanically derived M3 Option C steering kinematics (positive-mesh 8T pinion + 3743 rack + 6M links)
        self.kin = SteeringKinematics()
        self.motor_origin = self.kin.motor_origin
        self.wheel_target_p = self.kin.wheel_target_p
        self.col_dir = self.kin.col_dir
        self.col_len = self.kin.col_len

        # Rigid bodywork datums (all aligned to exact LEGO 8-LDU plate / 20-LDU stud grid!)
        self.nose_shift = np.array([0.0, -20.5, 150.0])      # Intact bumper + white shoulders + red front hood
        self.pod_dx = 60.0                                   # Intact side pods cleanly outboard of rear drive cage pins!
        self.pod_dy = -20.5                                  # Exact same bottom plane (y=+42.0 -> 19.2 mm clearance!)
        self.pod_dz = 40.0                                   # Exact even-20 stud alignment with pod side rail!
        self.engine_shift = np.array([0.0, -40.5, -50.0])    # Intact full engine block + unsplit twin exhausts
        self.mario_offset = np.array([0.0, -72.5, 20.0])     # Raised 1 plate: Mario #405 at y=-58.0 (+3.2 mm clear of PF Port 0 plug & exact jumper layer!)

        self._build_mechanics()
        self._build_steering_and_column()
        self._build_front_nose_and_styling()
        self._build_side_pods()
        self._build_cockpit_and_rear_engine()
        self._build_mario()

        # Single-module tool-free service removal definitions:
        seat_bucket_names = {
            p.name for p in self.sections["cockpit"]
            if p.name.startswith("seat deck ") or "(#" in p.name
        }
        self.service_modules = {
            "mario-and-seat-deck": (
                {p.name for s in ("mario-body", "mario-head", "mario-cap") for p in self.sections[s]}
                | seat_bucket_names
            ),
            "front-hood": {p.name for p in self.sections["front-hood"]},
            "rear-engine-hatch": {p.name for p in self.sections["rear-engine"] if p.name in self.movable_service_parts},
        }

    def put(self, section, name, part, p, color=72, r=I, motion=""):
        piece = Placement(name, f"{part}.dat", color, np.asarray(p, float), r, motion)
        self.sections[section].append(piece)
        return piece

    def pin(self, section, name, p, r=AXLE_DOWN, part="61332", motion=""):
        return self.put(section, name, part, p, 0 if part == "61332" else 71, r, motion)

    def _build_mechanics(self):
        # 1. Rear drives: independent dual 3:1 cages + flush printed yellow hubcaps (P0-7 & P3-2 fixes:
        #    8L 3707 wheel axles flush at |x|=298, exact 7.5-deg X-roll matched on 4032a/44375b, zero overlap, symmetric 42924 collars!)
        for side, side_name in ((-1, "drive-left"), (1, "drive-right")):
            wheel_rot = next(p.r for p in self.chassis.sections[side_name] if "wheel axle" in p.name)
            cap_frame = wheel_rot @ axes(Y, -side * X, side * Z)
            plate_frame = wheel_rot @ axes(Y, -side * X, side * Z)
            for p in self.chassis.sections[side_name]:
                if "wheel axle" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="3707.dat", p=np.array([side * 218.5, 0.0, self.rear_z]))
                    )
                elif "wheel cap thrust collar" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="32123b.dat", p=np.array([side * 285.0, 0.0, self.rear_z]))
                    )
                elif "rear hubcap adapter" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="4032a.dat", color=71, p=np.array([side * 298.0, 0.0, self.rear_z]), r=plate_frame)
                    )
                elif p.part == "44375b.dat":
                    self.sections[side_name].append(
                        replace(p, part="e6523149_print.dat", p=np.array([side * 306.0, 0.0, self.rear_z]), r=cap_frame)
                    )
                elif side > 0 and p.part == "42924.dat" and np.allclose(p.r, I):
                    # Mirror drive-right 3L pin collar orientation symmetrically (collar at X=+150 matching drive-left X=-150)
                    self.sections[side_name].append(replace(p, r=rotation(Y, 180.0)))
                else:
                    self.sections[side_name].append(p)

        # 2. Central chassis & stacked structural bodywork support rails (Stage A — zero co-planar beam overlaps!)
        #    P0-5 fix: upgrade mid rail splice pin -1/280 to a single 3L 42924 pin (Y=[-30..+30], collar at Y=-10) locking
        #    power button guide mount (Y=-20) + upper side rail -1 (Y=0) + longitudinal rail -1 (Y=+20) without double occupancy!
        self.sections["technic-chassis"] = [
            replace(p, part="42924.dat", color=1, p=np.array([-100.0, 0.0, 280.0]))
            if p.name == "mid rail splice pin -1/280"
            else p
            for p in self.chassis.sections["technic-chassis"]
        ]

        # 2a. Outboard side-pod support trusses (32140 L-beam at z=260 pins pod side rail at z=240, keeping z=260 & 280 OPEN for 15573 jumpers!)
        for side in (-1, 1):
            # 32140.dat has 4-hole leg along +Z (0..60) with keyed axlehol4 at (0,0,0) and 2-hole bend at z=+60 (+X=0,20).
            # P0-4 fix: use 43093.dat (axle-pin w/ friction, AXLE_DOWN at Y=30) so round friction pin enters longitudinal rail (Y=20)
            # and keyed cross-axle half enters 32140's keyed cross-axle hole (Y=40)!
            r_lbeam = axes(-Z, -Y, -X) if side < 0 else axes(-Z, Y, X)
            self.put("technic-chassis", f"pod outrigger {side}/260", "32140", (side * 100.0, 40.0, 260.0), 0, r_lbeam)
            self.put("technic-chassis", f"pod outrigger inner pin {side}/260", "43093", (side * 100.0, 30.0, 260.0), 1, AXLE_DOWN)
            self.pin("technic-chassis", f"pod outrigger outer pin {side}/240", (side * 160.0, 30.0, 240.0), AXLE_DOWN)
            # Forward 5M outrigger at z=300 (|x|=80..160, 30 LDU clear of BuWizz hub |x|<=50)
            self.put("technic-chassis", f"pod outrigger {side}/300", "32316", (side * 120.0, 40.0, 300.0), 0, BEAM_X)
            self.pin("technic-chassis", f"pod outrigger inner pin {side}/300", (side * 100.0, 30.0, 300.0), AXLE_DOWN)
            self.pin("technic-chassis", f"pod outrigger outer pin {side}/300", (side * 160.0, 30.0, 300.0), AXLE_DOWN)
            self.put("technic-chassis", f"pod side rail {side}", "32524", (side * 160.0, 20.0, 280.0), 0, I)

        # 2b. Vertical lock pins tying technic-chassis lower cross ties (y=40, z=400/440) into front-frame rails
        for side in (-1, 1):
            for z in (400.0, 440.0):
                self.pin("technic-chassis", f"chassis front stack pin {side}/{int(z)}", (side * 80.0, 20.0, z), AXLE_DOWN, "42924")

        # 2c. Rear engine & valance structural bridge (strictly behind motors at z=-120/-180 & clear of engine #566/#521)
        for z in (-180.0, -120.0):
            self.put("technic-chassis", f"rear transom crossbeam {int(z)}", "41239", (0.0, -40.0, z), 0, BEAM_X)
        for side in (-1, 1):
            self.put("technic-chassis", f"rear engine upper rail {side}", "32316", (side * 120.0, -60.0, -140.0), 0, I)
            for z in (-180.0, -120.0):
                self.put("technic-chassis", f"rear bridge riser {side}/{int(z)}", "32523", (side * 140.0, -20.0, z), 0, BEAM_Y_HOLE_X)
                self.pin("technic-chassis", f"rear bridge riser pin {side}/{int(z)}", (side * 150.0, 0.0, z), I)
                r_15100 = rotation(Y, 180) if side < 0 else I
                self.put("technic-chassis", f"rear bridge angle conn {side}/{int(z)}", "15100", (side * 120.0, -20.0, z), 0, r_15100)
                self.pin("technic-chassis", f"rear bridge stack pin {side}/{int(z)}", (side * 120.0, -40.0, z), AXLE_DOWN, "42924")

        # 3. Hub & electronics: lowered BuWizz 3.0 Pro + 2-post guided positive-drive USB-C-clear power-button actuator (P0-5 & P1-1 fixes)
        for p in self.chassis.sections["hub-and-seat"]:
            if not any(k in p.name for k in ("seat", "setback", "shim")):
                self.sections["hub-and-electronics"].append(p)
        # 2-post parallel vertical-sliding left-cockpit push-bridge (operable WITHOUT removing Mario, 0 USB-C obstruction!):
        # - Stationary 32140 L-beam mount at (-40, -20, 260) (rot Y -90: X=[-109,-31], clear of BuWizz X>=-30):
        #     * Dual-pinned rigidly to left chassis rail at (-100, -20, 280) via 3L 42924 splice pin & (-100, -20, 260) via 61332 pin!
        #     * Holds TWO parallel stationary 4L 3705 vertical guide shafts at X=-80 & X=-40 (100% geometric yaw anti-rotation!).
        # - Two 32123b downward stop collars seated flush on 32140 top (Y=[-40,-30]) create a chassis-grounded hard stop at Y=-40.0.
        # - Sliding 6L thin liftarm 32063 at (-70, -51.0, 260) (X=[-129,-11], +9.7 LDU clear of USB-C X>=-1.3!, Y=[-56,-46]):
        #     * Slides freely on the two parallel guide shafts via round interior pinholes (X=-80, X=-40).
        #     * 6.0 LDU = 2.40 mm positive downward travel to chassis hard stop on stop collars (Y=-40.0).
        #     * 3.0 LDU = 1.20 mm upward clearance to positive top retention collars (Y=[-69,-59]).
        # - Plunger 32062 at (-20, -46.0, 260) (Y=[-65.5,-26.5], 0.5 LDU = 0.20 mm rest gap above BuWizz dome Y=-26.0) is keyed
        #   into 32063's right cross-axle end hole AND positively clamped top & bottom by TWO 32123b collars (Y=-61 & Y=-41)
        #   so downward thumb pressure positively drives the plunger into the BuWizz dome with zero slip!
        col_v = axes(X, -Z, Y)
        self.put("hub-and-electronics", "power button guide mount", "32140", (-40.0, -20.0, 260.0), 72, rotation(Y, -90.0))
        self.pin("hub-and-electronics", "power button mount pin 260", (-100.0, -10.0, 260.0), AXLE_DOWN)
        for gx, gtag in ((-80.0, "outer"), (-40.0, "inner")):
            self.put("hub-and-electronics", f"power button {gtag} guide shaft", "3705", (gx, -30.0, 260.0), 0, AXLE_DOWN)
            self.put("hub-and-electronics", f"power button {gtag} guide bot lock", "32123b", (gx, -5.0, 260.0), 71, col_v)
            self.put("hub-and-electronics", f"power button {gtag} stop collar", "32123b", (gx, -35.0, 260.0), 71, col_v)
            self.put("hub-and-electronics", f"power button {gtag} guide retainer", "32123b", (gx, -64.0, 260.0), 71, col_v)
        self.put("hub-and-electronics", "power button bridge bar", "32063", (-70.0, -51.0, 260.0), 72, BEAM_X)
        self.put("hub-and-electronics", "power button thumb axle", "32062", (-120.0, -56.0, 260.0), 0, AXLE_DOWN)
        self.put("hub-and-electronics", "power button thumb pad", "3713", (-120.0, -66.0, 260.0), 14, col_v)
        self.put("hub-and-electronics", "power button thumb lock collar", "32123b", (-120.0, -41.0, 260.0), 71, col_v)
        self.put("hub-and-electronics", "power button plunger axle", "32062", (-20.0, -46.0, 260.0), 4, AXLE_DOWN)
        self.put("hub-and-electronics", "power button plunger cap", "32123b", (-20.0, -61.0, 260.0), 4, col_v)
        self.put("hub-and-electronics", "power button plunger drive collar", "32123b", (-20.0, -41.0, 260.0), 4, col_v)

        # Anchored cable restraint clips pinned cleanly to unoccupied chassis holes (zero cockpit/motor overlap!)
        # - Left/right PF clips pinned horizontally inward on motor rail -40 at (side*140, -40, 140) right beside PF cable exits!
        #   In 6536.dat, pinhole is at local (0,+20,0) with axis Z:
        #   rotation(Y, 90): pinhole stays at (0,+20,0), axis Z -> +X (horizontal pin into motor rail -40 at (side*130,-40,140)!)
        #   So place 6536 at (side*120, -60, 140) -> pinhole is at (side*120, -40, 140) axis X!
        # - Left/right PF clips pinned horizontally inward on motor rail -40 at open hole z=60 (zero shared contact with z=80/140 pod pins!)
        self.pin("hub-and-electronics", "cable clip left PF pin", (-130.0, -40.0, 60.0), I)
        self.put("hub-and-electronics", "cable clip left PF", "6536", (-120.0, -60.0, 60.0), 0, rotation(Y, 90))
        self.pin("hub-and-electronics", "cable clip right PF pin", (130.0, -40.0, 60.0), I)
        self.put("hub-and-electronics", "cable clip right PF", "6536", (120.0, -60.0, 60.0), 0, rotation(Y, 90))
        # - Front PU clip pinned vertically on longitudinal rail +1 at (+100, +10, 380), body at (+100, 0, 360)
        #   (right next to steering PU cable tunnel at Z=368, freeing (+100,-10,340) for dual-pinned right fwd pedestal!)
        self.pin("hub-and-electronics", "cable clip front PU pin", (100.0, 10.0, 380.0), AXLE_DOWN)
        self.put("hub-and-electronics", "cable clip front PU", "6536", (100.0, 0.0, 360.0), 0, rotation(X, 90))

    def _build_steering_and_column(self):
        frame_parts, steering_parts, column_parts = build_steering_subassembly_parts(
            self.kin, self.front_shift
        )
        self.sections["front-frame"].extend(frame_parts)
        self.sections["front-steering"].extend(steering_parts)
        self.sections["steering-wheel-linkage"].extend(column_parts)

    def _build_front_nose_and_styling(self):
        """Build intact stock bumper, white shoulders, red front hood, and localized styling refinement (Alt A / Alt B / Hybrid)."""
        sh = self.nose_shift

        # 1. Intact unsplit stock blue-lower-bumper & white-front-shoulders rigidly bolted via front-frame lock axles (#115/#365)
        for sec_in in ("blue-lower-bumper", "white-front-shoulders"):
            for p in self.stock_sections[sec_in]:
                if _source_id(p.name) in CONFLICTING_BUMPER_INNER_IDS:
                    continue
                self.sections["front-bumper-shoulders"].append(replace(p, p=p.p + sh))

        # 2. Intact stock red-front-hood preserving exact stock bumper-to-hood registration & M emblem (single vertical-lift module!)
        p1406 = None
        for p in self.stock_sections["red-front-hood"]:
            if _source_id(p.name) in CONFLICTING_HOOD_INNER_IDS:
                continue
            moved_h = replace(p, p=p.p + sh)
            self.sections["front-hood"].append(moved_h)
            if _source_id(p.name) == 1406:
                p1406 = moved_h
        # Shortened 2x2 hinge tie plate replacing long 2x6 #1441 (which reached back into horizontal 88013):
        # Locks stock towball hinge (#1466 -> #1442/#1445) directly into #1406 & the full 107-pc red hood!
        if p1406 is not None:
            self.put(
                "front-hood",
                "front hood hinge tie plate",
                "3022",
                p1406.p + p1406.r @ np.array([0.0, 8.0, 0.0]),
                0,
                p1406.r,
            )
        self.movable_service_parts.update(p.name for p in self.sections["front-hood"])

        # 3. Localized Front-End Styling Refinements (Sections 10 & 12) — ALL >= 4 mm clear of +-29.13 deg swept wheel envelope!
        #    Remember LDraw slope origins: 15068.dat & 11477.dat have bottom at y=0 and top at y=-16.0!
        use_sculpted_center = self.front_styling in ("alt_a", "hybrid")
        use_framed_edges = self.front_styling in ("alt_b", "hybrid")

        if use_sculpted_center:
            # Continuous, 100% brick-locked red & white inner front fairings + vertical hood-to-dashboard cowl ramp!
            # Strictly inboard (|x|<=130 < 147.9) & above (y<=-78 < -50) of +-29.13 deg calibration swept tyres (>= 7 mm margin)!
            # Exact (EVEN X, ODD Z) LEGO grid locked directly onto cradle leg top bricks (6541 at |x|=60, y=-70, z=510 & 570)!
            for side in (-1, 1):
                lbl = "left" if side < 0 else "right"
                # 1. Continuous 8-stud red inner nose fairing spine (|x|=50..90, Z=[420, 580], Y=[-102, -70])
                self.put("front-bumper-shoulders", f"{lbl} nose cheek base", "3034", (side * 70.0, -78.0, 500.0), 4, rotation(Y, 90))
                self.put("front-bumper-shoulders", f"{lbl} nose cheek wall", "3008", (side * 60.0, -102.0, 500.0), 4, rotation(Y, 90))
                self.put("front-bumper-shoulders", f"{lbl} nose cheek bow aft", "93273", (side * 80.0, -78.0, 460.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} nose cheek bow fwd", "93273", (side * 80.0, -78.0, 540.0), 4, I)
                # 2. Continuous unbroken white sculpted shoulder wing (|x|=50..130, Z=[420, 540], Y=[-126, -102])
                self.put("front-bumper-shoulders", f"{lbl} raised shoulder deck", "3032", (side * 90.0, -110.0, 480.0), 15, rotation(Y, 90))
                for z_sh, s_lbl in ((440.0, "aft"), (480.0, "mid"), (520.0, "fwd")):
                    self.put(
                        "front-bumper-shoulders",
                        f"{lbl} raised shoulder bow {s_lbl}",
                        "15068",
                        (side * 110.0, -110.0, z_sh),
                        15,
                        rotation(Y, -90 * side),
                    )
                # Forward white-to-red shoulder nose taper under hood (Z=[540, 580], Y=[-118, -102], strictly below hood Y_max=-118.1!)
                self.put("front-bumper-shoulders", f"{lbl} shoulder nose taper", "11477", (side * 60.0, -102.0, 560.0), 15, rotation(Y, 180))
                # 3. Continuous vertical red cowl side wall & flush shoulder fillet tying white shoulders UP into dashboard (Z=[420, 500])
                self.put("front-bumper-shoulders", f"{lbl} upper cowl wall", "3010", (side * 60.0, -134.0, 460.0), 4, rotation(Y, 90))
                self.put("front-bumper-shoulders", f"{lbl} shoulder inner red fillet", "93273", (side * 80.0, -110.0, 460.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} shoulder fwd red fillet", "11477", (side * 80.0, -110.0, 520.0), 4, rotation(Y, 180))
                self.put("front-bumper-shoulders", f"{lbl} shoulder fwd inner red slope", "11477", (side * 60.0, -110.0, 520.0), 4, rotation(Y, 180))
                # 4. Interlocked upper red cowl ramp bridging dashboard (Z=460) seamlessly to red hood trailing edge (Z=516)
                self.put("front-bumper-shoulders", f"{lbl} cowl bridge side plate", "3022", (side * 50.0, -142.0, 480.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} cowl bridge tie plate", "3021", (side * 40.0, -150.0, 480.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} cowl bridge bow inner", "15068", (side * 30.0, -150.0, 480.0), 4, rotation(Y, 180))
                self.put("front-bumper-shoulders", f"{lbl} cowl bridge bow outer", "11477", (side * 60.0, -150.0, 480.0), 4, rotation(Y, 180))

            # Center interlocked cowl bridge closing the hood-to-dashboard gap on exact even-X grid
            self.put("front-bumper-shoulders", "cowl bridge center plate", "3021", (0.0, -142.0, 480.0), 4, I)
            self.put("front-bumper-shoulders", "cowl bridge center tie", "3023", (0.0, -150.0, 480.0), 4, rotation(Y, 90))
            self.put("front-bumper-shoulders", "cowl bridge center bow", "11477", (0.0, -150.0, 480.0), 4, rotation(Y, 180))

        if use_framed_edges:
            # Deliberate recessed dark-grey mechanical suspension accents dual-locked at BOTH X=+-60 & X=+-80 (P1-4 fix:
            # zero single-pin cantilever! Replaces front crossbox lock pin +-1 with a 5L 32073 through-axle + top/bot
            # 32123b collars tying crossbar 0, front longitudinal rail, crossbar -40, AND susp frame accent beam together!)
            col_v = axes(X, -Z, Y)
            self.sections["front-frame"] = [
                p for p in self.sections["front-frame"] if not p.name.startswith("front crossbox lock pin ")
            ]
            for side in (-1, 1):
                lbl = "left" if side < 0 else "right"
                self.pin("front-frame", f"{lbl} susp frame accent pin", (side * 60.0, -30.0, 460.0), AXLE_DOWN, "61332")
                self.put("front-frame", f"{lbl} susp frame accent beam", "32523", (side * 80.0, -40.0, 460.0), 72, BEAM_X)
                self.put("front-frame", f"front crossbox lock axle {side}", "32073", (side * 80.0, -10.0, 460.0), 0, AXLE_DOWN)
                self.put("front-frame", f"front crossbox lock top collar {side}", "32123b", (side * 80.0, -55.0, 460.0), 71, col_v)
                self.put("front-frame", f"front crossbox lock bot collar {side}", "32123b", (side * 80.0, 35.0, 460.0), 71, col_v)
                self.put("front-frame", f"{lbl} susp frame accent collar axle", "32062", (side * 100.0, -50.0, 460.0), 0, AXLE_DOWN)
                self.put("front-frame", f"{lbl} susp frame accent collar", "3713", (side * 100.0, -60.0, 460.0), 72, col_v)

    def _build_side_pods(self):
        """Mount intact original left & right side pods onto Stage A pod side rails with 100% legal LEGO connections."""
        for side, sec_in, sec_out in ((-1, "left-side-pod", "left-pod"), (1, "right-side-pod", "right-pod")):
            lbl = "left" if side < 0 else "right"
            shift = np.array([side * self.pod_dx, self.pod_dy, self.pod_dz])
            for p in self.stock_sections[sec_in]:
                if _source_id(p.name) in CONFLICTING_POD_INNER_IDS:
                    continue
                self.sections[sec_out].append(replace(p, p=p.p + shift))

            # Rigid Technic-to-System pod mounting bridge with EXACT 0.000 mm LEGO stud snap parity!
            # Stock side-pod underside plates (#266 at |x|=170, #272 at |x|=150, bottom y=+2.0) lie on odd 10-LDU X;
            # pod side rail (|x|=160, top y=+10.0) lies on even 20-LDU X. Two 15573 1x2 jumper plates seated on
            # 89678 stud-pins at z=260 & z=280 bridge that exact 10-LDU half-stud offset cleanly into #266 and #272!
            for z_p in (260.0, 280.0):
                self.put(sec_out, f"{lbl} pod rail stud pin {int(z_p)}", "89678", (side * 160.0, 10.0, z_p), 72, PIN_STUD_UP)
            self.put(sec_out, f"{lbl} pod mount jumper aft", "15573", (side * 170.0, 2.0, 260.0), 0, I)
            self.put(sec_out, f"{lbl} pod mount jumper fwd", "15573", (side * 150.0, 2.0, 280.0), 0, I)

            # Full-width sculpted red-white-blue REAR side-pod extension (z=70..150, |x|=180..260, y=-70..+10):
            # Closes the exposed grey BuWizz motor cage gap between stock side pods (z=150) & rear wheels (z<=6)!
            # Mounted via 6541 Technic bricks (X-bore at y=-40, top stud at y=-50.0) pinned into gearbox cage rail -40 at z=80 & 140!
            for z_ext in (80.0, 140.0):
                self.pin(sec_out, f"{lbl} pod rear pin {int(z_ext)}", (side * 170.0, -40.0, z_ext), I)
                self.put(sec_out, f"{lbl} pod rear mount brick {int(z_ext)}", "6541", (side * 180.0, -50.0, z_ext), 0, rotation(Y, 90))
            # Red curved top deck (4x4 3031 at z=110 -> exact z=70..150, flush behind stock pod z>=150 and ahead of web 60!)
            self.put(sec_out, f"{lbl} pod rear red deck", "3031", (side * 210.0, -58.0, 110.0), 4, I)
            for z_b in (90.0, 130.0):
                self.put(sec_out, f"{lbl} pod rear red bow outer {int(z_b)}", "15068", (side * 230.0, -58.0, z_b), 4, rotation(Y, -90 * side))
                self.put(sec_out, f"{lbl} pod rear red bow inner {int(z_b)}", "15068", (side * 190.0, -58.0, z_b), 4, rotation(Y, 90 * side))
            # White mid-belt & blue lower side-pod skirt hanging cleanly outboard of gearbox cage (P1-5 fix: 1x4 3010 white
            # belt at |x|=220 clears 15068 side bows at |x|=230..270 with 0.000 mm overlap!)
            self.put(sec_out, f"{lbl} pod rear white belt", "3010", (side * 220.0, -50.0, 110.0), 15, rotation(Y, 90))
            self.put(sec_out, f"{lbl} pod rear blue skirt", "3001", (side * 230.0, -26.0, 110.0), 1, rotation(Y, 90))
            self.put(sec_out, f"{lbl} pod rear blue lower plate", "3020", (side * 230.0, -2.0, 110.0), 1, rotation(Y, 90))
            for z_s in (90.0, 130.0):
                self.put(sec_out, f"{lbl} pod rear white side bow {int(z_s)}", "15068", (side * 250.0, -26.0, z_s), 15, rotation(Y, -90 * side))

            # Forward sculpted side-pod leading contour (z=310..350 -> >= 8 mm clear of +-29.13 deg swept wheel z_min=370.1!)
            if self.front_styling in ("alt_b", "hybrid"):
                # Natural full-height sculpted side-pod leading nose matching stock pod cross-section (blue lower chin
                # y=+2..+34, white belt y=-38..-22, red top crown y=-54..-38; strictly inboard of #989/#1017 |x|>=250!)
                for z_f in (320.0, 340.0):
                    self.put(sec_out, f"{lbl} pod fwd pin {int(z_f)}", "89678", (side * 160.0, 10.0, z_f), 72, PIN_STUD_UP)
                # Blue lower sill base (2x6 3795 -> |x|=130..250, z=310..350, y=+2..+10) + tapered blue lower chin (y=+10..+34)!
                # P1-5 fix: 2x3 3002 blue riser at |x|=180 (|x|=150..210) clears 15068 outer bow (|x|=210..250) with 0.000 mm overlap!
                self.put(sec_out, f"{lbl} pod fwd blue base", "3795", (side * 190.0, 2.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd blue chin", "3001", (side * 210.0, 10.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd blue riser", "3002", (side * 180.0, -22.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd blue bow outer", "15068", (side * 230.0, 2.0, 330.0), 1, rotation(Y, 180))
                # Raised white mid-belt & full-height sculpted red upper nose fairing seamlessly meeting stock pod!
                self.put(sec_out, f"{lbl} pod fwd white belt", "3020", (side * 200.0, -30.0, 330.0), 15, I)
                self.put(sec_out, f"{lbl} pod fwd white upper", "3021", (side * 190.0, -38.0, 330.0), 15, I)
                self.put(sec_out, f"{lbl} pod fwd white bow outer", "11477", (side * 230.0, -30.0, 330.0), 15, rotation(Y, 180))
                self.put(sec_out, f"{lbl} pod fwd red cap outer", "15068", (side * 200.0, -38.0, 330.0), 4, rotation(Y, 180))
                self.put(sec_out, f"{lbl} pod fwd red cap inner", "11477", (side * 170.0, -38.0, 330.0), 4, rotation(Y, 180))
            else:
                # Alternative A: compact clean rounded pod nose cap (z=310..350)
                self.put(sec_out, f"{lbl} pod fwd pin 320", "89678", (side * 160.0, 10.0, 320.0), 72, PIN_STUD_UP)
                self.put(sec_out, f"{lbl} pod fwd compact plate", "3022", (side * 170.0, 2.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd compact bow", "15068", (side * 170.0, 2.0, 330.0), 4, rotation(Y, 180))

    def _build_cockpit_and_rear_engine(self):
        # =====================================================================
        # 1. COMPLETE INTEGRATED COCKPIT (ZERO overlaps, 100% connected, looks complete WITHOUT Mario!)
        # =====================================================================
        # A. Unified Removable Seat Module (mario-and-seat-deck, raised 1 plate -> +3.20 mm clear of PF Port 0 plug!):
        for p in self.stock_sections["cockpit-and-seat"]:
            self.sections["cockpit"].append(replace(p, p=p.p + self.mario_offset))
        # Restore original donor 72037 positive clip-and-bar backrest retention (#101/#102 44861 open C-clips on seat pan
        # clipping positively onto #1066 48336 handle bar mounted to tilted backrest #1061/#1065 -> ZERO floating backrest!)
        for p in self.stock_sections["original-structural-chassis"]:
            if _source_id(p.name) in (101, 102, 1066):
                self.sections["cockpit"].append(replace(p, p=p.p + self.mario_offset))

        # Monolithic 6x8 seat deck pan (3036.dat, X=[-80..+80], Z=[130..250], Y=[-58..-50]):
        # - Eliminates separate floating seat deck front lip (P0-6 fix)
        # - Bottom Y=-50.0 clears BuWizz PF Port 0 plug (top Y=-42.0) by +8.0 LDU = +3.20 mm (P1-3 fix) & drive motors (Y>=-49)
        # - Snaps cleanly onto 4 on-grid 15573 jumper plates at (|x|=70, Z=200/220) (P0-6 fix: Mario+seat in main snap graph!)
        # - Coupled rigidly rearward through open center tunnel (X=[-20..+20], Z=[90..170]) via spine tie & riser into #101/#102!
        self.put("cockpit", "seat deck main pan", "3036", (0.0, -58.0, 190.0), 0, I)
        self.put("cockpit", "seat deck spine tie", "3020", (0.0, -50.0, 130.0), 0, rotation(Y, 90))
        self.put("cockpit", "seat deck spine riser", "3022", (0.0, -58.0, 110.0), 0, I)
        self.put("cockpit", "seat deck front tile L", "3069b", (-40.0, -66.0, 240.0), 0, I)
        self.put("cockpit", "seat deck front tile R", "3069b", (40.0, -66.0, 240.0), 0, I)
        # Tie main pan (|x|=60..80, y=-58) strictly outside Mario #405 (|x|<=60) out under stock white bolsters #1007/#1011!
        for side in (-1, 1):
            self.put("cockpit", f"seat deck bolster bridge {side}", "3021", (side * 90.0, -66.0, 180.0), 0, I)
            self.put("cockpit", f"seat deck bolster pad {side}", "3022", (side * 100.0, -74.0, 180.0), 0, I)

        # B. Fixed Chassis Seat Pedestals (dual-pinned + exact 15573 half-stud jumpers), Footwell Floor, Racing Pedals, & Coaming Walls
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # Dual-pinned seat-deck support pedestal at z=200 & z=220 (P1-4 & P0-6 fix: non-rotating + 4-point on-grid jumper snap!)
            for z_sp in (200.0, 220.0):
                self.put("cockpit", f"{lbl} seat pedestal pin {int(z_sp)}", "89678", (side * 100.0, -10.0, z_sp), 72, PIN_STUD_UP)
            self.put("cockpit", f"{lbl} seat pedestal brick", "3004", (side * 100.0, -34.0, 210.0), 0, rotation(Y, 90))
            self.put("cockpit", f"{lbl} seat pedestal plate", "3022", (side * 90.0, -42.0, 210.0), 0, I)
            for z_jp in (200.0, 220.0):
                # 15573 jumper centered at |x|=70: underside sockets at |x|=60 & 80 snap onto seat pedestal plate (|x|=80),
                # single top stud at |x|=70 snaps directly on-grid into monolithic 3036 seat deck main pan (|x|=70)!
                self.put("cockpit", f"{lbl} seat mount jumper {int(z_jp)}", "15573", (side * 70.0, -50.0, z_jp), 0, I)

            # Dual-pinned forward cockpit coaming & footwell pedestal at z=300 & z=340 (P1-4 fix: zero single-pin cantilever!)
            for z_fp in (300.0, 340.0):
                self.put("cockpit", f"{lbl} fwd pedestal pin {int(z_fp)}", "89678", (side * 100.0, -10.0, z_fp), 72, PIN_STUD_UP)
                self.put("cockpit", f"{lbl} fwd pedestal brick {int(z_fp)}", "3005", (side * 100.0, -34.0, z_fp), 0, I)
            # Continuous dark-grey footwell sill ledge (1x4 plate 3710, |x|=90..110, z=290..370, y=-42..-34)
            self.put("cockpit", f"{lbl} footwell ledge plate", "3710", (side * 100.0, -42.0, 330.0), 72, rotation(Y, 90))
            # Footwell racing pedal deck (2x3 plate 3021 at y=-50..-42, |x|=50..110, z=350..390) snapped onto ledge at z=350..370!
            self.put("cockpit", f"{lbl} pedal floor plate", "3021", (side * 80.0, -50.0, 370.0), 72, I)
            # Cheese-slope racing pedal on exact stud z=360.0 (P0-6 fix: previously off-grid at z=370.0!)
            self.put("cockpit", f"{lbl} pedal slope", "54200", (side * 60.0, -50.0, 360.0), 71, rotation(Y, 180))

            # Clean non-overlapping inner cockpit coaming wall (|x|=90..130, z=290..350) tied to ledge!
            # Left side leaves z=240..280 completely OPEN for yellow power-button thumb pad at (-120,-66,260)!
            self.put("cockpit", f"{lbl} coaming tie plate", "3021", (side * 110.0, -50.0, 320.0), 0, rotation(Y, 90))
            self.put("cockpit", f"{lbl} coaming fwd bow", "15068", (side * 110.0, -50.0, 330.0), 0, rotation(Y, -90 * side))
            self.put("cockpit", f"{lbl} coaming aft tile", "3069b", (side * 110.0, -58.0, 300.0), 0, I)
            if side > 0:
                # Dual-pinned right mid coaming (z=240 & z=260; 2x3 3021 plate Z=[230..290] clears right seat pedestal Z<=230!)
                for z_rc in (240.0, 260.0):
                    self.put("cockpit", f"right coaming mid pin {int(z_rc)}", "89678", (100.0, -10.0, z_rc), 72, PIN_STUD_UP)
                self.put("cockpit", "right coaming mid brick", "3004", (100.0, -34.0, 250.0), 0, rotation(Y, 90))
                self.put("cockpit", "right coaming mid plate", "3021", (110.0, -42.0, 260.0), 0, rotation(Y, 90))
                self.put("cockpit", "right coaming mid bow", "15068", (110.0, -42.0, 260.0), 0, rotation(Y, -90))

        # C. Integrated Black Dashboard Binnacle & Instrument Bezel (z=420..460, y=-166..-134, 100% forward of Mario's boots!)
        #    Rests solidly onto red upper cowl walls (|x|=60, top y=-134) & frames the 45-deg decorative column cleanly!
        #    P0-6 fix: 2x3 3021 left/right dash brow lock at |x|=60 (|x|=30..90) clears center riser (X=-30..+30) cleanly!
        self.put("cockpit", "cockpit dash center plate", "3021", (0.0, -142.0, 440.0), 0, I)
        self.put("cockpit", "cockpit dash center riser", "3021", (0.0, -150.0, 440.0), 0, I)
        self.put("cockpit", "cockpit dash center binnacle", "11477", (0.0, -150.0, 440.0), 0, I)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            self.put("cockpit", f"{lbl} dash wing plate", "3020", (side * 70.0, -142.0, 440.0), 0, I)
            self.put("cockpit", f"{lbl} dash brow lock", "3021", (side * 60.0, -150.0, 440.0), 0, I)
            self.put("cockpit", f"{lbl} dash gauge tile", "3070b", (side * 40.0, -158.0, 430.0), 71, I)
            self.put("cockpit", f"{lbl} dash gauge hood", "54200", (side * 40.0, -150.0, 450.0), 0, I)
            # Curved brow (|x|=50..90, bottom=-150) & outer cheek (|x|=90..110, bottom=-142, oriented along Z via I -> zero overlap!)
            self.put("cockpit", f"{lbl} dash brow bow", "15068", (side * 70.0, -150.0, 440.0), 0, rotation(Y, -90 * side))
            self.put("cockpit", f"{lbl} dash outer slope", "11477", (side * 100.0, -142.0, 440.0), 0, I)

        # =====================================================================
        # 2. INTACT FULL REAR ENGINE BLOCK, REAR VALANCE & CONNECTED UNSPLIT EXHAUSTS
        # =====================================================================
        eng_sh = self.engine_shift
        for p in self.stock_sections["engine-housing"]:
            moved = replace(p, p=p.p + eng_sh)
            self.sections["rear-engine"].append(moved)
            sid = _source_id(moved.name)
            if moved.p[1] <= -140.0 and sid not in (921, 925):
                self.movable_service_parts.add(moved.name)

        # Rigid Technic-to-System mounting of engine-housing onto Stage A rear transom crossbeam -120 (y=-40, top y=-50.0)!
        # Engine #482/#610 (99780.dat) bottom sits at exact y=-58.0, |x|=20..60 -> strictly inboard of #628/#657 (|x|>=70)!
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            self.put("rear-engine", f"{lbl} engine mount pin 40", "89678", (side * 40.0, -50.0, -120.0), 72, PIN_STUD_UP)
        self.put("rear-engine", "engine center mount plate", "3795", (0.0, -58.0, -120.0), 0, I)

        # Grounded black rear engine side shrouds & red brake accents seated solidly on rear engine upper rail +-1 (|x|=120, y=-60, top=-70)
        # (Replaces the long unsupported cantilevered motor-deck overhang with a clean, grounded rear fairing!)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            for z_sh in (-160.0, -100.0):
                self.put("rear-engine", f"{lbl} rear shroud pin {int(abs(z_sh))}", "89678", (side * 120.0, -70.0, z_sh), 72, PIN_STUD_UP)
            self.put("rear-engine", f"{lbl} rear shroud plate", "3020", (side * 130.0, -78.0, -130.0), 0, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} rear shroud bow aft", "15068", (side * 130.0, -78.0, -130.0), 0, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} rear shroud fwd plate", "3022", (side * 130.0, -86.0, -90.0), 0, I)
            self.put("rear-engine", f"{lbl} rear shroud bow fwd", "15068", (side * 130.0, -86.0, -90.0), 0, rotation(Y, -90 * side))
            # Red rear brake accent seated cleanly on rear shroud plate rear studs (z=-170..-150, bottom=-78!)
            self.put("rear-engine", f"{lbl} rear brake accent", "11477", (side * 130.0, -78.0, -160.0), 4, rotation(Y, -90 * side))

        # Anchored substantial full-width blue & white curved rear bumper valance on rear transom crossbeam -180 (z=-190..-170)!
        # Exact EVEN-X stud grid matching all 6 89678 pins (x = -100, -60, -20, +20, +60, +100) with ZERO gaps across X=[-110..+110]!
        for x_v in (-100.0, -60.0, -20.0, 20.0, 60.0, 100.0):
            self.put("rear-engine", f"rear valance pin {int(x_v)}", "89678", (x_v, -50.0, -180.0), 72, PIN_STUD_UP)
        self.put("rear-engine", "rear valance white bar center", "3623", (0.0, -58.0, -180.0), 15, I)
        self.put("rear-engine", "rear valance white tile center", "63864", (0.0, -66.0, -180.0), 15, I)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # Continuous flush white-to-blue rear valance spanning X=[-110..+110] (strictly inboard of rear upper rail |x|<111!)
            self.put("rear-engine", f"{lbl} rear valance white mid", "3023", (side * 50.0, -58.0, -180.0), 15, I)
            self.put("rear-engine", f"{lbl} rear valance white trim", "11477", (side * 50.0, -58.0, -180.0), 15, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} rear valance blue wing", "3023", (side * 90.0, -58.0, -180.0), 1, I)
            self.put("rear-engine", f"{lbl} rear valance blue corner", "11477", (side * 90.0, -58.0, -180.0), 1, rotation(Y, -90 * side))

        # 3. Intact UNSPLIT original twin exhaust assemblies shifted rigidly with engine-housing!
        #    P1-5 fix: reposition stray displaced donor #879 (32016.dat, colliding on left exhaust #878 in raw DBIX)
        #    directly to the exact symmetric right-side mirror of #881 (X=+30.0, Y=-125.30 clearing #579 by +0.01 LDU),
        #    eliminating both the stray left-exhaust CAD defect and the extra duplicate purchased 32016.dat!
        p881 = None
        p879 = None
        for p in self.stock_sections["exhaust-assemblies"]:
            sid = _source_id(p.name)
            moved = replace(p, p=p.p + eng_sh)
            if sid == 879:
                p879 = moved
                continue
            self.sections["exhaust-assemblies"].append(moved)
            if sid == 881:
                p881 = moved
        if p881 is not None and p879 is not None:
            m_x = np.diag([-1.0, 1.0, 1.0])
            r_mir = m_x @ p881.r @ np.diag([-1.0, 1.0, 1.0])
            self.sections["exhaust-assemblies"].append(
                replace(
                    p879,
                    p=np.array([-p881.p[0] + 0.45, p881.p[1] + 0.15, p881.p[2] + 0.40]),
                    r=r_mir,
                )
            )

    def _build_mario(self):
        for stock_sec in ("mario-body", "mario-head", "mario-cap"):
            for p in self.stock_sections[stock_sec]:
                self.sections[stock_sec].append(replace(p, p=p.p + self.mario_offset))

    def steering_wheel_angle_deg(self, equivalent_steer_deg: float) -> float:
        """Decorative steering column is fixed/independent of powered steering in M3 (Section 3)."""
        return 0.0

    def flat(self, angle=0.0, wheel_spin=0.0, *, motor_deg: float | None = None, include_mario=True, include_body=True):
        """Return posed LDraw placement list derived from actual 88013 motor kinematics (or equivalent steering angle)."""
        m_deg = float(motor_deg) if motor_deg is not None else self.kin.motor_deg_for_equivalent(float(angle))
        st = self.kin.solve_motor(m_deg)

        body_secs = {"front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies"}
        mario_secs = {"mario-body", "mario-head", "mario-cap"}
        steering_secs = {"front-steering", "steering-wheel-linkage"}

        out = []
        for sec, plist in self.sections.items():
            if not include_mario and sec in mario_secs:
                continue
            if not include_body and sec in body_secs:
                continue
            for p in plist:
                if sec in steering_secs and p.motion:
                    out.append(pose_steering_part(p, st, self.kin, wheel_spin))
                elif sec in ("drive-left", "drive-right") and wheel_spin and any(
                    k in p.name for k in ("wheel axle", "driven gear", "rim", "tyre", "hubcap", "adapter", "thrust", "wheel inner collar", "wheel outer collar")
                ):
                    c = np.array([p.p[0], 0.0, self.rear_z])
                    rs = rotation(X, wheel_spin)
                    out.append(replace(p, p=c + rs @ (p.p - c), r=rs @ p.r))
                else:
                    out.append(p)
        return out

    def export(self, out_dir: Path, filename: str = "72037-kart.mpd", title: str = "LEGO 72037 RC V5 Milestone 3 Integrated Vehicle"):
        out_dir.mkdir(parents=True, exist_ok=True)
        sub_dir = out_dir / "subassemblies"
        sub_dir.mkdir(parents=True, exist_ok=True)
        write_mpd(out_dir / filename, title, self.sections)
        for name, plist in self.sections.items():
            lines = [f"0 {name} ({len(plist)} pcs)", f"0 Name: {name}.ldr"] + [p.line() for p in plist]
            (sub_dir / f"{name}.ldr").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    kart = Kart()
    st_r = kart.kin.solve_motor(kart.kin.motor_op_right_deg)
    print(f"Kart V5 M3 ({kart.front_styling}): {len(kart.flat())} placements | motor@+25eq={st_r.motor_deg:.2f} deg | L/R=({st_r.left_wheel_deg:.2f},{st_r.right_wheel_deg:.2f})")
