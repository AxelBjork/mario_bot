"""Fixed 3:1 donor-first revision. Geometry uses the V2 chassis coordinate system."""
from dataclasses import replace
import math

import numpy as np

from design import (AXLE_DOWN, BEAM_X, BLACK, BLUE, DARK, GREY, RED, SOCKET_DOWN,
                    STEERING_MOTOR, vector)
from geometry import I, X, Y, Z, rotation
from revision import TechnicKart


class DonorKart(TechnicKart):
    steer_limit = 22
    front_pivot_z = 520

    def __init__(self, library):
        super().__init__(library, "8-24")
        self.add_mario_and_trim()

    def make_floor(self):
        super().make_floor()
        self.sections["technic-chassis"] = [
            replace(p, p=p.p + 20 * Z) if p.name.startswith("longitudinal rail ") else p
            for p in self.sections["technic-chassis"]]

    def make_hub_and_seat(self):
        super().make_hub_and_seat()
        self.add("hub-and-seat", "donor seat setback plate", "3035", GREY,
                 self.stock_seat_surface - 20 * Z)
        self.stock_seat_surface = self.stock_seat_surface - 40 * Z - 8 * Y
        self.sections["hub-and-seat"] = [
            replace(p, p=self.stock_seat_surface) if p.name == "removable 6x4 seat deck" else p
            for p in self.sections["hub-and-seat"]]

    def make_trim(self):
        # The kingpin through-pins keep their full three seats. The optional
        # skids and their overlapping 2L fasteners are omitted.
        pass

    def make_front_frame(self):
        super().make_front_frame()
        section = "front-frame"
        keep = ("lower kingpin", "upper kingpin", "front lower", "front rail",
                "narrow nose", "front splice", "front bridge", "front extension",
                "kingpin bridge", "rear motor support side", "rear motor support bottom")
        old = self.sections[section]
        self.integrated_pins = [name for name in self.integrated_pins
                                if name not in {p.name for p in old}]
        self.sections[section] = [p for p in old if p.name.startswith(keep)]
        z = self.front_pivot_z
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
        super().make_steering()
        section = "front-steering"
        old = self.sections[section]
        self.integrated_pins = [p for p in self.integrated_pins if p not in {i.name for i in old}]
        remove = ("rack ", "pinion bearing ", "Powered Up ", "tie rod", "tie inner pin")
        self.sections[section] = [
            p for p in old if not p.name.startswith(remove[:3])
            and not p.name.split(" ", 1)[-1].startswith(remove[3:])]
        z = self.front_pivot_z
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
        from v3_mario import add_mario, add_trim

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
