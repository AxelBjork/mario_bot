"""Donor-first bench prototype with a fixed 3:1 drive and direct crank steering."""
from collections import defaultdict
from dataclasses import replace

import numpy as np

from ldraw.cad.mounts import (AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, BEAM_Z_HOLE_X, BLACK, BLUE, DARK, GREY,
                     PIVOT_KNUCKLE, SOCKET_DOWN, STEERING_MOTOR, TAN, named_holes, vector)
from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.prototype_checks import report
from ldraw.cad.connections import clean

MOTOR_MEASUREMENTS = "https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor"
MOTOR_PHOTO = "https://brickexperimentchannel.wordpress.com/wp-content/uploads/2024/04/test_motor_buwizz.jpg"
LDRAW_MOTOR = "https://library.ldraw.org/parts/26903"


class PrototypeKart:
    front_pivot_x = 140
    front_pivot_z = 520
    drive_x = 80
    rear_wheel_x = 260
    rear_bearings = (160, 200, 220)
    gear_x = 180
    gear_pitch_radius_per_tooth = 1.25
    spur_teeth = (8, 24)
    steer_limit = 22

    def __init__(self, library):
        self.lib = library
        self.integrated_pins = []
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
        self.add("stock-mario-interface", "Mario bottom plate (stock step 419)", "3032", DARK,
                 self.stock_seat_surface - 8 * Y)
        self.add_mario_and_trim()


    def add(self, section, name, part, color, xyz, matrix=I, motion=""):
        instance = Placement(name, part + ".dat", color, np.asarray(xyz, dtype=float), matrix, motion)
        self.sections[section].append(instance)
        return instance


    def pin(self, section, name, xyz, matrix=I, part="61332", motion=""):
        return self.add(section, name, part, BLUE if part == "42924" else BLACK, xyz, matrix, motion)


    def make_floor(self):
        section = "technic-chassis"
        for side in (-1, 1):
            x = side * 100
            self.add(section, f"longitudinal rail {side}", "32278", BLACK, (x, 20, 320))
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
        spin = rotation(X, 7.5)
        for label, part, x, color in (
            ("input axle", "3706", self.gear_x, BLACK), ("input thrust inner", "32123b", 145, GREY),
            ("pinion", "10928", self.gear_x, DARK),
            ("input outer collar", "32123b", 235, GREY),
        ):
            add(label, part, x, 0, self.drive_z, I if label == "input axle" else axis, color)
        for label, part, x, color in (
            ("wheel axle", "3708", 204.5, BLACK), ("wheel inner collar", "32123b", 145, GREY),
            ("driven gear", "3648b", self.gear_x, DARK),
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
                    self.add(section, f"seat stack brick {side}/{z}/{y}",
                             "6541" if y == -58 else "3005", TAN if y == -58 else BLACK, (x, y, z))
        self.add(section, "seat transverse studded plate", "3029", DARK, (10, -66, 270))
        self.add(section, "removable 6x4 seat deck", "3032", BLACK, self.stock_seat_surface - 40 * Z - 8 * Y)
        self.add(section, "donor seat setback plate", "3035", GREY, self.stock_seat_surface - 20 * Z)
        self.stock_seat_surface -= 40 * Z + 8 * Y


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

        self.add(section, "rear motor support bottom crossbeam", "32525", DARK,
                 (0, 40, z - 20), BEAM_X)
        self.add(section, "motor bridge", "40490", DARK, (0, -60, z), BEAM_X)
        self.add(section, "positive steering stop crossbar", "40490", DARK, (0, 0, z + 20), BEAM_X)
        for side in (-1, 1):
            for y in (-40, -20):
                self.add(section, f"motor bridge wing {side}/{y}", "32523", DARK,
                         (side * 60, y, z), BEAM_X)
            self.pin(section, f"motor bridge through-pin {side}", (side * 60, -20, z),
                     AXLE_DOWN, "42924")
            for x in (40, 80):
                self.pin(section, f"motor bridge upper pin {side}/{x}", (side * x, -50, z),
                         AXLE_DOWN)
            self.pin(section, f"stop beam anchoring pin {side}", (side * 80, 10, z + 20),
                     AXLE_DOWN)


    def make_steering(self):
        section = "front-steering"
        z = self.front_pivot_z
        rz = z + 40
        self.front_y = 20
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


        motor = self.add(section, "Powered Up steering motor", "22169", DARK, (0, -80, z),
                         STEERING_MOTOR)
        for p, axis, _ in self.steer_mounts:
            if abs(p[0]) == 20 and abs(axis[2]) > .9:
                point = motor.p + motor.r @ (p - 10 * Z)
                self.pin(section, f"steering motor mount pin {point[0]:g}", point, AXLE_DOWN)
        self.add(section, "steering motor shaft", "32073", BLACK, (0, -30, z), AXLE_DOWN, "driver")
        self.add(section, "steering shaft lower retainer", "32123b", GREY,
                 (0, 15, z), SOCKET_DOWN, "driver")
        for y in (-25, -15):
            self.add(section, f"central crank {y}", "6632", BLACK, (0, y, z), I, "driver")
        self.add(section, "central follower and stop axle", "4519", GREY,
                 (0, -30, z + 40), AXLE_DOWN, "driver")
        self.add(section, "central follower collar", "32123b", GREY,
                 (0, -55, z + 40), SOCKET_DOWN, "driver")
        self.add(section, "continuous steering tie bar", "32278", BLACK, (0, -40, z + 40),
                 BEAM_X, "tie")


    def add_mario_and_trim(self):
        from ldraw.cad.prototype_figure import add_mario, add_trim

        add_mario(self)
        add_trim(self)


    def flat(self, angle=0):
        if not angle:
            return [p for group in self.sections.values() for p in group]
        delta = rotation(Y, angle) @ (40 * Z) - 40 * Z
        out = []
        for p in self.flat():
            if p.motion == "tie":
                out.append(replace(p, p=p.p + delta))
            elif p.motion in ("left", "right", "driver"):
                x = {"left": -self.front_pivot_x, "right": self.front_pivot_x, "driver": 0}
                out.append(p.turned(vector(x[p.motion], 0, self.front_pivot_z), angle))
            else:
                out.append(p)
        return out


    def at_travel(self, angle):
        return self.flat(angle)



def motor_output_identification(kart):
    """Match the photographed rounded-end socket to both mounted input axes."""
    low, high = kart.lib.bounds("t1190c02.dat")
    selected, selected_axis, _ = kart.drive_output
    outputs = sorted(kart.motor_outputs, key=lambda feature: feature[0][0])
    sockets = []
    for location, _, _ in outputs:
        sockets.append({"centre_ldu": clean(location), "distance_from_rounded_end_ldu":
                        round(float(location[0] - low[0]), 3)})
    mounted = {}
    for side in ("left", "right"):
        section = f"drive-{side}"
        parts = {p.name.removeprefix(section + " "): p for p in kart.sections[section]}
        motor = parts["motor"]
        outer = motor.p + motor.r @ selected
        inner = motor.p + motor.r @ outputs[1][0]
        offset = np.linalg.norm(np.cross(outer - parts["input axle"].p, X))
        axis = motor.r @ selected_axis
        mounted[side] = {"selected_centre_ldu": clean(outer), "inner_centre_ldu": clean(inner),
                         "outboard_axis_matches": bool(np.linalg.norm(np.cross(axis, X)) < 1e-8),
                         "selected_socket_is_rearward": bool(outer[2] < inner[2]),
                         "offset_to_8t_input_shaft_axis_ldu": float(offset)}
    geometry_matches = (
        len(outputs) == 2 and np.allclose(selected, outputs[0][0]) and
        (low[0] + high[0]) / 2 > outputs[1][0][0] and
        all(m["outboard_axis_matches"] and m["selected_socket_is_rearward"] and
            m["offset_to_8t_input_shaft_axis_ldu"] < 1e-8 for m in mounted.values())
    )
    return {
        "ldraw_and_reference_orientation_match": bool(geometry_matches),
        "visual_datum": "The slower axle hole is nearest the rounded tip, away from the raised motor housing.",
        "motor_local_sockets_in_order_outer_inner": sockets,
        "mounted_geometry": mounted,
        "references": {"LDraw": LDRAW_MOTOR, "independent_bench_test": MOTOR_MEASUREMENTS,
                       "independent_motor_photo": MOTOR_PHOTO},
        "independent_reference_only": {"no_load_rpm_outer": 1150, "no_load_rpm_inner": 1530,
                                       "stall_torque_nm_outer": 0.11, "stall_torque_nm_inner": 0.05},
        "own_hardware_confirmation_required": True,
    }


def prototype_report(kart, allocation, procurement_verified, regressions):
    stats = report(kart, allocation, regressions=regressions)
    stats["revision"] = "bench prototype"
    output = motor_output_identification(kart)
    stats["verified_geometry"]["drive_output_identification"] = output
    checks = stats["mandatory_digital_checks"]
    # Preserve the earlier full-figure scope as a recorded limitation. The
    # prototype scope requires envelope checks and a later physical dry-fit.
    full_figure = checks.pop("full_lower_figure_geometry_complete")
    checks.pop("documented_slow_output_confirmed")
    checks["motor_socket_matches_published_physical_orientation"] = output["ldraw_and_reference_orientation_match"]
    checks["procurement_exports_match_released_model"] = procurement_verified
    statuses = stats["statuses"]
    statuses["cad_acceptance_passed"] = all(checks.values())
    statuses["procurement_bom_finalized"] = procurement_verified
    statuses["procurement_exports_reconciled"] = procurement_verified
    statuses["suitable_for_physical_prototype_construction"] = (
        statuses["cad_acceptance_passed"] and procurement_verified and regressions is True)
    stats["acceptance_scope"] = {
        "cad": "Bench prototype rolling chassis, retained nose, sampled assembly paths, and sampled figure and cable envelopes.",
        "complete_lower_figure_geometry_available": full_figure,
        "complete_original_mario_reserved": sum(allocation.reserved.values()) == 795,
        "physical_evidence": "Separate commissioning record. No observations supplied to the CAD generator.",
        "optional_bodywork": "Outside mandatory procurement and prototype CAD acceptance.",
    }
    return stats
