"""Parametric 72037 replacement chassis. Dimensions are LDraw units (+Y down)."""
from collections import defaultdict

import numpy as np

from geometry import I, X, Y, Z, Placement, axes, rotation

BLACK, BLUE, RED, YELLOW, TAN, GREY, DARK = 0, 1, 4, 14, 19, 71, 72
ALONG_Z = axes(Z, Y, -X)
BEAM_X = axes(-Z, Y, X)
BEAM_Y_HOLE_X = axes(Z, X, Y)
BEAM_Z_HOLE_X = axes(-Y, X, Z)
AXLE_DOWN = axes(Y, -X, Z)
SOCKET_DOWN = axes(X, -Z, Y)
PEG_DOWN = AXLE_DOWN
PIVOT_KNUCKLE = axes(Y, Z, X)
STEERING_MOTOR = axes(X, Z, -Y)


def vector(*coordinates):
    return np.array(coordinates, dtype=float)


def named_holes(library, part, primitive, through):
    return [(p, r[:, 1], path) for p, r, path in
            library.references(part, lambda name: name == primitive)
            if through(path)]


class Kart:
    """The geometry used by the MPD exporter, instructions, BOM, and validation."""

    drive_x = 70
    front_pivot_x = 120
    front_pivot_z = 420
    steer_limit = 13
    gear_pitch_radius_per_tooth = 1.25
    spur_teeth = (8, 24)

    def __init__(self, library):
        self.lib = library
        self.sections = defaultdict(list)
        self.stock_seat_surface = vector(0, -58, 240)
        self.motor_outputs = named_holes(library, "t1190c01.dat", "axlehole.dat",
                                         lambda path: path == ("991.dat", "axlehole.dat"))
        self.motor_mounts = named_holes(library, "t1190c01.dat", "connhol3.dat",
                                        lambda path: "s/t1190s01.dat" in path)
        self.hub_mounts = named_holes(library, "t1116c01.dat", "connhol3.dat",
                                      lambda path: "s/t1119s01.dat" in path)
        self.steer_mounts = named_holes(library, "22169.dat", "connhol3.dat",
                                        lambda path: len(path) == 3 and "u9479.dat" in path)
        self.steer_outputs = named_holes(library, "22169.dat", "axlehole.dat",
                                         lambda path: "47157.dat" in path)
        self.drive_output = min(self.motor_outputs, key=lambda item: item[0][0])
        self.drive_z = self.drive_output[0][0]
        self.rear_z = self.drive_z - sum(self.spur_teeth) * self.gear_pitch_radius_per_tooth
        rear_min, rear_max = library.bounds("44771.dat")
        front_min, front_max = library.bounds("41897.dat")
        self.front_y = round((rear_max[0] - rear_min[0] - front_max[0] + front_min[0]) / 2)
        self.front_wheel_z = self.front_pivot_z + 20
        self.motor_brackets = []
        self.hub_brackets = []
        self.make_floor()
        self.make_rear(-1)
        self.make_rear(1)
        self.make_hub_and_seat()
        self.make_front_frame()
        self.make_steering()
        self.make_trim()
        self.add("stock-mario-interface", "Mario bottom plate (stock step 419)", "3032", DARK,
                 self.stock_seat_surface - 8 * Y)

    def add(self, section, name, part, color, xyz, matrix=I, motion=""):
        instance = Placement(name, part + ".dat", color, np.asarray(xyz, dtype=float), matrix, motion)
        self.sections[section].append(instance)
        return instance

    def make_floor(self):
        section = "floor"
        for side, label in [(-1, "left"), (1, "right")]:
            self.add(section, f"rear floor {label}", "3029", DARK, (side * 160, 54, 20), ALONG_Z)
        for z in (-60, 20, 100):
            self.add(section, f"rear floor {z}", "3029", DARK, (0, 54, z))
        for z in (-20, 140):
            self.add(section, f"underbrace {z}", "92438", BLACK, (0, 62, z))
        for z in (200, 320):
            self.add(section, f"front floor {z}", "3036", DARK, (0, 54, z))
        self.add(section, "nose floor", "3032", DARK, (0, 54, 440), ALONG_Z)
        self.add(section, "front reinforcing plate", "3029", BLACK, (0, 62, 340), ALONG_Z)
        for x in (-80, 80):
            self.add(section, f"front floor outrigger {x}", "3031", BLACK, (x, 62, 360))
            self.add(section, f"front floor edge {x}", "3710", DARK, (x * 1.125, 54, 360), ALONG_Z)
            self.add(section, f"front floor fill {x}", "3024", DARK, (x * .875, 54, 390))

    def make_rear(self, side):
        section = "drive-left" if side < 0 else "drive-right"
        m = axes(Z, -side * Y, side * X)
        motor = self.add(section, f"{section} motor", "t1190c01", GREY, (side * self.drive_x, 0, 0), m)
        outward_mounts = [(p, axis, path) for p, axis, path in self.motor_mounts
                          if p[2] > 0 and abs(axis[2]) > .9]
        bracket_x = self.drive_x + outward_mounts[0][0][2] + 20
        for y in (-40, 40):
            holes = [motor.p + motor.r @ local for local, _, _ in outward_mounts
                     if np.isclose((motor.r @ local)[1], y)]
            self.add(section, f"{section} motor rail {y}", "40490", BLACK,
                     (side * bracket_x, y, 60), BEAM_Z_HOLE_X)
            for index, hole in enumerate(holes, start=1):
                pin_position = hole + side * 10 * X
                pin = self.add(section, f"{section} motor pin {y}/{index}", "61332", BLACK, pin_position)
                self.motor_brackets.append((motor, pin, hole))
        self.add(section, f"{section} floor anchor", "3894", BLACK,
                 (side * (bracket_x + 40), 30, 60), ALONG_Z)
        for z in (40, 80):
            self.add(section, f"{section} rail brace {z}", "32316", DARK,
                     (side * (bracket_x + 20), 0, z), BEAM_Y_HOLE_X)
            self.add(section, f"{section} upper brace pin {z}", "61332", BLACK,
                     (side * (bracket_x + 10), -40, z))
            self.add(section, f"{section} lower triple brace pin {z}", "42924", BLUE,
                     (side * (bracket_x + 20), 40, z), I if side > 0 else rotation(Y, 180))

        gear_x = bracket_x + 40
        for x in (gear_x - 20, gear_x + 20):
            for part, y in (("3710", 46), ("3710", 38), ("3010", 14), ("3701", -10)):
                self.add(section, f"{section} bearing tower {x}/{y}", part, DARK,
                         (side * x, y, (self.rear_z + self.drive_z) / 2), ALONG_Z)

        for z in (self.rear_z - 10, self.drive_z + 10):
            for x in (gear_x - 20, gear_x + 20):
                self.add(section, f"{section} gear bridge pedestal {x}/{z}", "3005", DARK,
                         (side * x, -34, z))
            self.add(section, f"{section} gear bridge {z}", "3623", DARK, (side * gear_x, -42, z))

        axis = axes(-side * Z, Y, side * X)
        wheel_phase = rotation(X, 7.5)
        wheel_axis = wheel_phase @ axis
        outer_adapter_x = gear_x + 108
        wheel_axle_x = outer_adapter_x - self.lib.bounds("3707.dat")[1][0]
        for part, name, x, z, color in (
            ("3706", "input axle", gear_x - 10, self.drive_z, BLACK),
            ("32123b", "input inner collar", gear_x - 35, self.drive_z, GREY),
            ("10928", "8 tooth pinion", gear_x, self.drive_z, DARK),
            ("3713", "input outer collar", gear_x + 40, self.drive_z, GREY),
            ("3707", "wheel axle", wheel_axle_x, self.rear_z, BLACK),
            ("32123b", "wheel inboard collar", gear_x - 35, self.rear_z, GREY),
            ("3648b", "24 tooth gear", gear_x, self.rear_z, GREY),
            ("3713", "wheel outer spacer", gear_x + 40, self.rear_z, GREY),
            ("32123b", "wheel spacer half", gear_x + 55, self.rear_z, GREY),
            ("3713", "wheel hubcap spacer", gear_x + 90, self.rear_z, GREY),
        ):
            matrix = I if "axle" in name else axis
            if z == self.rear_z:
                matrix = wheel_phase @ matrix
            self.add(section, f"{section} {name}", part, color, (side * x, 0, z), matrix)

        wheel_center = (side * (gear_x + 83), 0, self.rear_z)
        self.add(section, f"{section} rim", "15038", BLACK, wheel_center, wheel_axis)
        self.add(section, f"{section} tyre", "44771", 256,
                 wheel_center - 3 * wheel_axis[:, 2], wheel_axis)
        hubcap_axis = wheel_phase @ axes(Y, -side * X, side * Z)
        self.add(section, f"{section} rear hubcap adapter", "4032b", GREY,
                 (side * outer_adapter_x, 0, self.rear_z), hubcap_axis)
        self.add(section, f"{section} stock rear hubcap (plain CAD geometry)", "44375b", YELLOW,
                 (side * (outer_adapter_x + 8), 0, self.rear_z), hubcap_axis)

    def make_hub_and_seat(self):
        section = "hub-and-seat"
        hub = self.add(section, "BuWizz hub", "t1116c01", BLACK, (0, -26, 260))
        for side in (-1, 1):
            for part, y, z in (
                ("3004", 30, 180), ("3700", 6, 180), ("3004", 30, 340), ("3700", 6, 340),
                ("3010", 30, 240), ("3010", 6, 240), ("3010", -18, 240),
                ("3010", -42, 240), ("3710", -50, 240),
            ):
                self.add(section, f"hub-side {side} {y}/{z}", part, DARK,
                         (side * 50, y, z), ALONG_Z)
            for point, _, _ in self.hub_mounts:
                if np.sign(point[0]) != side:
                    continue
                hole = hub.p + hub.r @ point
                pin = self.add(section, f"hub pin {side}/{hole[2]}", "61332", BLACK, hole + side * 10 * X)
                self.hub_brackets.append((hub, pin, hole))
        self.add(section, "removable 6x4 seat deck", "3032", BLACK, self.stock_seat_surface)

    def make_front_frame(self):
        section = "steering-frame"
        z = self.front_pivot_z
        for level, y in (("bottom", 40), ("top", -10), ("motor", -70)):
            self.add(section, f"{level} front crossbeam", "41239", DARK, (0, y, z), BEAM_X)
        for x in (-80, 80):
            self.add(section, f"steering anchor {x}", "39789", YELLOW, (x, 30, z - 60), ALONG_Z)
            self.add(section, f"fore-aft anchor beam {x}", "32316", BLACK, (x, 10, z - 40))
            for dz in (-80, -40):
                self.add(section, f"anchor tile {x}/{dz}", "15535", BLACK, (x, 22, z + dz))
                self.add(section, f"anchor axle {x}/{dz}", "4519", GREY, (x, 20, z + dz), AXLE_DOWN)
                self.add(section, f"anchor half bush {x}/{dz}", "32123b", GREY,
                         (x, -5, z + dz), SOCKET_DOWN)
            self.add(section, f"motor bridge and anchor axle {x}", "3707", BLACK,
                     (x, -15, z), AXLE_DOWN)
            for y in (25, 55):
                self.add(section, f"anchor column spacer {x}/{y}", "32123b", GREY,
                         (x, y, z), SOCKET_DOWN)
        for x in (-60, 60):
            self.add(section, f"crossbeam column axle {x}", "32073", BLACK, (x, 15, z), AXLE_DOWN)
            for part, y in (("32123b", -25), ("3713", 10), ("32123b", 25), ("32123b", 55)):
                self.add(section, f"crossbeam spacer {x}/{y}", part, GREY, (x, y, z), SOCKET_DOWN)
        for x in (-80, -40, 40, 80):
            if abs(x) == 40:
                self.add(section, f"motor bridge axle {x}", "32073", BLACK, (x, -40, z), AXLE_DOWN)
                self.add(section, f"motor bridge spacer {x}/5", "32123b", GREY, (x, 5, z), SOCKET_DOWN)
            for part, y in (("32123b", -85), ("3713", -50), ("3713", -30)):
                self.add(section, f"motor bridge spacer {x}/{y}", part, GREY, (x, y, z), SOCKET_DOWN)
        self.add(section, "steering stop brace", "32316", BLACK, (0, 30, z - 40), BEAM_X)
        for x in (-20, 20):
            self.add(section, f"steering stop brace pin {x}", "61332", BLACK,
                     (x, 20, z - 40), PEG_DOWN)
            self.add(section, f"steering stop arm {x}", "32523", DARK, (x, 10, z - 20))
            self.add(section, f"stop arm fixing pin {x}", "61332", BLACK, (x, 0, z), PEG_DOWN)
            self.add(section, f"stop post {x}", "3673", GREY, (x, 0, z - 20), PEG_DOWN)

    def make_steering(self):
        section = "steering-linkage"
        z = self.front_pivot_z
        motor = self.add(section, "Powered Up steering motor", "22169", DARK, (0, -90, z), STEERING_MOTOR)
        for p, axis, _ in self.steer_mounts:
            if abs(p[0]) == 20 and abs(axis[2]) > .9:
                point = motor.p + motor.r @ (p - 10 * Z)
                self.add(section, f"steering motor pin {point[0]}", "61332", BLACK, point, PEG_DOWN)
        self.add(section, "steering motor transfer axle", "32073", BLACK, (0, -50, z), AXLE_DOWN,
                 "center")
        self.add(section, "steering crank and stop lever", "7229", BLACK, (0, -30, z), I, "center")
        self.add(section, "moving stop pin", "3673", GREY, (0, -20, z - 20), PEG_DOWN, "center")
        self.add(section, "continuous tie bar", "41239", DARK, (0, -50, z + 20), BEAM_X, "tie")
        for x in (-self.front_pivot_x, 0, self.front_pivot_x):
            motion = "center" if x == 0 else ("left" if x < 0 else "right")
            self.add(section, f"tie bar pin {x}", "3673", GREY, (x, -40, z + 20), PEG_DOWN, motion)
            if x == 0:
                continue
            side = 1 if x > 0 else -1
            self.add(section, f"{motion} steering crank", "60483", DARK, (x, -30, z), I, motion)
            self.add(section, f"{motion} kingpin", "3706", BLACK, (x, 10, z), AXLE_DOWN, motion)
            self.add(section, f"{motion} kingpin upper collar", "32123b", GREY,
                     (x, -45, z), SOCKET_DOWN, motion)
            self.add(section, f"{motion} kingpin collar", "32123b", GREY, (x, 55, z), SOCKET_DOWN, motion)
            self.add(section, f"{motion} knuckle", "42003", DARK, (x, self.front_y, z + 20),
                     PIVOT_KNUCKLE, motion)
            matrix = axes(-side * Z, Y, side * X)
            for part, name, collar_x, color in (
                ("3706", "front spindle", 160, BLACK),
                ("32123b", "spindle inner collar", 105, GREY),
                ("3713", "spindle spacer inboard", 140, GREY),
                ("3713", "spindle spacer outboard", 160, GREY),
                ("3713", "front hubcap spacer", 200, GREY),
                ("56908", "front rim", 190, BLACK),
                ("41897", "front tyre", 190, 256),
            ):
                self.add(section, f"{motion} {name}", part, color,
                         (side * collar_x, self.front_y, z + 20),
                         I if name == "front spindle" else matrix, motion)
            hubcap_axis = axes(Y, -side * X, side * Z)
            self.add(section, f"{motion} front hubcap adapter", "4032b", GREY,
                     (side * 218, self.front_y, z + 20), hubcap_axis, motion)
            self.add(section, f"{motion} stock front hubcap (plain CAD geometry)", "35394", YELLOW,
                     (side * 234, self.front_y, z + 20), hubcap_axis, motion)

    def make_trim(self):
        section = "trim"
        for side in (-1, 1):
            x = side * 70
            self.add(section, f"blue sill {side}", "3009", BLUE, (x, 30, 240), ALONG_Z)
            self.add(section, f"white sill trim {side}", "3666", 15, (x, 22, 240), ALONG_Z)
            self.add(section, f"red sill cover {side}", "6636", RED, (x, 14, 240), ALONG_Z)
        self.add(section, "red front bumper", "2456", RED, (0, 30, 460))
        self.add(section, "red front bumper cap", "3795", RED, (0, 22, 460))
        self.add(section, "red rear bumper", "3007", RED, (0, 30, -80))
        self.add(section, "red nose badge plate", "3958", RED, (0, 14, 500))
        self.add(section, "stock printed Mario nose badge", "7212p01", 15, (0, 6, 500))

    def flat(self, angle=0):
        result = []
        for section in self.sections.values():
            for obj in section:
                if obj.motion == "tie":
                    arm = vector(0, 0, 20)
                    p = obj.p + rotation(Y, angle) @ arm - arm
                    result.append(Placement(obj.name, obj.part, obj.color, p, obj.r, obj.motion))
                elif obj.motion:
                    x = {"left": -self.front_pivot_x, "right": self.front_pivot_x, "center": 0}[obj.motion]
                    result.append(obj.turned(vector(x, 0, self.front_pivot_z), angle))
                else:
                    result.append(obj)
        return result
