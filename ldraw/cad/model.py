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
CONFLICTING_POD_INNER_IDS = {
    86, 87, 90, 94, 219, 222, 223, 224, 240, 241, 243, 248, 264, 265, 267, 269,
    467, 659, 660, 675, 1006, 1016,
}
# Internal grey/black stock hood hinge spine bricks (and asymmetric DBIX hinge clips / 88013 clearance slopes)
# removed from the hollow underside of the red front hood to package horizontal 88013 cleanly.
CONFLICTING_HOOD_INNER_IDS = {
    750, 788, 1387, 1393, 1394, 1403, 1404, 1405, 1406, 1425, 1426, 1427, 1428, 1429,
    1430, 1431, 1433, 1434, 1435, 1436, 1437, 1438, 1439, 1440, 1441, 1442, 1443, 1444,
    1445, 1446, 1447, 1519, 1525, 1977, 1978,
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
        self.mario_offset = np.array([0.0, -64.5, 20.0])     # Mario bottom plate #405 sits at exact y=-50.0!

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
        # 1. Rear drives: independent dual 3:1 cages + flush printed yellow hubcaps (Stage B verified, 0 clashes)
        for side, side_name in ((-1, "drive-left"), (1, "drive-right")):
            cap_frame = axes(Y, -side * X, side * Z)
            plate_frame = axes(Y, -side * X, side * Z)
            for p in self.chassis.sections[side_name]:
                if "wheel axle" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="3737.dat", p=np.array([side * 200.0, 0.0, self.rear_z]))
                    )
                elif "wheel cap thrust collar" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="32123b.dat", p=np.array([side * 285.0, 0.0, self.rear_z]))
                    )
                elif "rear hubcap adapter" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="4032a.dat", color=71, p=np.array([side * 294.0, 0.0, self.rear_z]), r=plate_frame)
                    )
                elif p.part == "44375b.dat":
                    self.sections[side_name].append(
                        replace(p, part="e6523149_print.dat", p=np.array([side * 302.0, 0.0, self.rear_z]), r=cap_frame)
                    )
                else:
                    self.sections[side_name].append(p)

        # 2. Central chassis & stacked structural bodywork support rails (Stage A — zero co-planar beam overlaps!)
        self.sections["technic-chassis"] = list(self.chassis.sections["technic-chassis"])

        # 2a. Outboard side-pod support trusses (4-corner pinned box frames at z=260..300 reaching |x|=160)
        for side in (-1, 1):
            for z in (260.0, 300.0):
                # 5M 32316 centered at |x|=120 spans |x|=80..160 (30 LDU clear of BuWizz hub |x|<=50!)
                self.put("technic-chassis", f"pod outrigger {side}/{int(z)}", "32316", (side * 120.0, 40.0, z), 0, BEAM_X)
                self.pin("technic-chassis", f"pod outrigger inner pin {side}/{int(z)}", (side * 100.0, 30.0, z), AXLE_DOWN)
                self.pin("technic-chassis", f"pod outrigger outer pin {side}/{int(z)}", (side * 160.0, 30.0, z), AXLE_DOWN)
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

        # 3. Hub & electronics: lowered BuWizz 3.0 Pro + guided vertical-sliding power-button actuator
        for p in self.chassis.sections["hub-and-seat"]:
            if not any(k in p.name for k in ("seat", "setback", "shim")):
                self.sections["hub-and-electronics"].append(p)
        # Guided vertical-sliding left-side power-button actuator (operable WITHOUT removing Mario, 0 collisions):
        self.put("hub-and-electronics", "power button guide mount", "32523", (-100.0, -20.0, 260.0), 72, I)
        self.pin("hub-and-electronics", "power button mount pin 240", (-100.0, -10.0, 240.0), AXLE_DOWN)
        self.pin("hub-and-electronics", "power button mount pin 280", (-100.0, -10.0, 280.0), AXLE_DOWN)
        self.put("hub-and-electronics", "power button guide shaft", "4519", (-100.0, -30.0, 260.0), 71, AXLE_DOWN)
        self.put("hub-and-electronics", "power button bridge bar", "32524", (-60.0, -40.0, 260.0), 72, BEAM_X)
        self.put("hub-and-electronics", "power button guide retainer", "32123b", (-100.0, -55.0, 260.0), 71, axes(X, -Z, Y))
        self.put("hub-and-electronics", "power button thumb axle", "32062", (-120.0, -50.0, 260.0), 0, AXLE_DOWN)
        self.put("hub-and-electronics", "power button thumb pad", "3713", (-120.0, -60.0, 260.0), 14, axes(X, -Z, Y))
        self.put("hub-and-electronics", "power button plunger axle", "32062", (-20.0, -47.0, 260.0), 4, AXLE_DOWN)
        self.put("hub-and-electronics", "power button plunger cap", "32123b", (-20.0, -55.0, 260.0), 4, axes(X, -Z, Y))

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
        # - Front PU clip pinned vertically on upper side rail +1 at (+100, -10, 340), body at (+100, -20, 320)
        self.pin("hub-and-electronics", "cable clip front PU pin", (100.0, -10.0, 340.0), AXLE_DOWN)
        self.put("hub-and-electronics", "cable clip front PU", "6536", (100.0, -20.0, 320.0), 0, rotation(X, 90))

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
        for p in self.stock_sections["red-front-hood"]:
            if _source_id(p.name) in CONFLICTING_HOOD_INNER_IDS:
                continue
            self.sections["front-hood"].append(replace(p, p=p.p + sh))
        self.movable_service_parts.update(p.name for p in self.sections["front-hood"])

        # 3. Localized Front-End Styling Refinements (Sections 10 & 12) — ALL >= 4 mm clear of +-29.13 deg swept wheel envelope!
        #    Remember LDraw slope origins: 15068.dat & 11477.dat have bottom at y=0 and top at y=-16.0!
        use_sculpted_center = self.front_styling in ("alt_a", "hybrid")
        use_framed_edges = self.front_styling in ("alt_b", "hybrid")

        if use_sculpted_center:
            # Alternative A & Hybrid: Sculpted red central body cheeks enclosing 88013 sides,
            # tall raised inboard white shoulder cowls, and continuous stepped red hood-to-dashboard cowl!
            # Anchored directly onto cradle leg top bricks (6541 at x=+-60, top y=-70.0, z=510 & 570)!
            for side in (-1, 1):
                lbl = "left" if side < 0 else "right"
                # Red inner cheek carrier (2x4 plate at x=+-70, z=500..580, y=-78..-70) snapped onto 6541 bricks (z=510/570)
                self.put("front-bumper-shoulders", f"{lbl} nose cheek base", "3020", (side * 70.0, -78.0, 540.0), 4, rotation(Y, 90))
                # Red cheek wall (1x4 brick at x=+-60, z=500..580, y=-102..-78) + outer curved red cheek slopes (|x|=70..90, bottom=-78)
                self.put("front-bumper-shoulders", f"{lbl} nose cheek wall", "3010", (side * 60.0, -102.0, 540.0), 4, rotation(Y, 90))
                self.put("front-bumper-shoulders", f"{lbl} nose cheek slope fwd", "11477", (side * 80.0, -78.0, 560.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} nose cheek slope aft", "11477", (side * 80.0, -78.0, 520.0), 4, rotation(Y, 180))
                # Raised sculpted white inboard shoulder fairing (z=480..520, |x|=60..130, y=-126..-102)
                # Strictly above (y<=-102 << -50) & inboard (|x|<=130 << 158) of swept front wheels!
                self.put("front-bumper-shoulders", f"{lbl} raised shoulder carrier", "3020", (side * 90.0, -110.0, 500.0), 15, I)
                self.put("front-bumper-shoulders", f"{lbl} raised shoulder bow outer", "15068", (side * 110.0, -110.0, 500.0), 15, rotation(Y, -90 * side))
                self.put("front-bumper-shoulders", f"{lbl} raised shoulder bow inner", "15068", (side * 70.0, -110.0, 500.0), 15, rotation(Y, -90 * side))
                # Secondary aft shoulder fairing flush behind main shoulder (z=440..480, |x|=60..120) bridging into dashboard!
                self.put("front-bumper-shoulders", f"{lbl} nose cowl transition", "3022", (side * 70.0, -102.0, 480.0), 4, I)
                self.put("front-bumper-shoulders", f"{lbl} shoulder aft bridge", "3020", (side * 90.0, -110.0, 460.0), 15, I)
                self.put("front-bumper-shoulders", f"{lbl} shoulder aft bow", "15068", (side * 110.0, -110.0, 460.0), 15, rotation(Y, -90 * side))
                self.put("front-bumper-shoulders", f"{lbl} shoulder aft red trim", "11477", (side * 70.0, -110.0, 460.0), 4, I)

            # Continuous sculpted red cowl cap closing side-view gap between dashboard (z=440) and rear of red hood (z=516)!
            self.put("front-bumper-shoulders", "cowl bridge center plate", "3021", (0.0, -150.0, 440.0), 4, I)
            self.put("front-bumper-shoulders", "cowl bridge fwd deck", "3021", (0.0, -158.0, 450.0), 4, I)
            self.put("front-bumper-shoulders", "cowl bridge fwd bow", "15068", (0.0, -158.0, 450.0), 4, I)

        if use_framed_edges:
            # Alternative B & Hybrid: Deliberate dark-grey mechanical suspension accents pinned cleanly on crossbar -40 (z=460)
            for side in (-1, 1):
                lbl = "left" if side < 0 else "right"
                self.pin("front-frame", f"{lbl} susp frame accent pin", (side * 60.0, -30.0, 460.0), AXLE_DOWN, "61332")
                self.put("front-frame", f"{lbl} susp frame accent beam", "32523", (side * 80.0, -40.0, 460.0), 72, BEAM_X)
                self.put("front-frame", f"{lbl} susp frame accent collar axle", "32062", (side * 100.0, -50.0, 460.0), 0, AXLE_DOWN)
                self.put("front-frame", f"{lbl} susp frame accent collar", "3713", (side * 100.0, -60.0, 460.0), 72, axes(X, -Z, Y))
                # Sculpted blue/white trailing bumper wing fillets strictly outboard of stock wing (|x|=190..230, z=600..640)!
                self.put("front-bumper-shoulders", f"{lbl} bumper wing tip lower", "3020", (side * 170.0, 42.0, 620.0), 1, I)
                self.put("front-bumper-shoulders", f"{lbl} bumper wing tip outer", "3022", (side * 210.0, 34.0, 620.0), 1, I)
                self.put("front-bumper-shoulders", f"{lbl} bumper wing tip blue bow", "15068", (side * 210.0, 34.0, 620.0), 1, rotation(Y, -90 * side))
                self.put("front-bumper-shoulders", f"{lbl} bumper wing tip white accent", "11477", (side * 200.0, 18.0, 620.0), 15, I)

    def _build_side_pods(self):
        """Mount intact original left & right side pods onto Stage A pod side rails with 100% legal LEGO connections."""
        for side, sec_in, sec_out in ((-1, "left-side-pod", "left-pod"), (1, "right-side-pod", "right-pod")):
            lbl = "left" if side < 0 else "right"
            shift = np.array([side * self.pod_dx, self.pod_dy, self.pod_dz])
            for p in self.stock_sections[sec_in]:
                if _source_id(p.name) in CONFLICTING_POD_INNER_IDS:
                    continue
                self.sections[sec_out].append(replace(p, p=p.p + shift))

            # Rigid Technic-to-System pod mounting bridge (exact 0.000 mm LEGO stud parity, strictly clear of #288/#292 at |x|>=180, z>=270!):
            # - Two 89678 pin-with-studs (PIN_STUD_UP) plugged into unoccupied holes of pod side rail (|x|=160, y=+20, z=240 & 280)
            # - Rear 2x2 plate 3022 at (side*170, +2.0, 250.0) (|x|=150..190, z=230..270) clears #288/#292 (z>=270)!
            # - Front 1x1 plate 3024 at (side*160, +2.0, 280.0) (|x|=150..170, z=270..290) clears #288/#292 (|x|>=180) and aft plate!
            for z_p in (240.0, 280.0):
                self.put(sec_out, f"{lbl} pod rail stud pin {int(z_p)}", "89678", (side * 160.0, 10.0, z_p), 0, PIN_STUD_UP)
            self.put(sec_out, f"{lbl} pod mount plate aft", "3022", (side * 170.0, 2.0, 250.0), 0, I)
            self.put(sec_out, f"{lbl} pod mount plate fwd", "3024", (side * 160.0, 2.0, 280.0), 0, I)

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
            # White mid-belt & blue lower side-pod skirt hanging cleanly outboard of gearbox cage (|x|=210..270, z=70..150, y=-50..+10)!
            self.put(sec_out, f"{lbl} pod rear white belt", "3001", (side * 230.0, -50.0, 110.0), 15, rotation(Y, 90))
            self.put(sec_out, f"{lbl} pod rear blue skirt", "3001", (side * 230.0, -26.0, 110.0), 1, rotation(Y, 90))
            self.put(sec_out, f"{lbl} pod rear blue lower plate", "3020", (side * 230.0, -2.0, 110.0), 1, rotation(Y, 90))
            for z_s in (90.0, 130.0):
                self.put(sec_out, f"{lbl} pod rear white side bow {int(z_s)}", "15068", (side * 250.0, -26.0, z_s), 15, rotation(Y, -90 * side))

            # Forward sculpted side-pod leading contour (z=310..350 -> >= 8 mm clear of +-29.13 deg swept wheel z_min=370.1!)
            if self.front_styling in ("alt_b", "hybrid"):
                # Framed open-wheel full-width leading aero fairing (|x|=130..250, strictly inboard of #989/#1017 |x|>=250!)
                for z_f in (320.0, 340.0):
                    self.put(sec_out, f"{lbl} pod fwd pin {int(z_f)}", "89678", (side * 160.0, 10.0, z_f), 0, PIN_STUD_UP)
                # Blue lower sill leading deck (2x6 3795 -> |x|=130..250, z=310..350, y=+2..+10) + curved blue leading bows!
                self.put(sec_out, f"{lbl} pod fwd blue base", "3795", (side * 190.0, 2.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd blue riser", "3001", (side * 190.0, -22.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd blue bow outer", "15068", (side * 230.0, 2.0, 330.0), 1, rotation(Y, 180))
                # Full-width white mid-belt & curved red upper aero nose fairing matching stock pod cross-section!
                self.put(sec_out, f"{lbl} pod fwd white belt", "3020", (side * 200.0, -30.0, 330.0), 15, I)
                self.put(sec_out, f"{lbl} pod fwd white bow outer", "11477", (side * 230.0, -30.0, 330.0), 15, rotation(Y, 180))
                self.put(sec_out, f"{lbl} pod fwd red cap outer", "15068", (side * 200.0, -30.0, 330.0), 4, rotation(Y, 180))
                self.put(sec_out, f"{lbl} pod fwd red cap inner", "11477", (side * 170.0, -30.0, 330.0), 4, rotation(Y, 180))
            else:
                # Alternative A: compact clean rounded pod nose cap (z=310..350)
                self.put(sec_out, f"{lbl} pod fwd pin 320", "89678", (side * 160.0, 10.0, 320.0), 0, PIN_STUD_UP)
                self.put(sec_out, f"{lbl} pod fwd compact plate", "3022", (side * 170.0, 2.0, 330.0), 1, I)
                self.put(sec_out, f"{lbl} pod fwd compact bow", "15068", (side * 170.0, 2.0, 330.0), 4, rotation(Y, 180))

    def _build_cockpit_and_rear_engine(self):
        # =====================================================================
        # 1. COMPLETE INTEGRATED COCKPIT (ZERO overlaps, 100% connected, looks complete WITHOUT Mario!)
        # =====================================================================
        # A. Unified Removable Seat Module (mario-and-seat-deck):
        for p in self.stock_sections["cockpit-and-seat"]:
            self.sections["cockpit"].append(replace(p, p=p.p + self.mario_offset))

        self.put("cockpit", "seat deck main pan", "3035", (0.0, -50.0, 170.0), 0, I)
        self.put("cockpit", "seat deck front lip", "3034", (0.0, -50.0, 230.0), 0, I)
        self.put("cockpit", "seat deck front tile L", "3069b", (-40.0, -58.0, 230.0), 0, I)
        self.put("cockpit", "seat deck front tile R", "3069b", (40.0, -58.0, 230.0), 0, I)
        # Tie main pan (|x|=60..80, y=-50) strictly outside Mario #405 (|x|<=60) out under stock white bolsters #1007/#1011!
        for side in (-1, 1):
            self.put("cockpit", f"seat deck bolster bridge {side}", "3021", (side * 90.0, -58.0, 180.0), 0, I)
            self.put("cockpit", f"seat deck bolster pad {side}", "3022", (side * 100.0, -66.0, 180.0), 0, I)
        # Tie main pan rearward under stock curved backrest #1061 (y_max=-74.19) without piercing #1065 (|x|<=20) or #1062/#1067 (|x|>=40)!
        self.put("cockpit", "seat deck rear tie plate", "3034", (0.0, -58.0, 110.0), 0, I)
        self.put("cockpit", "seat deck rear riser bar", "3034", (0.0, -66.0, 110.0), 0, I)
        for side in (-1, 1):
            # 1x2 flat tile at (side*30, -74.0, 110.0): |x|=20..40, z=100..120, top y=-74.00 flush under #1061 (y=-74.19)!
            self.put("cockpit", f"seat deck backrest pad {side}", "3069b", (side * 30.0, -74.0, 110.0), 0, rotation(Y, 90))

        # B. Fixed Chassis Seat Pedestals, Footwell Floor, Racing Pedals, & Inner Coaming Walls
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # Seat-deck support pedestal at z=220 (unoccupied hole on upper side rail +-1; top y=-42.0!)
            self.put("cockpit", f"{lbl} seat pedestal pin", "89678", (side * 100.0, -10.0, 220.0), 0, PIN_STUD_UP)
            self.put("cockpit", f"{lbl} seat pedestal brick", "3005", (side * 100.0, -34.0, 220.0), 0, I)
            self.put("cockpit", f"{lbl} seat pedestal plate", "3022", (side * 90.0, -42.0, 210.0), 0, I)

            # Forward cockpit coaming & footwell pedestal at z=300 (1x1 3005 brick -> 100% clear of cable clip at z=320!)
            self.put("cockpit", f"{lbl} fwd pedestal pin", "89678", (side * 100.0, -10.0, 300.0), 0, PIN_STUD_UP)
            self.put("cockpit", f"{lbl} fwd pedestal brick", "3005", (side * 100.0, -34.0, 300.0), 0, I)
            # Continuous dark-grey footwell sill ledge (1x4 plate 3710, |x|=90..110, z=290..370, y=-42..-34)
            self.put("cockpit", f"{lbl} footwell ledge plate", "3710", (side * 100.0, -42.0, 330.0), 72, rotation(Y, 90))
            # Footwell racing pedal deck (2x3 plate 3021 at y=-50..-42, |x|=50..110, z=350..390) snapped onto ledge at z=350..370!
            self.put("cockpit", f"{lbl} pedal floor plate", "3021", (side * 80.0, -50.0, 370.0), 72, I)
            # Cheese-slope racing pedal (54200 origin at bottom y=-50.0!)
            self.put("cockpit", f"{lbl} pedal slope", "54200", (side * 60.0, -50.0, 370.0), 71, rotation(Y, 180))

            # Clean non-overlapping inner cockpit coaming wall (|x|=110..130, z=290..330) tied to ledge via 2x2 bridge plate!
            # Left side leaves z=240..280 completely OPEN for yellow power-button thumb pad at (-120,-60,260)!
            self.put("cockpit", f"{lbl} coaming tie plate", "3022", (side * 110.0, -50.0, 310.0), 0, I)
            self.put("cockpit", f"{lbl} coaming fwd tile", "3069b", (side * 110.0, -58.0, 310.0), 0, rotation(Y, 90))
            if side > 0:
                self.put("cockpit", "right coaming mid pin", "89678", (100.0, -10.0, 240.0), 0, PIN_STUD_UP)
                self.put("cockpit", "right coaming mid brick", "3005", (100.0, -34.0, 240.0), 0, I)
                self.put("cockpit", "right coaming mid plate", "3022", (110.0, -42.0, 250.0), 0, I)
                self.put("cockpit", "right coaming mid bow", "15068", (110.0, -42.0, 250.0), 0, rotation(Y, -90))

        # C. Integrated Black Dashboard Cowl & Instrument Bezel (z=420..460, y=-158..-134, 100% forward of Mario's boots!)
        #    Clean non-overlapping X bands: |x|<=30 center cowl, |x|=30..50 gauge tiles, |x|=50..90 brow bows, |x|=90..110 outer slopes!
        self.put("cockpit", "cockpit dash center plate", "3021", (0.0, -142.0, 440.0), 0, I)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            self.put("cockpit", f"{lbl} dash wing plate", "3020", (side * 70.0, -142.0, 440.0), 0, I)
            self.put("cockpit", f"{lbl} dash brow lock", "3020", (side * 50.0, -150.0, 440.0), 0, I)
            self.put("cockpit", f"{lbl} dash gauge tile", "3070b", (side * 40.0, -158.0, 430.0), 71, I)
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
            self.put("rear-engine", f"{lbl} engine mount pin 40", "89678", (side * 40.0, -50.0, -120.0), 0, PIN_STUD_UP)
        self.put("rear-engine", "engine center mount plate", "3795", (0.0, -58.0, -120.0), 0, I)

        # Curved black motor-cage top shrouds & red rear brake accents seated on rear engine upper rail +-1 (|x|=120, y=-60, top=-70)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            for z_sh in (-160.0, -100.0):
                self.put("rear-engine", f"{lbl} rear shroud pin {int(abs(z_sh))}", "89678", (side * 120.0, -70.0, z_sh), 0, PIN_STUD_UP)
            self.put("rear-engine", f"{lbl} rear shroud plate", "3020", (side * 130.0, -78.0, -130.0), 0, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} rear shroud bow", "15068", (side * 130.0, -78.0, -130.0), 0, rotation(Y, -90 * side))
            # Red rear brake accent seated cleanly on rear shroud plate rear studs (z=-170..-150, bottom=-78!)
            self.put("rear-engine", f"{lbl} rear brake accent", "11477", (side * 130.0, -78.0, -160.0), 4, rotation(Y, -90 * side))

        # Anchored substantial full-width blue & white curved rear bumper valance on rear transom crossbeam -180 (z=-190..-170)!
        for x_v in (-100.0, -60.0, -20.0, 20.0, 60.0, 100.0):
            self.put("rear-engine", f"rear valance pin {int(x_v)}", "89678", (x_v, -50.0, -180.0), 0, PIN_STUD_UP)
        self.put("rear-engine", "rear valance white bar center", "3460", (0.0, -58.0, -180.0), 15, I)
        self.put("rear-engine", "rear valance white tile center", "3069b", (0.0, -66.0, -180.0), 15, I)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # Outer blue valance wing strictly inboard of rear engine upper rail (|x|=90..110 < 111!)
            self.put("rear-engine", f"{lbl} rear valance blue wing", "3024", (side * 100.0, -58.0, -180.0), 1, I)
            self.put("rear-engine", f"{lbl} rear valance blue corner", "11477", (side * 70.0, -58.0, -180.0), 1, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} rear valance blue end cap", "54200", (side * 100.0, -58.0, -180.0), 1, rotation(Y, -90 * side))
            # Sculpted black forward motor-bay top shroud deck (z=-100..+60, |x|=120..160, y=-86..-78) cantilevered cleanly
            # directly off rear shroud plate (y=-78, z=-170..-90) above the BuWizz motors (y>=-50) with zero cage/motor pins!
            self.put("rear-engine", f"{lbl} motor deck tie plate", "3034", (side * 140.0, -86.0, -30.0), 0, rotation(Y, 90))
            for z_m in (-80.0, -40.0, 0.0, 40.0):
                self.put("rear-engine", f"{lbl} motor deck bow {int(z_m)}", "15068", (side * 140.0, -86.0, z_m), 0, rotation(Y, -90 * side))

        # 3. Intact UNSPLIT original twin exhaust assemblies shifted rigidly with engine-housing!
        #    Plus exact symmetric right-side 32016.dat manifold connector (omitted in raw DBIX) linking #880/#909 to #882!
        p881 = None
        for p in self.stock_sections["exhaust-assemblies"]:
            moved = replace(p, p=p.p + eng_sh)
            self.sections["exhaust-assemblies"].append(moved)
            if _source_id(p.name) == 881:
                p881 = moved
        if p881 is not None:
            # Mirror #881 across X=0 (proper det=+1 symmetry of 32016) with 0.2 mm axial clearance from #881 & #908 flush bevels
            m_x = np.diag([-1.0, 1.0, 1.0])
            r_mir = m_x @ p881.r @ np.diag([-1.0, 1.0, 1.0])
            self.sections["exhaust-assemblies"].append(
                Placement(
                    "right exhaust manifold connector (32016 mirror)",
                    "32016.dat",
                    p881.color,
                    np.array([-p881.p[0] + 0.5, p881.p[1] - 0.15, p881.p[2] + 0.06]),
                    r_mir,
                    "",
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
