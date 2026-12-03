"""Mechanically mounted 224 mm track edition. Coordinates in LDU."""
from collections import defaultdict
from dataclasses import replace

import numpy as np

from ldraw.cad.mounts import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X
from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.prototype import PrototypeKart

WHEELBASE_MM = 224


class Chassis:
    def __init__(self, library):
        self.lib = library
        donor = self.baseline = PrototypeKart(library)
        self.sections = defaultdict(list)
        self.rear_z = donor.rear_z
        self.spur_teeth = donor.spur_teeth
        self.front_pivot_z = self.rear_z + WHEELBASE_MM/.4 - 20
        self.front_wheel_z = self.front_pivot_z + 20
        self.front_shift = donor.front_y*Y + self.front_pivot_z*Z
        self.drive_output, self.motor_outputs = donor.drive_output, donor.motor_outputs
        for name in ("drive-left", "drive-right", "technic-chassis"):
            self.sections[name] = donor.sections[name].copy()
        frame = self.sections["technic-chassis"]
        self.sections["technic-chassis"] = [
            # Keep 13L 41239 centered at z=320 (spans z=191..449: clears hub rear fork z<=189 AND front crossbar z>=451!)
            replace(p, part="41239.dat", p=p.p.copy()) if p.name.startswith("longitudinal rail ") else p
            for p in frame if not (p.name.startswith("pinned transverse crossmember") or
                                   p.name.startswith("lower chassis joint pin") and p.p[2] != 220 or
                                   p.name.startswith("longitudinal splice pin") and p.p[2] in (200, 260, 280, 320))]
        for side in (-1, 1):
            self.pin("technic-chassis", f"rear chassis tie {side}/240", (side*100,30,240))
            for z in (280,320):
                self.pin("technic-chassis", f"mid rail splice pin {side}/{z}", (side*100,10,z))
            for z in (400,440):
                self.pin("technic-chassis", f"forward cross tie pin {side}/{z}", (side*100,30,z))
        for z in (400,440):
            self.put("technic-chassis", f"pinned middle cross tie {z}", "32525", (0,40,z), r=BEAM_X)
        self.make_controller()

    def put(self, section, label, part, p, color=72, r=I):
        piece = Placement(label, part+".dat", color, np.asarray(p, dtype=float), r)
        self.sections[section].append(piece)
        return piece

    def pin(self, section, label, p, r=AXLE_DOWN, part="61332"):
        return self.put(section, label, part, p, 0, r)

    def make_controller(self):
        section = "hub-and-seat"
        hub = self.put(section, "BuWizz hub", "t1116c01", (10, -22, 260), 0)
        self.hub_brackets = []
        # The original mount features are used at their lowered coordinates.
        # Two-hole vertical tabs turn the load into four short chassis forks.
        for side in (-1, 1):
            for z in (180, 340):
                dock_x = 10 + side*50
                self.put(section, f"hub vertical dock {side}/{z}", "43857",
                         (dock_x,30,z), r=BEAM_Y_HOLE_X)
                hole = next(hub.p + p for p, _, _ in self.baseline.hub_mounts
                            if np.isclose((hub.p+p)[2], z) and np.sign(p[0]) == side)
                pin = self.pin(section, f"hub pin {side}/{z}", hole+side*10*X, I)
                self.hub_brackets.append((hub, pin, hole))

                if z == 180:
                    # Each rear support uses the offset stud grid of the hub
                    # and pins into the longitudinal upper rail at x +/-100.
                    wing_x = -80 if side < 0 else 90
                    self.put(section, f"hub rear fork {side}", "32523" if side < 0 else "43857",
                             (wing_x,20,z), r=BEAM_X)
                    angle_x = dock_x+side*20
                    self.put(section, f"hub rear integrated pin {side}", "15100", (angle_x,40,z),
                             r=I if side < 0 else rotation(Y,180))
                    self.pin(section, f"hub rear fork pin {side}", (angle_x,30,z))
                    self.pin(section, f"hub rear rail pin {side}", (side*100,10,z))
                else:
                    block_x = 10 + side*90
                    self.put(section, f"hub right-angle dock {side}/{z}", "39793",
                             (block_x, 40, 360))
                    self.pin(section, f"hub dock lower pin {side}/{z}", (dock_x+side*10,40,z), I)
                    self.pin(section, f"controller rail anchor {side}/360", (side*100,30,360))
