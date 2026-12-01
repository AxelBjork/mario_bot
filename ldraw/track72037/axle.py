"""Editable track steering coupon using the original front wheels and cap stack."""

from collections import defaultdict
from dataclasses import replace
import math

import numpy as np

from design import AXLE_DOWN, BEAM_X, PIVOT_KNUCKLE, SOCKET_DOWN, STEERING_MOTOR, named_holes
from geometry import I, X, Y, Z, Placement, axes, rotation

from steering import DirectLink


class TrackAxle:
    """Paired 5L end bearings, pinned boxed centre, and an asymmetric direct drive."""
    def __init__(self, library):
        self.lib = library
        self.link = DirectLink()
        self.sections = defaultdict(list)

        def put(section, name, part, p, color=72, r=I, motion=""):
            self.sections[section].append(Placement(name, f"{part}.dat", color, np.array(p, float), r, motion))

        def pin(name, p, *, part="61332", section="frame", motion=""):
            put(section, name, part, p, 0 if part == "61332" else 71, AXLE_DOWN, motion)

        # A narrow transverse rail at each kingpin plane preserves the sweep
        # of the tyre, which a full-width 3L-deep frame does not.
        for y in (-40, 0):
            put("frame", f"crossbar {y}", "32278", (0, y, 0), r=BEAM_X)
        for side in (-1, 1):
            side_name = "left" if side < 0 else "right"
            for y in (-20, 20):
                put("frame", f"{side_name} end bearing {y}", "32316", (side*140, y, 0), r=BEAM_X)
            for x in (100, 140):
                pin(f"crossbox through-pin {side}/{x}", (side*x, 0, 0), part="42924")

            put("frame", f"{side_name} stop carrier", "32523", (side*120, -60, 20))
            pin(f"{side_name} stop carrier through-pin", (side*120, -40, 0), part="42924")
            put("frame", f"{side_name} hard stop", "18654", (side*120, -80, 20), r=BEAM_X)
            pin(f"{side_name} stop carrier pin", (side*120, -70, 20))

        for side in (-1, 1):
            label = "left" if side < 0 else "right"
            king_x = side * self.link.half_pivot_ldu
            def wheel(name, part, x, y, z, color=72, r=I):
                put("wheel-ends", f"{label} {name}", part, (king_x + side*x, y, z), color, r, label)

            wheel("knuckle", "42003", 0, 0, 20, r=PIVOT_KNUCKLE)
            wheel("kingpin", "3737" if side < 0 else "44294", 0, -60 if side < 0 else -30,
                  0, 0, AXLE_DOWN)
            wheel("lower kingpin bush", "32123b", 0, 35, 0, 71, SOCKET_DOWN)
            for y in (-40, -60):
                wheel(f"crank lower spacer {y}", "3713", 0, y, 0, 71, SOCKET_DOWN)
            if side > 0:
                wheel("upper kingpin bush", "32123b", 0, -95, 0, 71, SOCKET_DOWN)
            else:
                # The 88013 bridge closes the left axle stack. These spacers
                # hold both arms at the same height as their mechanical stop.
                for y in (-100, -120):
                    wheel(f"crank upper spacer {y}", "3713", 0, y, 0, 71, SOCKET_DOWN)

            # Carry over the complete V3.1 wheel-to-spindle stack. The
            # 20 LDU inner bush is required for kingpin-to-tyre clearance.
            wheel("spindle", "44294", 54.5, 0, 20, 0)
            r_wheel = axes(-side * Z, Y, side * X)
            wheel("spindle inner collar", "32123b", -15, 0, 20, 71, r_wheel)
            wheel("spindle inner spacer", "3713", 20, 0, 20, 71, r_wheel)
            wheel("original rim", "56908", 50, 0, 20, 0, r_wheel)
            wheel("original tyre", "41897", 50, 0, 20, 256, r_wheel)
            wheel("outer thrust collar", "3713", 80, 0, 20, 71, r_wheel)
            r_cap = axes(Y, -side * X, side * Z)
            wheel("hubcap adapter", "6143", 114, 0, 20, 72, r_cap)
            wheel("original yellow hubcap", "35394", 130, 0, 20, 14, r_cap)

            # The keyed end at local (0, 0, 40) is on the kingpin. The
            # opposite leg's middle hole is at (20, 0, 0).
            orientation = I if side < 0 else rotation(Z, 180)
            for y in (-85, -75):
                wheel(f"keyed arm {y}", "32056", 0, y, -40, 72, orientation)
            put("tie-link", f"tie extension {label}", "32523", (side*140, -100, -40),
                r=BEAM_X, motion="tie")
            for x in (120, 140):
                pin(f"tie splice {label} {x}", (side*x, -110, -40), section="tie-link", motion="tie")
            pin(f"tie pivot {label}", (side*160, -90, -40), part="3673", section="wheel-ends", motion=label)
        put("tie-link", "tie backbone", "32278", (0, -120, -40), r=BEAM_X, motion="tie")

        # Top posts sit over holes in the left half of the transverse box.
        # The motor is offset for the 1:1 drive of the left kingpin.
        for y in (-60, -80, -100, -120):
            put("motor-mount", f"motor tower crossbar {y}", "32316", (-20, y, 0), r=BEAM_X)
        put("motor-mount", "motor face bridge", "32525", (-100, -140, 0), r=BEAM_X)
        for x, y in ((-40, -60), (-20, -60), (0, -100), (20, -100),
                     (-60, -120), (-40, -120)):
            pin(f"motor tower pin {x}/{y}", (x, y, 0), part="42924", section="motor-mount")
        motor_origin = np.array([-180, -160, 0])
        put("motor-mount", "88013 motor", "22169", motor_origin, r=STEERING_MOTOR)
        features = named_holes(library, "22169.dat", "connhol3.dat",
                               lambda trail: len(trail) == 3 and "u9479.dat" in trail)
        for hole, axis, _ in features:
            if abs(hole[0]) == 20 and abs(axis[2]) > .9:
                p = motor_origin + STEERING_MOTOR @ (hole - 10 * Z)
                pin(f"motor face pin {p[0]:g}", p, section="motor-mount")

    def flat(self, angle=0, wheel_spin=0):
        motion = self.link.motion(angle)
        end_vector = (motion.right_end - motion.left_end) / self.link.tie_length_ldu
        tie_matrix = rotation(Y, math.degrees(math.atan2(-end_vector[1], end_vector[0])))
        middle = (motion.left_end + motion.right_end) / 2
        tie_delta = np.array([middle[0], 0, middle[1] + self.link.arm_rearward_ldu])
        results = []
        for parts in self.sections.values():
            for p in parts:
                if p.motion == "tie":
                    pivot = -self.link.arm_rearward_ldu * Z
                    results.append(replace(p, p=pivot + tie_delta + tie_matrix @ (p.p-pivot),
                                           r=tie_matrix @ p.r))
                elif p.motion in ("left", "right"):
                    sign = -1 if p.motion == "left" else 1
                    degrees = motion.left_deg if sign < 0 else motion.right_deg
                    wheel_parts = ("spindle", "spindle inner collar", "spindle inner spacer",
                                   "original rim", "original tyre", "outer thrust collar",
                                   "hubcap adapter", "original yellow hubcap")
                    if wheel_spin and p.name.split(" ", 1)[1] in wheel_parts:
                        turn = rotation(X, wheel_spin)
                        shaft_line = 20 * Z
                        p = replace(p, p=shaft_line + turn @ (p.p - shaft_line), r=turn @ p.r)
                    results.append(p.turned(sign * self.link.half_pivot_ldu * X, degrees))
                else:
                    results.append(p)
        return results
