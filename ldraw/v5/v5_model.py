"""Step 4: Leading V5 integrated vehicle (Concept B Hybrid: V4 Mechanics + Expanded Original 72037 Bodywork)."""
from collections import defaultdict
from dataclasses import replace
import math
from pathlib import Path
import numpy as np

from design import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, BEAM_Z_HOLE_X, PIVOT_KNUCKLE, SOCKET_DOWN
from geometry import I, X, Y, Z, Placement, axes, rotation
from model import IntegratedKart
from stock_reference import V5Library, V5_PRINT_MESHES, build_stock_reference, write_mpd


class V5Kart:
    """Integrated LEGO 72037 RC V5 vehicle with substantial original-derived bodywork."""

    wheelbase_mm = 224.0
    front_track_mm = 184.0
    rear_track_mm = 208.0
    steer_limit_deg = 25.0

    def __init__(self, library=None):
        self.lib = library or V5Library(Path("build/ldraw/library/ldraw"))
        _, _, _, _, _, _, self.stock_sections = build_stock_reference()
        self.v4 = IntegratedKart(self.lib, exterior=False)
        self.axle = self.v4.axle
        self.link = self.axle.link
        self.rear_z = self.v4.rear_z  # -80 LDU
        self.front_pivot_z = self.v4.front_pivot_z  # 460 LDU
        self.front_wheel_z = self.v4.front_wheel_z  # 480 LDU
        self.front_shift = self.v4.front_shift  # (0, 20, 460)
        self.sections = defaultdict(list)
        self.movable_service_parts = set()

        # Steering wheel geometry constants
        self.motor_origin = np.array([0.0, -56.0, 480.0])
        self.motor_tilt_deg = 22.0
        self.motor_rot = rotation(X, self.motor_tilt_deg) @ rotation(Y, 180.0)
        # Motor shaft axis pointing backward-up toward cockpit
        self.motor_shaft_dir = self.motor_rot @ np.array([0.0, 0.0, 1.0])  # ~ [0, -0.375, -0.927]
        self.ujoint_center = self.motor_origin + 68.0 * self.motor_shaft_dir  # ~ (0, -81.5, 417)
        # Mario steering wheel target position (stock 1302 shifted by Mario offset (0, -67.5, +20))
        self.mario_offset = np.array([0.0, -67.5, 20.0])
        stock_wheel = next(p for p in self.stock_sections["steering-wheel-and-column"] if p.part == "2741.dat")
        self.wheel_target_p = stock_wheel.p + self.mario_offset  # ~ (0, -230.6, 336.4)
        col_vec = self.wheel_target_p - self.ujoint_center
        self.col_len = float(np.linalg.norm(col_vec))
        self.col_dir = col_vec / self.col_len

        self._build_mechanics()
        self._build_steering_and_column()
        self._build_hood()
        self._build_bumper_and_shoulders()
        self._build_side_pods()
        self._build_cockpit_and_rear_engine()
        self._build_mario()

    def put(self, section, name, part, p, color=72, r=I, motion=""):
        piece = Placement(name, f"{part}.dat", color, np.asarray(p, float), r, motion)
        self.sections[section].append(piece)
        return piece

    def pin(self, section, name, p, r=AXLE_DOWN, part="61332", motion=""):
        return self.put(section, name, part, p, 0 if part == "61332" else 71, r, motion)

    def _build_mechanics(self):
        # 1. Rear drives (V4 cages + printed rear hubcaps)
        for side_name in ("drive-left", "drive-right"):
            for p in self.v4.sections[side_name]:
                if p.part == "44375b.dat":
                    p = replace(p, part="e6523149_v5.dat")
                self.sections[side_name].append(p)

        # 2. Central chassis & front frame (adapted V4 rails + wider bodywork support beams)
        self.sections["technic-chassis"] = list(self.v4.sections["technic-chassis"])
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

        # 3. Hub & electronics (lowered BuWizz 3.0 Pro + power-button push-rod + cable channels)
        for p in self.v4.sections["hub-and-seat"]:
            # Replace seat deck with cockpit-integrated version
            if not any(k in p.name for k in ("seat", "setback", "shim")):
                self.sections["hub-and-electronics"].append(p)
        # Power-button actuator rod aligned to actual BuWizz button at (-20, -26, 260):
        # Operable laterally from left cockpit side (x=-20..-110) without removing Mario!
        self.put("hub-and-electronics", "power button lever guide", "6541", (-70.0, -34.0, 260.0), 72, I)
        self.put("hub-and-electronics", "power button bellcrank", "32056", (-20.0, -34.0, 260.0), 14, rotation(Y, 90))
        self.put("hub-and-electronics", "power button side axle", "4519", (-70.0, -34.0, 260.0), 0, axes(Z, Y, -X))
        self.put("hub-and-electronics", "power button side cap", "3713", (-110.0, -34.0, 260.0), 14, axes(Z, Y, -X))

        # 4. Front frame (V4 front-frame minus obsolete nose extension, plus centerline 88013 cradle)
        for p in self.v4.sections["front-frame"]:
            if not p.name.startswith("nose"):
                self.sections["front-frame"].append(p)
        # Centerline 88013 cradle anchored to front crossbeams (z=460, 480, 540)
        for side in (-1, 1):
            self.put("front-frame", f"88013 cradle side rail {side}", "32525", (side * 40.0, -40.0, 520.0), 72, I)
            self.pin("front-frame", f"88013 cradle front pin {side}", (side * 40.0, -30.0, 480.0), AXLE_DOWN, "42924")
            self.pin("front-frame", f"88013 cradle back pin {side}", (side * 40.0, -30.0, 560.0), AXLE_DOWN, "42924")
            self.put("front-frame", f"88013 cradle strut {side}", "32316", (side * 40.0, -10.0, 460.0), 72, BEAM_Y_HOLE_X)
            self.pin("front-frame", f"88013 mount pin {side}/500", (side * 30.0, -40.0, 500.0), I, "42924")
            self.pin("front-frame", f"88013 mount pin {side}/540", (side * 30.0, -40.0, 540.0), I, "42924")
        # Front bumper carrier beam ahead of front crossbeam (z=560..600)
        self.put("front-frame", "front bumper support beam", "32278", (0.0, 20.0, 580.0), 1, BEAM_X)
        for side in (-1, 1):
            self.put("front-frame", f"bumper extension rail {side}", "40490", (side * 60.0, 20.0, 520.0), 0, I)
            self.pin("front-frame", f"bumper ext pin {side}/460", (side * 60.0, 20.0, 460.0), AXLE_DOWN, "42924")
            self.pin("front-frame", f"bumper ext pin {side}/580", (side * 60.0, 20.0, 580.0), AXLE_DOWN, "42924")

    def _build_steering_and_column(self):
        # Keep V4 wheel-ends (with printed front hubcaps) and tie-link; omit V4 motor-mount tower
        mount_names = {p.name for p in self.axle.sections["motor-mount"]}
        for p in self.v4.sections["front-steering"]:
            if p.name in mount_names:
                continue
            if p.part == "35394.dat":
                p = replace(p, part="e6523148_v5.dat")
            self.sections["front-steering"].append(p)

        # Low tilted centerline 88013 motor (x=0) under the red hood
        self.put("front-steering", "88013 centerline steering motor", "22169", self.motor_origin, 72, self.motor_rot)
        # Motor shaft -> bevel gear -> vertical rack pinion -> U-joint -> steering wheel
        # Note: 3706/3707 axles extend along local +X; 6589/32270/10928 gears align along local +Y/+Z; 61903 U-joint along local +Z.
        self.put("front-steering", "steering primary shaft", "3706", self.motor_origin + 30.0 * self.motor_shaft_dir, 0, self.motor_rot @ rotation(Y, -90.0), "motor_shaft")
        self.put("front-steering", "steering horizontal 12T bevel", "6589", self.motor_origin + 32.0 * self.motor_shaft_dir, 71, self.motor_rot, "motor_shaft")
        # Vertical transfer shaft at (0, -78, 438) engaging tie_backbone (z=420, y=-80) via 12T spur + 1x4 rack
        self.put("front-steering", "steering vertical transfer axle", "3706", (0.0, -78.0, 438.0), 0, rotation(Z, 90.0), "vert_shaft")
        self.put("front-steering", "steering vertical 12T bevel", "32270", (0.0, -82.0, 440.0), 0, AXLE_DOWN, "vert_shaft")
        self.put("front-steering", "steering vertical rack pinion", "10928", (0.0, -80.0, 434.0), 72, AXLE_DOWN, "vert_shaft")
        self.put("front-steering", "steering vertical bearing", "6541", (0.0, -60.0, 438.0), 72, I)
        self.put("front-steering", "tie bar center rack", "3743", (0.0, -80.0, 420.0), 0, I, "tie")

        # Functional steering column from U-joint up to Mario's 2741 steering wheel
        col_x = X
        col_y = np.cross(self.col_dir, col_x)
        col_y /= np.linalg.norm(col_y)
        ujoint_rot = axes(col_x, col_y, self.col_dir)       # local +Z = col_dir
        axle_rot = axes(self.col_dir, col_y, -col_x)        # local +X = col_dir
        wheel_rot = axes(col_x, self.col_dir, -col_y)       # local +Y = col_dir
        self.put("steering-wheel-linkage", "steering column U-joint", "61903", self.ujoint_center, 71, ujoint_rot, "wheel_shaft")
        self.put("steering-wheel-linkage", "steering column axle 8M", "3707", self.ujoint_center + 0.56 * self.col_len * self.col_dir, 0, axle_rot, "wheel_shaft")
        collar_p = self.ujoint_center + 0.65 * self.col_len * self.col_dir
        self.put("steering-wheel-linkage", "steering column upper bearing collar", "6536", collar_p, 72, ujoint_rot)
        # Anchor bearing collar firmly down to front-frame rails at x=+-40, z=440 without poking above hood
        for side in (-1, 1):
            self.put("steering-wheel-linkage", f"column support tower {side}", "32524", (side * 40.0, -110.0, 440.0), 0, BEAM_Y_HOLE_X)
            self.pin("steering-wheel-linkage", f"column support base pin {side}", (side * 40.0, -40.0, 440.0), I, "42924")
        self.put("steering-wheel-linkage", "column support crossbar", "32525", (0.0, collar_p[1] + 18.0, 440.0), 0, BEAM_X)
        self.put("steering-wheel-linkage", "steering column cross pin", "61332", collar_p + np.array([0.0, 12.0, 0.0]), 0, axes(Z, Y, -X))
        # Original 2741 steering wheel rotated into column plane
        self.put("steering-wheel-linkage", "original 2741 steering wheel (functional)", "2741", self.wheel_target_p, 0, wheel_rot, "wheel_shaft")

    def _build_hood(self):
        # Reuse the FULL sculpted original red-front-hood (131 exterior pcs) shifted forward +75 Z, up -26 Y
        hood_shift = np.array([0.0, -26.0, 75.0])
        for p in self.stock_sections["red-front-hood"]:
            if "(#1425)" in p.name or "(#1433)" in p.name:
                continue
            self.sections["front-hood"].append(replace(p, p=p.p + hood_shift))
        # Extend the hood smoothly rearward along the exact -28.9 deg hood slope (L1419.r = rotation(X, -28.9))
        slope_r = rotation(X, -28.9)
        slope_rail_r = slope_r @ rotation(Y, 90)
        slope_back = np.array([0.0, -0.483, -0.875])
        base_rear = np.array([0.0, -136.5, 540.4])
        for idx, dist in enumerate((36.0, 72.0)):
            c_p = base_rear + dist * slope_back
            self.put("front-hood", f"hood ext center deck {idx}", "3032", c_p, 4, slope_r)
            for side in (-1, 1):
                self.put("front-hood", f"hood ext red flank {side}/{idx}", "3020", c_p + np.array([side * 50.0, 16.0, 0.0]), 4, slope_rail_r)
                self.put("front-hood", f"hood ext white rail {side}/{idx}", "3023", c_p + np.array([side * 70.0, 8.0, 0.0]), 15, slope_rail_r)
                self.put("front-hood", f"hood ext white tile {side}/{idx}", "3069b", c_p + np.array([side * 70.0, 0.0, 0.0]), 15, slope_rail_r)
        # Solid red lower hood cheek panels bridging smoothly down to white shoulders & front-frame
        for side in (-1, 1):
            for z_sk in (495.0, 535.0, 575.0):
                self.put("front-hood", f"hood lower skirt brick {side}/{z_sk:g}", "3001", (side * 65.0, -34.0, z_sk), 4, rotation(Y, 90))
        self.movable_service_parts.update(p.name for p in self.sections["front-hood"])

    def _build_bumper_and_shoulders(self):
        # Widen original blue-lower-bumper and white-front-shoulders smoothly around 184 mm front track
        # Shift forward +112 LDU to clear front wheel sweep (+-25 deg reaches z~565 at |x|>=155)
        z_shift = 112.0
        y_shift = -6.0
        widen_x = 26.0
        for sec_in, sec_out in (("blue-lower-bumper", "front-bumper-shoulders"), ("white-front-shoulders", "front-bumper-shoulders")):
            for p in self.stock_sections[sec_in]:
                dx = -widen_x if p.p[0] < -55.0 else (widen_x if p.p[0] > 55.0 else 0.0)
                self.sections[sec_out].append(replace(p, p=p.p + np.array([dx, y_shift, z_shift])))
        # Full-height blue bumper & white shoulder center bridge
        for side in (-1, 1):
            x = side * 45.0
            self.put("front-bumper-shoulders", f"bumper bridge brick {side}", "3001", (x, 18.0, 674.0), 1, I)
            self.put("front-bumper-shoulders", f"bumper bridge bow {side}", "15068", (x, 12.0, 699.0), 1, rotation(Y, 180))
            self.put("front-bumper-shoulders", f"shoulder bridge plate {side}", "3020", (x, -6.0, 629.0), 15, I)
            self.put("front-bumper-shoulders", f"shoulder bridge tile {side}", "3069b", (x, -14.0, 629.0), 15, I)
        self.put("front-bumper-shoulders", "bumper center undertray", "3032", (0.0, 38.0, 659.0), 1, I)

    def _build_side_pods(self):
        # Reuse FULL sculpted left-side-pod & right-side-pod shifted outboard +-28 LDU (clearing drive motors) and +10 Z
        for side, sec_in, sec_out in ((-1, "left-side-pod", "left-pod"), (1, "right-side-pod", "right-pod")):
            lbl = "left" if side < 0 else "right"
            for p in self.stock_sections[sec_in]:
                self.sections[sec_out].append(replace(p, p=p.p + np.array([side * 28.0, 2.0, 10.0])))
            # Flush fore & aft extensions clearing +-25 deg front wheel sweep & rear drive motors:
            r = rotation(Y, 90)
            for tag, z_ext in (("front-ext", 295.0), ("rear-ext", 95.0)):
                self.put(sec_out, f"{lbl} {tag} blue sill outer", "3009", (side * 218.0, 14.0, z_ext), 1, r)
                self.put(sec_out, f"{lbl} {tag} blue sill base", "3035", (side * 188.0, 38.0, z_ext), 1, r)
                self.put(sec_out, f"{lbl} {tag} white belt", "3009", (side * 208.0, -10.0, z_ext), 15, r)
                self.put(sec_out, f"{lbl} {tag} red deck", "3035", (side * 178.0, -26.0, z_ext), 4, r)
                self.put(sec_out, f"{lbl} {tag} red top bow", "15068", (side * 198.0, -42.0, z_ext), 4, rotation(Y, -90 * side))
                self.put(sec_out, f"{lbl} {tag} red slope", "11477", (side * 168.0, -42.0, z_ext), 4, rotation(Y, 90 * side))
            for z_br in (190.0, 270.0):
                self.put(sec_out, f"{lbl} pod chassis bridge {z_br:g}", "3020", (side * 140.0, 14.0, z_br), 0, I)

    def _build_cockpit_and_rear_engine(self):
        # 1. Cockpit & seat surround (reusing original black curved seat bolsters + backrest at Mario datum)
        for p in self.stock_sections["cockpit-and-seat"]:
            self.sections["cockpit"].append(replace(p, p=p.p + self.mario_offset))
        self.put("cockpit", "cockpit lower seat deck", "3029", (10.0, -58.0, 250.0), 0, I)
        self.put("cockpit", "cockpit forward floor plate", "3020", (0.0, -18.0, 385.0), 72, I)
        self.put("cockpit", "cockpit forward floor tile L", "3069b", (-20.0, -26.0, 385.0), 72, I)
        self.put("cockpit", "cockpit forward floor tile R", "3069b", (20.0, -26.0, 385.0), 72, I)
        for side in (-1, 1):
            for z in (220.0, 260.0):
                self.pin("cockpit", f"cockpit post pin {side}/{z:g}", (side * 100.0, -10.0, z), axes(-Y, X, Z), "89678")
                self.put("cockpit", f"cockpit post {side}/{z:g}", "3005", (side * 100.0, -34.0, z), 0, I)
                self.put("cockpit", f"cockpit shim {side}/{z:g}", "3024", (side * 100.0, -42.0, z), 0, I)
            self.put("cockpit", f"cockpit skirt wall {side}", "3009", (side * 110.0, -20.0, 220.0), 0, rotation(Y, 90))
            self.put("cockpit", f"cockpit bolster bridge {side}", "3004", (side * 120.0, -56.0, 120.0), 0, rotation(Y, 90))

        # 2. Rear engine housing (derived from original engine-housing shifted over V4 rear cages)
        #    Shift to z_offset=-42 (over rear_z=-80) and y_offset=-30 (cleanly above V4 motors)
        eng_shift = np.array([0.0, -30.0, -42.0])
        for p in self.stock_sections["engine-housing"]:
            moved = replace(p, p=p.p + eng_shift)
            self.sections["rear-engine"].append(moved)
            if abs(moved.p[0]) <= 50.0 and moved.p[1] <= -95.0 and -115.0 <= moved.p[2] <= -25.0:
                self.movable_service_parts.add(moved.name)
        # Forward engine cowling bridging smoothly from engine block (z=-42) up to Mario's seat backrest (z=+65)
        for z_fw in (-10.0, 30.0):
            self.put("rear-engine", f"engine forward deck {z_fw:g}", "3032", (0.0, -68.0, z_fw), 0, I)
            for side in (-1, 1):
                self.put("rear-engine", f"engine forward flank {side}/{z_fw:g}", "3001", (side * 85.0, -68.0, z_fw), 0, rotation(Y, 90))
                self.put("rear-engine", f"engine forward bow {side}/{z_fw:g}", "15068", (side * 85.0, -84.0, z_fw), 0, rotation(Y, -90 * side))
        # Side engine skirts, motor cage top covers, red rear brake hub housings, & flush rounded rear blue/white bumper
        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            self.put("rear-engine", f"{lbl} engine cheek skirt", "3009", (side * 145.0, -68.0, -50.0), 0, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} cage top cover", "3032", (side * 145.0, -62.0, 10.0), 0, I)
            self.put("rear-engine", f"{lbl} cage top slope", "15068", (side * 145.0, -78.0, 20.0), 0, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} engine rear fender red", "3001", (side * 195.0, -42.0, -80.0), 4, rotation(Y, 90))
            self.put("rear-engine", f"{lbl} engine rear fender slope", "15068", (side * 195.0, -58.0, -80.0), 4, rotation(Y, -90 * side))
            self.put("rear-engine", f"{lbl} rear valance white", "3020", (side * 70.0, -14.0, -135.0), 15, I)
            self.put("rear-engine", f"{lbl} rear valance blue", "3001", (side * 70.0, 2.0, -135.0), 1, I)
        self.put("rear-engine", "rear center valance blue", "3001", (0.0, 2.0, -135.0), 1, I)
        self.put("rear-engine", "rear center valance plate", "3020", (0.0, -14.0, -135.0), 15, I)

        # 3. Full-size original twin exhaust assemblies (repositioned symmetrically onto expanded rear engine)
        ex_z = -45.0
        ex_y = -24.0
        for p in self.stock_sections["exhaust-assemblies"]:
            dx = -28.0 if p.p[0] < -20.0 else (28.0 if p.p[0] > 20.0 else 0.0)
            self.sections["exhaust-assemblies"].append(replace(p, p=p.p + np.array([dx, ex_y, ex_z])))

    def _build_mario(self):
        for stock_sec, target_sec in (("mario-body", "mario-body"), ("mario-head", "mario-head"), ("mario-cap", "mario-cap")):
            for p in self.stock_sections[stock_sec]:
                self.sections[target_sec].append(replace(p, p=p.p + self.mario_offset))

    def flat(self, angle=0.0, wheel_spin=0.0, *, include_mario=True, include_body=True):
        """Return posed LDraw placement list at steering angle (deg) and wheel spin (deg)."""
        moved_axle = {p.name: p for p in self.axle.flat(angle, wheel_spin)}
        motion = self.link.motion(angle)
        # Mean wheel angle ~ command angle; pinion/wheel rotation matches right-turn = CW from Mario
        # Verify sign: angle > 0 (right turn) -> steering wheel turns +angle around col_dir (CW viewed from -col_dir)
        #Wait: col_dir points UP-BACK (-Z, -Y)! Looking from Mario forward is -col_dir!
        # Right-hand rule around -col_dir = CW viewed from Mario looking forward!
        # Let's rotate around (-col_dir) by +angle (so angle > 0 turns wheel CW from Mario's view!).
        wheel_turn_axis = -self.col_dir

        body_secs = {"front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies"}
        mario_secs = {"mario-body", "mario-head", "mario-cap"}

        out = []
        for sec, plist in self.sections.items():
            if not include_mario and sec in mario_secs:
                continue
            if not include_body and sec in body_secs:
                continue
            for p in plist:
                if sec == "front-steering" and p.name in moved_axle:
                    mp = moved_axle[p.name]
                    out.append(replace(mp, p=mp.p + self.front_shift, part=p.part, color=p.color))
                elif p.motion == "tie":
                    # Translate tie bar & rack with TrackAxle middle motion
                    pivot = np.array([0.0, 0.0, self.front_pivot_z - self.link.arm_rearward_ldu])
                    middle = (motion.left_end + motion.right_end) / 2.0
                    tie_delta = np.array([middle[0], 0.0, middle[1] + self.link.arm_rearward_ldu])
                    end_vec = (motion.right_end - motion.left_end) / self.link.tie_length_ldu
                    tie_mat = rotation(Y, math.degrees(math.atan2(-end_vec[1], end_vec[0])))
                    out.append(replace(p, p=pivot + tie_delta + tie_mat @ (p.p - pivot), r=tie_mat @ p.r))
                elif p.motion == "wheel_shaft":
                    rot = rotation(wheel_turn_axis, angle)
                    out.append(replace(p, p=self.ujoint_center + rot @ (p.p - self.ujoint_center), r=rot @ p.r))
                elif p.motion == "motor_shaft":
                    rot = rotation(-self.motor_shaft_dir, angle)
                    out.append(replace(p, p=self.motor_origin + rot @ (p.p - self.motor_origin), r=rot @ p.r))
                elif p.motion == "vert_shaft":
                    rot = rotation(Y, angle)
                    vc = np.array([0.0, p.p[1], 438.0])
                    out.append(replace(p, p=vc + rot @ (p.p - vc), r=rot @ p.r))
                else:
                    out.append(p)
        return out

    def export(self, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        sub_dir = out_dir / "subassemblies"
        sub_dir.mkdir(parents=True, exist_ok=True)
        write_mpd(out_dir / "72037-v5-concept.mpd", "LEGO 72037 RC V5 Milestone 1 Concept", self.sections)
        for name, plist in self.sections.items():
            lines = [f"0 {name} ({len(plist)} pcs)", f"0 Name: {name}.ldr"] + [p.line() for p in plist]
            (sub_dir / f"{name}.ldr").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    kart = V5Kart()
    out = Path("models/72037-rc-v5-m1")
    kart.export(out)
    print("V5Kart section counts:")
    total = 0
    for k, v in kart.sections.items():
        print(f"  {k:28s}: {len(v):4d} pcs")
        total += len(v)
    print(f"Total placements: {total}")
