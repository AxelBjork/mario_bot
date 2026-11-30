"""Parametric Technic RC revision. Coordinates are LDraw units, with +Y down."""
from dataclasses import dataclass
import math

import numpy as np

from design import (AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, BEAM_Z_HOLE_X, BLACK, BLUE, DARK, GREY,
                    PIVOT_KNUCKLE, SOCKET_DOWN, Kart, vector)
from geometry import I, X, Y, Z, Placement, axes, rotation


@dataclass(frozen=True)
class Ratio:
    label: str
    teeth: tuple
    parts: tuple
    phase: float


RATIOS = {
    "8-24": Ratio("8-24", (8, 24), ("10928", "3648b"), 7.5),
    "12-20": Ratio("12-20", (12, 20), ("69778", "69779"), 9),
}


class TechnicKart(Kart):
    """Revision geometry. The previous prototype remains independently generatable."""

    front_pivot_x = 140
    front_pivot_z = 500
    drive_x = 80
    rear_wheel_x = 260
    rear_bearings = (160, 200, 220)
    gear_x = 180
    steer_limit = 25

    def __init__(self, library, ratio="8-24"):
        self.ratio = RATIOS[ratio]
        self.spur_teeth = self.ratio.teeth
        self.integrated_pins = []
        self.rack_z = self.front_pivot_z + 40
        self.motor_z = self.rack_z - 40
        self.rack_travel = 17.0
        super().__init__(library)

    def pin(self, section, name, xyz, matrix=I, part="61332", motion=""):
        return self.add(section, name, part, BLUE if part == "42924" else BLACK, xyz, matrix, motion)

    def make_floor(self):
        section = "technic-chassis"
        for side in (-1, 1):
            x = side * 100
            self.add(section, f"longitudinal rail {side}", "32278", BLACK, (x, 20, 300))
            self.add(section, f"upper side rail {side}", "40490", DARK, (x, 0, 260))
            self.add(section, f"90-degree rear chassis joint {side}", "39793", DARK, (x, 40, 220))
            for z in (200, 260, 280, 320):
                self.pin(section, f"longitudinal splice pin {side}/{z}", (x, 10, z), AXLE_DOWN)
            for z in (200, 240):
                self.pin(section, f"rear chassis face pin {side}/{z}", (side * 130, 40, z))
            for z in (180, 220, 340):
                self.pin(section, f"lower chassis joint pin {side}/{z}", (x, 30, z), AXLE_DOWN)
        for z in (180, 340):
            self.add(section, f"pinned transverse crossmember {z}", "32525", DARK,
                     (0, 40, z), BEAM_X)

    def make_rear(self, side):
        section = "drive-left" if side < 0 else "drive-right"
        def add(label, part, x, y, z, matrix=I, color=DARK, motion=""):
            return self.add(section, f"{section} {label}", part, color, (side * x, y, z), matrix, motion)

        motor_matrix = axes(Z, -side * Y, side * X)
        motor = add("motor", "t1190c01", self.drive_x, 0, 0, motor_matrix, GREY)
        outward = [p for p, axis, _ in self.motor_mounts if p[2] > 0 and abs(axis[2]) > .9]
        mount_x = float(self.drive_x + outward[0][2] + 20)
        for y in (-40, 40):
            add(f"motor rail {y}", "40490", mount_x, y, 60, BEAM_Z_HOLE_X)
            add(f"gearbox cage rail {y}", "32525" if y < 0 else "32278", mount_x + 20, y,
                40 if y < 0 else 80, BEAM_Z_HOLE_X)
            for index, local in enumerate(p for p in outward if np.isclose((motor.r @ p)[1], y)):
                hole = motor.p + motor.r @ local
                pin = self.pin(section, f"{section} motor pin {y}/{index}", hole + side * 20 * X, part="42924")
                self.motor_brackets.append((motor, pin, hole))
        add("motor cage exit rail", "32316", mount_x, 40, 200, BEAM_Z_HOLE_X)
        for z in (160, 180, 220):
            self.pin(section, f"{section} cage exit pin {z}", (side * 150, 40, z))
        for x in self.rear_bearings[:2]:
            add(f"bearing rail {x}", "41239", x, 0, -60, BEAM_Z_HOLE_X, BLACK)
        add("outer bearing T", "60484", self.rear_bearings[-1], -40, -60, axes(Z, X, Y), BLACK)
        add("outer bearing vertical spacer", "43857", 200, -30, -60, BEAM_Y_HOLE_X)
        add("upper bearing web", "32523", 180, -40, -40, BEAM_Z_HOLE_X)
        self.pin(section, f"{section} outer bearing round pin", (side * 210, 0, -60))
        self.pin(section, f"{section} outer bearing brace pin", (side * 200, -40, -60),
                 part="42924")
        self.pin(section, f"{section} outer bearing brace lower pin", (side * 210, -20, -60))
        self.pin(section, f"{section} outer bearing inner web pin", (side * 170, -40, -40))
        add("rear gearbox cross tie spacer", "32523", 180, 0, -160, BEAM_Z_HOLE_X)
        for z in (-160, -140):
            self.pin(section, f"{section} gearbox rear cross tie {z}", (side * 180, 0, z), part="42924")
        for z in (40, 60):
            add(f"box vertical web {z}", "32316", 180, 0, z, BEAM_Y_HOLE_X)
            for y in (-40, 40):
                self.pin(section, f"{section} web pin {y}/{z}", (side * 170, y, z))
            self.pin(section, f"{section} gearbox front cross tie {z}", (side * 180, 0, z),
                     part="42924")

        axis = axes(-side * Z, Y, side * X)
        spin = rotation(X, self.ratio.phase)
        for label, part, x, color in (
            ("input axle", "3706", self.gear_x, BLACK), ("input thrust inner", "32123b", 145, GREY),
            ("pinion", self.ratio.parts[0], self.gear_x, DARK if self.ratio.label == "8-24" else BLUE),
            ("input outer collar", "32123b", 235, GREY),
        ):
            add(label, part, x, 0, self.drive_z, I if label == "input axle" else axis, color)
        for label, part, x, color in (
            ("wheel axle", "3708", 204.5, BLACK), ("wheel inner collar", "32123b", 145, GREY),
            ("driven gear", self.ratio.parts[1], self.gear_x, DARK if self.ratio.label == "8-24" else 321),
            ("wheel outer collar", "32123b", 235, GREY), ("wheel cap thrust collar", "3713", 290, GREY),
            ("rim", "15038", self.rear_wheel_x + 3, BLACK), ("tyre", "44771", self.rear_wheel_x, 256),
        ):
            add(label, part, x, 0, self.rear_z, spin @ (I if label == "wheel axle" else axis), color)
        cap_axis = spin @ axes(Y, -side * X, side * Z)
        add("rear hubcap adapter", "6143", 324, 0, self.rear_z, cap_axis, DARK)
        add("stock rear hubcap (plain CAD geometry)", "44375b", 332, 0, self.rear_z, cap_axis, 14)

    def make_hub_and_seat(self):
        section = "hub-and-seat"
        hub = self.add(section, "BuWizz hub", "t1116c01", BLACK, (10, -42, 260))
        self.stock_seat_surface = vector(10, -74, 270)
        for z in (180, 340):
            for side in (-1, 1):
                self.add(section, f"hub dock {side}/{z}", "32523", DARK, (10 + side * 50, 0, z),
                         BEAM_Z_HOLE_X)
                hole = next(hub.p + hub.r @ p for p, _, _ in self.hub_mounts
                            if np.isclose((hub.p + hub.r @ p)[2], z) and np.sign(p[0]) == side)
                pin = self.pin(section, f"hub pin {side}/{z}", hole + side * 10 * X)
                self.hub_brackets.append((hub, pin, hole))
                xx = 10 + side * 70
                self.add(section, f"hub dock fork {side}/{z}", "32523", DARK, (xx, 20, z))
                for dz in (-20, 20):
                    connector = self.add(section, f"hub dock angle pin {side}/{z + dz}", "15100",
                                         BLACK, (xx, 0, z + dz), rotation(Y, 180) if side == 1 else I)
                    self.integrated_pins.append(connector.name)
                    self.pin(section, f"hub dock fork pin {side}/{z + dz}", (xx, 10, z + dz),
                             AXLE_DOWN)
                self.pin(section, f"hub dock crossmember pin {side}/{z}", (xx, 30, z), AXLE_DOWN)
        for side in (-1, 1):
            for z in (240, 300):
                x = side * 100
                self.add(section, f"seat stud pin {side}/{z}", "89678", BLACK, (x, -10, z),
                         axes(-Y, X, Z))
                for y in (-34, -58):
                    self.add(section, f"seat stack brick {side}/{z}/{y}", "3005", BLACK, (x, y, z))
        self.add(section, "seat transverse studded plate", "3029", DARK, (10, -66, 270))
        self.add(section, "removable 6x4 seat deck", "3032", BLACK, self.stock_seat_surface)

    def make_front_frame(self):
        section = "front-frame"
        z = self.front_pivot_z
        for level, y in (("lower", 40), ("upper", 0)):
            self.add(section, f"{level} kingpin crossbeam", "32278", DARK, (0, y, z), BEAM_X)
        for side in (-1, 1):
            x = side * 100
            self.add(section, f"front lower rail {side}", "32523", BLACK, (x, 40, z - 60))
            self.add(section, f"front rail extension {side}", "32523", BLACK, (x, 20, z - 20))
            self.add(section, f"narrow nose rail {side}", "32316", BLACK, (side * 80, 20, z + 40))
            self.pin(section, f"narrow nose kingpin splice {side}", (side * 80, 20, z),
                     AXLE_DOWN, "42924")
            self.add(section, f"front rail overlay {side}", "32316", DARK, (x, 0, z - 60))
            self.pin(section, f"front splice pin {side}", (x, 10, z - 100), AXLE_DOWN)
            for station in (z - 80, z - 60):
                self.pin(section, f"front bridge pin {side}/{station}", (x, 20, station), AXLE_DOWN, "42924")
            self.pin(section, f"front extension splice {side}", (x, 10, z - 40), AXLE_DOWN)
            self.pin(section, f"rear motor support side pin {side}", (x, 30, z - 20), AXLE_DOWN)
            self.pin(section, f"kingpin bridge through-pin {side}", (x, 20, z), AXLE_DOWN, "42924")

        for x in (-60, 60):
            for dz in (-20, 20):
                if dz == -20:
                    guide = self.add(section, f"rack side guide {x}/{dz}", "15100", DARK,
                                     (x, -20, self.rack_z + dz), I if x < 0 else rotation(Y, 180))
                    self.integrated_pins.append(guide.name)
                else:
                    self.add(section, f"rack side guide {x}/{dz}", "18654", DARK,
                             (x, -20, self.rack_z + dz))
                self.pin(section, f"rack side guide pin {x}/{dz}", (x, -10, self.rack_z + dz),
                         AXLE_DOWN)
            side = 1 if x > 0 else -1
            self.add(section, f"steering motor side rail {side}", "32523", DARK,
                     (side * 40, -20, self.motor_z), BEAM_Z_HOLE_X)
            self.pin(section, f"steering motor mount pin {side}", (side * 30, -20, self.motor_z))
            angle_pin = self.add(section, f"steering motor rear mount {side}", "15100", DARK,
                                 (x, -20, self.motor_z - 20), I if x < 0 else rotation(Y, 180))
            self.integrated_pins.append(angle_pin.name)
            self.pin(section, f"steering motor rear mount pin {side}", (x, -10, self.motor_z - 20),
                     AXLE_DOWN)
        self.add(section, "rear steering motor support", "40490", DARK,
                 (0, 0, self.motor_z - 20), BEAM_X)
        self.add(section, "rear motor support lower crossbeam", "40490", DARK,
                 (0, 20, self.motor_z - 20), BEAM_X)
        self.add(section, "rear motor support bottom crossbeam", "32525", DARK,
                 (0, 40, self.motor_z - 20), BEAM_X)
        for x in (-80, 80):
            self.pin(section, f"rear motor support attachment {x}", (x, 20, self.motor_z - 20),
                     AXLE_DOWN, "42924")
        for dz in (-20, 20):
            self.add(section, f"rack guide transverse support {dz}", "40490", DARK,
                     (0, 0, self.rack_z + dz), BEAM_X)
            for x in (-80, 80):
                self.pin(section, f"rack guide support pin {x}/{dz}", (x, 10, self.rack_z + dz),
                         AXLE_DOWN)
        self.add(section, "pinion front brace crossmember", "40490", DARK,
                 (0, 0, self.rack_z + 40), BEAM_X)
        for side in (-1, 1):
            self.pin(section, f"front brace crossmember pin {side}",
                     (side * 80, 10, self.rack_z + 40), AXLE_DOWN)
        # Outboard bumper stop pegs are fixed by their vertical stud-grid bores.
        self.add(section, "rack tray", "32525", DARK, (0, 0, self.rack_z), BEAM_X)
        for side in (-1, 1):
            self.add(section, f"rack end stop block {side}", "18654", DARK,
                     (side * 100, -20, self.rack_z))
            self.pin(section, f"rack end stop pin {side}", (side * 100, -10, self.rack_z), AXLE_DOWN)
            self.pin(section, f"rack tray pin {side}", (side * 80, 10, self.rack_z), AXLE_DOWN)

    def make_steering(self):
        section = "front-steering"
        z = self.front_pivot_z
        rz = self.rack_z
        self.front_y = 20
        motor_matrix = rotation(Y, 180)
        self.add(section, "Powered Up steering motor", "22169", DARK, (0, -40, self.motor_z),
                 motor_matrix)
        self.add(section, "rack drive pinion", "69778", BLUE, (0, -40, rz), I, "pinion")
        self.add(section, "rack drive axle", "3706", BLACK, (0, -40, rz + 10),
                 axes(Z, Y, -X), "pinion")
        self.add(section, "rack pinion front bearing", "32523", DARK, (0, -40, rz + 20),
                 PIVOT_KNUCKLE)
        for side in (-1, 1):
            x = side * 20
            bearing_brace = self.add(section, f"pinion bearing right-angle support {side}", "15100",
                                     DARK, (x, -40, rz + 40), rotation(Y, 90))
            self.integrated_pins.append(bearing_brace.name)
            self.add(section, f"pinion bearing support spacer {side}", "18654", DARK,
                     (x, -20, rz + 40))
            self.pin(section, f"pinion bearing support pin {side}", (x, -20, rz + 40),
                     AXLE_DOWN, "42924")
        self.add(section, "rack pinion front retainer", "32123b", GREY, (0, -40, rz + 35), I,
                 "pinion")
        self.add(section, "rack cross slide", "87761", BLACK, (0, -20, rz), I, "rack")
        for side, label in ((-1, "left"), (1, "right")):
            x = side * self.front_pivot_x
            motion = label
            self.add(section, f"{label} steering knuckle", "42003", DARK, (x, 20, z + 20),
                     PIVOT_KNUCKLE, motion)
            self.add(section, f"{label} short kingpin", "32073", BLACK, (x, 10.5, z), AXLE_DOWN, motion)
            self.add(section, f"{label} lower kingpin collar", "32123b", GREY, (x, 55, z),
                     SOCKET_DOWN, motion)
            self.add(section, f"{label} upper kingpin collar", "32123b", GREY, (x, -35, z),
                     SOCKET_DOWN, motion)
            for y in (-25, -15):
                self.add(section, f"{label} steering arm {y}", "6632", BLACK, (x, y, z), I, motion)
            self.add(section, f"{label} tie outer pin", "4519", GREY, (x, -30, rz),
                     AXLE_DOWN, motion)
            for y in (-55, -5):
                self.add(section, f"{label} tie axle collar {y}", "32123b", GREY,
                         (x, y, rz), SOCKET_DOWN, motion)
            self.pin(section, f"{label} tie inner pin", (side * 60, -30, rz), AXLE_DOWN, "3673", "rack")
            self.add(section, f"{label} tie rod", "32316", BLACK, (side * 100, -40, rz),
                     BEAM_X, f"tie-{label}")
            wheel_axis = axes(-side * Z, Y, side * X)
            for name, part, wx, color in (
                ("spindle", "44294", 194.5, BLACK), ("spindle inner collar", "32123b", 125, GREY),
                ("spindle inner spacer", "3713", 160, GREY),
                ("front rim", "56908", 190, BLACK), ("front tyre", "41897", 190, 256),
                ("front cap thrust collar", "3713", 220, GREY),
            ):
                self.add(section, f"{label} {name}", part, color, (side * wx, 20, z + 20),
                         I if name == "spindle" else wheel_axis, motion)
            cap_axis = axes(Y, -side * X, side * Z)
            self.add(section, f"{label} front hubcap adapter", "6143", DARK, (side * 254, 20, z + 20),
                     cap_axis, motion)
            self.add(section, f"{label} stock front hubcap (plain CAD geometry)", "35394", 14,
                     (side * 270, 20, z + 20), cap_axis, motion)

    def make_trim(self):
        section = "secondary-trim"
        z = self.front_pivot_z
        for x in (-50, 50):
            self.add(section, f"running skid {x}", "32449", DARK, (x, 55, z), BEAM_X)
        for x in (-80, -20, 20, 80):
            self.add(section, f"running skid studless axle {x}", "32062", BLACK,
                     (x, 40, z), AXLE_DOWN)


    def linkage(self, travel):
        """Closed planar linkage. Each pin joins two 40/80 LDU arms."""
        result = {}
        for side in (-1, 1):
            anchor = side * self.front_pivot_x
            slider = side * 60 + travel
            # Select the continuous branch with the arms pointing forward.
            dx = slider - anchor
            dz = 40
            distance = math.hypot(dx, dz)
            projection = (40 ** 2 + distance ** 2 - 80 ** 2) / (2 * distance)
            cross = math.sqrt(max(0., 40 ** 2 - projection ** 2))
            arm = (projection * np.array([dx, dz])
                   + side * cross * np.array([dz, -dx])) / distance
            wheel_angle = math.degrees(math.atan2(*arm))
            result[side] = (wheel_angle, np.array([anchor + arm[0], self.front_pivot_z + arm[1]]))
        return result

    def flat(self, angle=0):
        # For the exporter, a requested nominal angle becomes a rack command.
        return self.at_travel(self.rack_travel * angle / self.steer_limit)

    def at_travel(self, travel):
        if travel == 0:
            return [p for group in self.sections.values() for p in group]
        linkage = self.linkage(travel)
        result = []
        for group in self.sections.values():
            for p in group:
                if p.motion in ("left", "right"):
                    side = 1 if p.motion == "right" else -1
                    result.append(p.turned(vector(side * self.front_pivot_x, 0, self.front_pivot_z),
                                           linkage[side][0]))
                elif p.motion == "rack":
                    result.append(Placement(p.name, p.part, p.color, p.p + travel * X, p.r, p.motion))
                elif p.motion == "pinion":
                    result.append(Placement(p.name, p.part, p.color, p.p,
                                            rotation(Z, -travel * 360 / (8 * 12)) @ p.r, p.motion))
                elif p.motion.startswith("tie-"):
                    side = 1 if p.motion.endswith("right") else -1
                    end = linkage[side][1]
                    start = np.array([side * 60 + travel, self.rack_z])
                    delta = (end - start) * side
                    yaw = math.degrees(math.atan2(-delta[1], delta[0]))
                    center = (start + end) / 2
                    result.append(Placement(p.name, p.part, p.color, vector(center[0], p.p[1], center[1]),
                                            rotation(Y, yaw) @ p.r, p.motion))
                else:
                    result.append(p)
        return result
