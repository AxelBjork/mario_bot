"""integrated kart complete integrated vehicle: Option C Guided-Rack Steering + Complete Cockpit + Refined Exterior."""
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


# Internal stock side-pod mounting brackets overlapping dual BuWizz drive motors
CONFLICTING_POD_INNER_IDS = {87, 219, 240, 241, 243, 248, 264, 265, 267, 269, 660, 675, 1006, 1016}
# Internal grey/black stock hood hinge spine bricks (and asymmetric DBIX hinge clips)
# removed from the hollow underside of the red front hood to package horizontal 88013.
CONFLICTING_HOOD_INNER_IDS = {
    750, 788, 1387, 1393, 1394, 1403, 1404, 1405, 1406, 1425, 1426, 1427, 1428, 1429,
    1430, 1433, 1434, 1435, 1436, 1437, 1438, 1440, 1441, 1442, 1443, 1444, 1445,
    1446, 1447, 1519, 1525, 1977, 1978,
}


def _source_id(name: str) -> int | None:
    if "(#" in name and name.endswith(")"):
        try:
            return int(name.rsplit("(#", 1)[1][:-1])
        except ValueError:
            return None
    return None


class Kart:
    """Complete integrated LEGO 72037 RC integrated kart vehicle (Integrated design Detailed Integration)."""

    wheelbase_mm = 224.0
    front_track_mm = 184.0
    rear_track_mm = 208.0
    steer_limit_deg = 25.0

    def __init__(self, library=None):
        self.lib = library or KartLibrary(Path("build/ldraw/library/ldraw"))
        _, _, _, _, _, _, self.stock_sections = build_stock_reference()
        self.chassis = Chassis(self.lib)
        self.rear_z = self.chassis.rear_z          # -80 LDU
        self.front_pivot_z = self.chassis.front_pivot_z  # 460 LDU
        self.front_wheel_z = self.chassis.front_wheel_z  # 480 LDU
        self.front_shift = self.chassis.front_shift      # (0, 20, 460)
        self.sections = defaultdict(list)
        self.movable_service_parts = set()
        self.service_modules = {}

        # Mechanically derived Option C steering kinematics (guided linear rack + articulated links + Cardan U-joint)
        self.kin = SteeringKinematics()
        self.motor_origin = self.kin.motor_origin
        self.ujoint_center = self.kin.ujoint_center
        self.wheel_target_p = self.kin.wheel_target_p
        self.col_dir = self.kin.col_dir
        self.col_len = self.kin.col_len
        self.ujoint_bend_deg = self.kin.ujoint_bend_deg

        # Mario seated offset
        self.mario_offset = np.array([0.0, -67.5, 20.0])

        self._build_mechanics()
        self._build_steering_and_column()
        self._build_hood()
        self._build_bumper_and_shoulders()
        self._build_side_pods()
        self._build_complete_cockpit_and_rear_engine()
        self._build_mario()

        # Define explicit single-module service removal paths:
        # - mario-and-seat-deck: unified drop-in seat bucket (Mario + quick-lift 3029 seat cover + curved seat surround)
        #   lifts up-and-back as ONE single module with zero tools, exposing BuWizz USB-C port completely!
        # - front-hood: sculpted red hood cowl lifts straight vertically (-Y) as ONE module for steering/88013 inspection
        # - rear-engine-hatch: top engine intake cap lifts straight vertically (-Y) as ONE module
        seat_bucket_names = {
            p.name for p in self.sections["cockpit"]
            if p.name in (
                "cockpit lower seat deck", "cockpit seat cover tile L", "cockpit seat cover tile R",
                "cockpit seat cushion base", "cockpit seat cushion tile L", "cockpit seat cushion tile R",
            )
            or "(#" in p.name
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
        # 1. Rear drives: preserved track layout reinforced dual 3:1 cages + FLUSH original printed rear yellow hubcaps
        for side, side_name in ((-1, "drive-left"), (1, "drive-right")):
            cap_frame = axes(Y, -side * X, side * Z)
            plate_frame = axes(Y, -side * X, side * Z)
            for p in self.chassis.sections[side_name]:
                if "wheel axle" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="3737.dat", p=np.array([side * 195.0, 0.0, self.rear_z]))
                    )
                elif "wheel cap thrust collar" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="32123b.dat", p=np.array([side * 275.0, 0.0, self.rear_z]))
                    )
                elif "rear hubcap adapter" in p.name:
                    self.sections[side_name].append(
                        replace(p, part="4032a.dat", color=71, p=np.array([side * 288.0, 0.0, self.rear_z]), r=plate_frame)
                    )
                elif p.part == "44375b.dat":
                    self.sections[side_name].append(
                        replace(p, part="e6523149_print.dat", p=np.array([side * 300.0, 0.0, self.rear_z]), r=cap_frame)
                    )
                else:
                    self.sections[side_name].append(p)

        # 2. Central chassis & structural bodywork support rails
        self.sections["technic-chassis"] = list(self.chassis.sections["technic-chassis"])
        for z in (160, 200, 280, 340):
            for side in (-1, 1):
                self.pin("technic-chassis", f"pod rail pin {side}/{z}", (side * 100.0, 30.0, float(z)), I, "42924")
            if z in (200, 280):
                self.put("technic-chassis", f"pod cross sleeper {z}", "32278", (0.0, 30.0, float(z)), 0, BEAM_X)
        # Rear engine/exhaust support bridge over rear cages
        for z in (-140, -100, -40, 20):
            self.put("technic-chassis", f"rear engine crossbeam {z}", "32278", (0.0, -40.0, float(z)), 0, BEAM_X)
        for side in (-1, 1):
            self.put("technic-chassis", f"rear engine side rail {side}", "41239", (side * 120.0, -40.0, -40.0), 0, I)
            for z in (-140, -40, 20, 80):
                self.pin("technic-chassis", f"rear side rail pin {side}/{z}", (side * 120.0, -30.0, float(z)), AXLE_DOWN)
        # Rear valance anchor pins tying rear bumper directly to rear crossbeam z=-140
        for side in (-1, 1):
            self.put("technic-chassis", f"rear valance anchor brick {side}", "6541", (side * 60.0, -20.0, -140.0), 0, I)
            self.pin("technic-chassis", f"rear valance anchor pin {side}", (side * 60.0, -30.0, -140.0), AXLE_DOWN)

        # 3. Hub & electronics: lowered BuWizz 3.0 Pro + buildable external left-side power-button push-bridge
        for p in self.chassis.sections["hub-and-seat"]:
            if not any(k in p.name for k in ("seat", "setback", "shim")):
                self.sections["hub-and-electronics"].append(p)
        # Buildable vertical-sliding left-side power-button actuator (operable WITHOUT removing Mario):
        # - Vertical guide brick 6541 pinned solidly to left chassis rail at (-80, -40, 260)
        # - Frictionless vertical guide pin 3673 permitting ~2 mm smooth vertical travel & spring return from BuWizz dome
        # - 7M push-bridge 32524 carrying yellow 3713 fingertip button pad at (-132, -40, 260) in open recessed pocket
        # - Red 32123b plunger cap at (-20, -36, 260) poised 1.2 mm above BuWizz button disk (-20, -26, 260)
        self.put("hub-and-electronics", "power button guide brick", "6541", (-80.0, -40.0, 260.0), 72, I)
        self.pin("hub-and-electronics", "power button guide pin", (-80.0, -40.0, 260.0), AXLE_DOWN, "3673")
        self.put("hub-and-electronics", "power button bridge bar", "32524", (-75.0, -40.0, 260.0), 72, BEAM_X)
        self.put("hub-and-electronics", "power button thumb pad", "3713", (-132.0, -40.0, 260.0), 14, BEAM_X)
        self.put("hub-and-electronics", "power button plunger cap", "32123b", (-20.0, -36.0, 260.0), 4, AXLE_DOWN)
        # Cable restraint clips guiding PF & PU leads cleanly along central tunnel
        self.put("hub-and-electronics", "cable clip left PF", "6536", (-50.0, -30.0, 180.0), 0, I)
        self.put("hub-and-electronics", "cable clip right PF", "6536", (70.0, -30.0, 200.0), 0, I)
        self.put("hub-and-electronics", "cable clip front PU", "6536", (30.0, -30.0, 400.0), 0, I)

    def _build_steering_and_column(self):
        # Import the EXACT validated standalone Option C steering transmission, frame, & articulated Cardan column
        frame_parts, steering_parts, column_parts = build_steering_subassembly_parts(
            self.kin, self.front_shift
        )
        self.sections["front-frame"].extend(frame_parts)
        self.sections["front-steering"].extend(steering_parts)
        self.sections["steering-wheel-linkage"].extend(column_parts)

        # Extended front bumper carrier rails (z=460..620) supporting widened blue bumper & white shoulders
        self.put("front-frame", "front bumper support beam", "32278", (0.0, 20.0, 620.0), 1, BEAM_X)
        for side in (-1, 1):
            self.put("front-frame", f"bumper extension rail {side}", "32525", (side * 60.0, 20.0, 540.0), 0, I)
            self.pin("front-frame", f"bumper ext pin {side}/460", (side * 60.0, 20.0, 460.0), AXLE_DOWN, "42924")
            self.pin("front-frame", f"bumper ext pin {side}/620", (side * 60.0, 20.0, 620.0), AXLE_DOWN, "42924")
            self.put("front-frame", f"88013 front nose strut {side}", "32316", (side * 40.0, -20.0, 620.0), 0, BEAM_Y_HOLE_X)
            self.pin("front-frame", f"88013 front nose pin {side}", (side * 40.0, -60.0, 620.0), I, "61332")

    def _build_hood(self):
        # Reuse sculpted exterior of original red-front-hood shifted forward +96 Z, up -34 Y,
        # omitting ONLY the internal grey/black underside hinge spine so horizontal 88013 fits cleanly.
        hood_shift = np.array([0.0, -34.0, 96.0])
        for p in self.stock_sections["red-front-hood"]:
            if _source_id(p.name) in CONFLICTING_HOOD_INNER_IDS:
                continue
            self.sections["front-hood"].append(replace(p, p=p.p + hood_shift))
        # Extend the hood smoothly rearward along the exact -28.9 deg hood slope right into the cockpit dashboard cowl
        slope_r = rotation(X, -28.9)
        slope_rail_r = slope_r @ rotation(Y, 90)
        slope_back = np.array([0.0, -0.483, -0.875])
        base_rear = np.array([0.0, -144.5, 561.4])
        for idx, dist in enumerate((36.0, 72.0, 108.0)):
            c_p = base_rear + dist * slope_back
            self.put("front-hood", f"hood ext center deck {idx}", "3032", c_p, 4, slope_r)
            # Smooth red curved tiles finishing the extended hood deck cleanly
            self.put("front-hood", f"hood ext center tile L {idx}", "87079", c_p + np.array([-20.0, -8.0, 0.0]), 4, slope_rail_r)
            self.put("front-hood", f"hood ext center tile R {idx}", "87079", c_p + np.array([20.0, -8.0, 0.0]), 4, slope_rail_r)
            for side in (-1, 1):
                self.put("front-hood", f"hood ext red flank {side}/{idx}", "3020", c_p + np.array([side * 50.0, 16.0, 0.0]), 4, slope_rail_r)
                self.put("front-hood", f"hood ext white rail {side}/{idx}", "3023", c_p + np.array([side * 70.0, 8.0, 0.0]), 15, slope_rail_r)
                self.put("front-hood", f"hood ext white tile {side}/{idx}", "3069b", c_p + np.array([side * 70.0, 0.0, 0.0]), 15, slope_rail_r)
        # Clean curved rear hood lip terminating seamlessly above the black cockpit dashboard cowl
        c_end = base_rear + 128.0 * slope_back
        for side in (-1, 1):
            self.put("front-hood", f"hood rear curved lip {side}", "15068", c_end + np.array([side * 30.0, -4.0, 0.0]), 4, slope_r)
        # Fixed red lower hood cheek skirts enclosing the 88013 cradle (stay fixed when upper hood lifts off)
        for side in (-1, 1):
            for z_sk in (520.0, 560.0, 600.0):
                self.put("front-bumper-shoulders", f"hood lower skirt brick {side}/{z_sk:g}", "3001", (side * 68.0, -34.0, z_sk), 4, rotation(Y, 90))
        self.movable_service_parts.update(p.name for p in self.sections["front-hood"])

    def _build_bumper_and_shoulders(self):
        # Widen symmetric blue-lower-bumper and white-front-shoulders around 184 mm front track,
        # shifted forward z_shift=+144 LDU so FULL +-25 deg & +-29 deg wheel sweeps have ZERO collisions.
        z_shift = 144.0
        y_shift = -8.0
        widen_x = 26.0
        for sec_in in ("blue-lower-bumper", "white-front-shoulders"):
            for p in self.stock_sections[sec_in]:
                if _source_id(p.name) in CONFLICTING_HOOD_INNER_IDS:
                    continue
                dx = -widen_x if p.p[0] < -55.0 else (widen_x if p.p[0] > 55.0 else 0.0)
                self.sections["front-bumper-shoulders"].append(replace(p, p=p.p + np.array([dx, y_shift, z_shift])))
        # Refined curved blue bumper & white shoulder center bridge closing the widening seam seamlessly
        for side in (-1, 1):
            x = side * 46.0
            self.put("front-bumper-shoulders", f"bumper bridge brick {side}", "3001", (x, 16.0, 706.0), 1, I)
            self.put("front-bumper-shoulders", f"bumper bridge upper {side}", "3004", (x, -8.0, 696.0), 1, I)
            self.put("front-bumper-shoulders", f"bumper bridge bow {side}", "15068", (x, 10.0, 731.0), 1, rotation(Y, 180))
            self.put("front-bumper-shoulders", f"shoulder bridge plate {side}", "3020", (x, -8.0, 661.0), 15, I)
            self.put("front-bumper-shoulders", f"shoulder bridge tile {side}", "3069b", (x, -16.0, 661.0), 15, I)
            self.put("front-bumper-shoulders", f"shoulder bridge rear plate {side}", "3020", (side * 86.0, -8.0, 634.0), 15, I)
            self.put("front-bumper-shoulders", f"shoulder bridge curved cap {side}", "15068", (side * 86.0, -24.0, 634.0), 15, rotation(Y, -90 * side))
            self.put("front-bumper-shoulders", f"shoulder inner filler {side}", "3032", (side * 100.0, -8.0, 650.0), 15, I)
            self.put("front-bumper-shoulders", f"shoulder inner tile {side}", "87079", (side * 100.0, -16.0, 650.0), 15, I)
        self.put("front-bumper-shoulders", "bumper center undertray", "3032", (0.0, 36.0, 691.0), 1, I)
        for side in (-1, 1):
            self.put("front-bumper-shoulders", f"bumper mount plate {side}", "3032", (side * 60.0, 36.0, 634.0), 1, I)

    def _build_side_pods(self):
        # Reuse sculpted original left-side-pod & right-side-pod shifted outboard +-28 LDU,
        # RAISED dy=-6.0 LDU (ground clearance >= 10.45 mm!), omitting conflicting inner motor brackets.
        for side, sec_in, sec_out in ((-1, "left-side-pod", "left-pod"), (1, "right-side-pod", "right-pod")):
            lbl = "left" if side < 0 else "right"
            for p in self.stock_sections[sec_in]:
                if _source_id(p.name) in CONFLICTING_POD_INNER_IDS:
                    continue
                self.sections[sec_out].append(replace(p, p=p.p + np.array([side * 28.0, -6.0, 10.0])))
            r = rotation(Y, 90)
            # Smoothly contoured fore & aft pod extensions with continuous curved red bows & tiled white/blue belts
            for tag, z_ext, deck_x, slope_x in (
                ("front-ext", 276.0, 180.0, 170.0),
                ("rear-ext", 95.0, 188.0, 178.0),
            ):
                self.put(sec_out, f"{lbl} {tag} blue sill outer", "3009", (side * 218.0, 8.0, z_ext), 1, r)
                self.put(sec_out, f"{lbl} {tag} blue sill base", "3035", (side * 190.0, 32.0, z_ext), 1, r)
                self.put(sec_out, f"{lbl} {tag} blue sill bow", "15068", (side * 218.0, -8.0, z_ext), 1, rotation(Y, -90 * side))
                self.put(sec_out, f"{lbl} {tag} white belt", "3009", (side * 208.0, -16.0, z_ext), 15, r)
                self.put(sec_out, f"{lbl} {tag} red deck", "3032", (side * deck_x, -32.0, z_ext), 4, r)
                # Dual curved red bow slopes eliminating flat studded steps on the pod extensions!
                for dz in (-20.0, 20.0):
                    self.put(sec_out, f"{lbl} {tag} red top bow {dz:g}", "15068", (side * 198.0, -48.0, z_ext + dz), 4, rotation(Y, -90 * side))
                    self.put(sec_out, f"{lbl} {tag} red inner slope {dz:g}", "11477", (side * slope_x, -48.0, z_ext + dz), 4, rotation(Y, 90 * side))
            for z_br in (190.0, 270.0):
                self.put(sec_out, f"{lbl} pod chassis bridge {z_br:g}", "3020", (side * 140.0, 8.0, z_br), 0, I)
                self.put(sec_out, f"{lbl} pod mount brick {z_br:g}", "6541", (side * 120.0, 20.0, z_br), 0, I)

    def _build_complete_cockpit_and_rear_engine(self):
        # =====================================================================
        # 1. COMPLETE INTEGRATED CENTRAL COCKPIT (Section 8 — looks complete WITHOUT Mario!)
        # =====================================================================
        # A. Original curved black seat surround & backrest at Mario datum (part of unified removable seat bucket)
        for p in self.stock_sections["cockpit-and-seat"]:
            self.sections["cockpit"].append(replace(p, p=p.p + self.mario_offset))

        # B. Quick-lift center seat pan & continuous seat cushion (z=150..290) closing cockpit 100% solid without Mario!
        #    3030 4x10 at x=0 (X=[-100..+100]) clears coaming walls (|X|>=115) by 15 LDU for clean vertical lift!
        self.put("cockpit", "cockpit lower seat deck", "3030", (0.0, -58.0, 250.0), 0, I)
        self.put("cockpit", "cockpit seat cover tile L", "87079", (-20.0, -66.0, 250.0), 0, I)
        self.put("cockpit", "cockpit seat cover tile R", "87079", (20.0, -66.0, 250.0), 0, I)
        # Seat cushion sits at z=150..190 (7 LDU clear of rear drive motors z<=143) & y=-52..-44 (1 LDU below Mario y=-53.0)!
        self.put("cockpit", "cockpit seat cushion base", "3795", (0.0, -44.0, 170.0), 0, I)
        self.put("cockpit", "cockpit seat cushion tile L", "87079", (-20.0, -52.0, 170.0), 0, I)
        self.put("cockpit", "cockpit seat cushion tile R", "87079", (20.0, -52.0, 170.0), 0, I)
        self.movable_service_parts.update({
            "cockpit lower seat deck", "cockpit seat cover tile L", "cockpit seat cover tile R",
            "cockpit seat cushion base", "cockpit seat cushion tile L", "cockpit seat cushion tile R",
        })

        # C. Coherent continuous cockpit footwell & floor (z = 290..405, x = -95..+95)
        #    Cleanly clears BuWizz PU plug (z=339..355) & steering PU lead (x=+66, z=355)!
        self.put("cockpit", "cockpit forward floor plate", "3020", (0.0, -24.0, 385.0), 72, I)
        self.put("cockpit", "cockpit forward floor tile L", "3069b", (-20.0, -32.0, 385.0), 72, I)
        self.put("cockpit", "cockpit forward floor tile R", "3069b", (20.0, -32.0, 385.0), 72, I)
        # Racing foot pedals in footwell (visible when Mario is removed!)
        self.put("cockpit", "cockpit brake pedal", "54200", (-25.0, -44.0, 392.0), 71, rotation(Y, 180))
        self.put("cockpit", "cockpit throttle pedal", "54200", (25.0, -44.0, 392.0), 71, rotation(Y, 180))
        # Mid-cockpit left/right fixed floor sills enclosing BuWizz side gaps (clear of power button pocket at z=260!)
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # Continuous dark-grey footwell side ledges (x=+-95, z=290..370 -> 16 LDU clear of z=260 power button!)
            self.put("cockpit", f"{lbl} footwell floor ledge", "3020", (side * 95.0, -48.0, 330.0), 72, rotation(Y, 90))
            self.put("cockpit", f"{lbl} footwell floor tile", "3069b", (side * 95.0, -56.0, 330.0), 72, rotation(Y, 90))
            # Continuous inner side-pod cockpit coaming walls bridging cockpit floor to red/white side pods!
            # Aft wall starts at z=155 (3010 1x4 at z=195) cleanly clearing rear BuWizz drive motors (z<=143)!
            if side < 0:
                self.put("cockpit", "left cockpit coaming wall aft", "3010", (-125.0, -40.0, 195.0), 0, rotation(Y, 90))
                self.put("cockpit", "left cockpit coaming bow aft", "15068", (-125.0, -56.0, 195.0), 0, rotation(Y, 90))
                self.put("cockpit", "left cockpit coaming wall fwd", "3009", (-125.0, -40.0, 315.0), 0, rotation(Y, 90))
                self.put("cockpit", "left cockpit coaming bow fwd", "15068", (-125.0, -56.0, 315.0), 0, rotation(Y, 90))
                # Low sill plate beneath z=260 recessed power-button pocket
                self.put("cockpit", "left power button pocket trim", "3069b", (-125.0, -24.0, 260.0), 72, rotation(Y, 90))
            else:
                self.put("cockpit", "right cockpit coaming wall aft", "3010", (125.0, -40.0, 195.0), 0, rotation(Y, 90))
                self.put("cockpit", "right cockpit coaming bow aft", "15068", (125.0, -56.0, 195.0), 0, rotation(Y, -90))
                for z_c, tag_c in ((260.0, "mid"), (315.0, "fwd")):
                    self.put("cockpit", f"right cockpit coaming wall {tag_c}", "3009", (125.0, -40.0, z_c), 0, rotation(Y, 90))
                    self.put("cockpit", f"right cockpit coaming bow {tag_c}", "15068", (125.0, -56.0, z_c), 0, rotation(Y, -90))
            # Structural cockpit posts anchoring side walls down to chassis rails x=+-100
            for z in (220.0, 300.0):
                self.pin("cockpit", f"cockpit post pin {side}/{z:g}", (side * 100.0, -10.0, z), axes(-Y, X, Z), "89678")
                self.put("cockpit", f"cockpit post {side}/{z:g}", "3005", (side * 100.0, -34.0, z), 0, I)
                self.put("cockpit", f"cockpit shim {side}/{z:g}", "3024", (side * 100.0, -42.0, z), 0, I)
            self.put("cockpit", f"cockpit skirt wall {side}", "3009", (side * 110.0, -20.0, 220.0), 0, rotation(Y, 90))
            self.put("cockpit", f"cockpit bolster bridge {side}", "3004", (side * 152.0, -62.0, 120.0), 0, rotation(Y, 90))

        # D. Sculpted cockpit dashboard cowl & instrument brow (z=412..452, 100% forward of Mario's boots z<=410.7!)
        #    Cleanly terminates the red hood, conceals the dash bulkhead crossbeam, and allows unobstructed Mario extraction!
        for side in (-1, 1):
            self.put("cockpit", f"cockpit dash wing {side}", "3020", (side * 55.0, -148.0, 432.0), 0, I)
            self.put("cockpit", f"cockpit dash brow tile {side}", "3069b", (side * 65.0, -154.0, 422.0), 0, I)
            self.put("cockpit", f"cockpit dash side cheek {side}", "3003", (side * 116.0, -110.0, 432.0), 0, I)
            self.put("cockpit", f"cockpit dash corner bow {side}", "11477", (side * 116.0, -134.0, 422.0), 0, rotation(Y, -90 * side))
            # Instrument dial bezel tiles flanking the steering column
            self.put("cockpit", f"cockpit gauge tile {side}", "3070b", (side * 40.0, -154.0, 422.0), 71, I)

        # =====================================================================
        # 2. REAR ENGINE HOUSING, SEAMLESS SEAT TRANSITION & REFINED VALANCE
        # =====================================================================
        eng_shift = np.array([0.0, -30.0, -42.0])
        for p in self.stock_sections["engine-housing"]:
            moved = replace(p, p=p.p + eng_shift)
            self.sections["rear-engine"].append(moved)
            sid = _source_id(moved.name)
            if moved.p[1] <= -130.0 and sid not in (921, 925):
                self.movable_service_parts.add(moved.name)
        # Forward engine cowling bridging seamlessly from engine block (z=-42) right up to Mario's seat backrest (z=+70)
        for z_fw in (-10.0, 30.0, 68.0):
            self.put("rear-engine", f"engine forward deck {z_fw:g}", "3032", (0.0, -68.0, z_fw), 0, I)
            self.put("rear-engine", f"engine forward tile {z_fw:g}", "87079", (0.0, -76.0, z_fw), 0, I)
            for side in (-1, 1):
                self.put("rear-engine", f"engine forward flank {side}/{z_fw:g}", "3001", (side * 85.0, -68.0, z_fw), 0, rotation(Y, 90))
                self.put("rear-engine", f"engine forward bow {side}/{z_fw:g}", "15068", (side * 85.0, -84.0, z_fw), 0, rotation(Y, -90 * side))
        # Side engine skirts, exhaust manifold bosses, curved motor cage top shrouds, red rear brake housings & curved rear valance
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            self.put("rear-engine", f"{lbl} engine cheek skirt", "3009", (side * 145.0, -68.0, -50.0), 0, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} exhaust manifold boss", "3001", (side * 115.0, -96.0, -55.0), 0, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} cage top cover", "3032", (side * 145.0, -62.0, 10.0), 0, I)
            self.put("rear-engine", f"{lbl} cage top slope", "15068", (side * 145.0, -78.0, 20.0), 0, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} cage top aft slope", "15068", (side * 145.0, -78.0, -20.0), 0, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} engine rear fender red", "3001", (side * 195.0, -42.0, -80.0), 4, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} engine rear fender slope", "15068", (side * 195.0, -58.0, -80.0), 4, rotation(Y, -90 * side))
            # Anchored rear blue/white bumper valance with curved end wraps
            self.put("rear-engine", f"{lbl} rear valance white", "3020", (side * 70.0, -14.0, -135.0), 15, I)
            self.put("rear-engine", f"{lbl} rear valance blue", "3001", (side * 70.0, 2.0, -135.0), 1, I)
            self.put("rear-engine", f"{lbl} rear valance corner blue", "15068", (side * 130.0, -4.0, -135.0), 1, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} rear valance corner white", "3069b", (side * 130.0, -14.0, -135.0), 15, I)
        self.put("rear-engine", "rear center valance blue", "3001", (0.0, 2.0, -135.0), 1, I)
        self.put("rear-engine", "rear center valance plate", "3020", (0.0, -14.0, -135.0), 15, I)
        self.put("rear-engine", "rear center valance tile", "87079", (0.0, -22.0, -135.0), 15, I)

        # 3. Full-size original twin exhaust assemblies (symmetric outward yellow stripes)
        ex_z = -45.0
        ex_y = -24.0
        for p in self.stock_sections["exhaust-assemblies"]:
            dx = -28.0 if p.p[0] < -20.0 else (28.0 if p.p[0] > 20.0 else 0.0)
            self.sections["exhaust-assemblies"].append(replace(p, p=p.p + np.array([dx, ex_y, ex_z])))

    def _build_mario(self):
        for stock_sec in ("mario-body", "mario-head", "mario-cap"):
            for p in self.stock_sections[stock_sec]:
                self.sections[stock_sec].append(replace(p, p=p.p + self.mario_offset))

    def steering_wheel_angle_deg(self, equivalent_steer_deg: float) -> float:
        """Exact mechanically derived Cardan steering wheel angle (deg, + = CW viewed from Mario on right turn)."""
        m_deg = self.kin.motor_deg_for_equivalent(equivalent_steer_deg)
        return self.kin.solve_motor(m_deg).steering_wheel_deg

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

    def export(self, out_dir: Path, filename: str = "72037-kart.mpd", title: str = "LEGO 72037 RC integrated kart Integrated Vehicle"):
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
    print(f"Kart M2 Detailed: {len(kart.flat())} placements | motor@+25eq={st_r.motor_deg:.2f} deg | L/R=({st_r.left_wheel_deg:.2f},{st_r.right_wheel_deg:.2f}) | wheel={st_r.steering_wheel_deg:.2f} deg CW | U-joint={kart.ujoint_bend_deg:.2f} deg")
