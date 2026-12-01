"""Mechanically mounted 224 mm track edition. Coordinates in LDU."""
from collections import defaultdict
from dataclasses import replace

import numpy as np

from axle import TrackAxle
from design import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X
from geometry import I, X, Y, Z, Placement, axes, rotation
from v31 import PrototypeKart
from v3_mario import FIGURE_SECTION
from vehicle_layout import translated

WHEELBASE_MM = 224


class IntegratedKart:
    def __init__(self, library, *, exterior=True):
        self.lib = library
        self.axle = TrackAxle(library)
        donor = self.baseline = PrototypeKart(library)
        self.link = self.axle.link
        self.sections = defaultdict(list)
        self.rear_z = donor.rear_z
        self.spur_teeth = donor.spur_teeth
        self.front_pivot_z = self.rear_z + WHEELBASE_MM/.4 - 20
        self.front_wheel_z = self.front_pivot_z + 20
        self.front_shift = donor.front_y*Y + self.front_pivot_z*Z
        self.ratio = donor.ratio
        self.drive_output, self.motor_outputs = donor.drive_output, donor.motor_outputs
        for name in ("drive-left", "drive-right", "technic-chassis"):
            self.sections[name] = donor.sections[name].copy()
        frame = self.sections["technic-chassis"]
        self.sections["technic-chassis"] = [
            replace(p, part="41239.dat", p=p.p+20*Z) if p.name.startswith("longitudinal rail ") else p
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
        for name, parts in self.axle.sections.items():
            kept = [p for p in parts if p.name != "crossbar 0"]
            self.sections["front-frame" if name == "frame" else "front-steering"].extend(
                translated(kept, self.front_shift))
        # The rails supply the middle seat of each inboard front through-pin.
        # Full-width front support stays at the upper tier. The round spacers
        # fill the otherwise empty middle seat at the outboard through-pins.
        for side in (-1, 1):
            self.put("front-frame", f"front outboard sandwich spacer {side}", "18654",
                     (side*140, 20, self.front_pivot_z))
        for name in ("stock-mario-interface", FIGURE_SECTION):
            self.sections[name] = translated(donor.sections[name], 8*Y-60*Z)
        self.movable_service_parts = set()
        self.make_seat()
        self.make_controller()
        self.make_nose()
        if exterior:
            from shell import add_shell
            add_shell(self)

    def put(self, section, label, part, p, color=72, r=I):
        piece = Placement(label, part+".dat", color, np.asarray(p, dtype=float), r)
        self.sections[section].append(piece)
        return piece

    def pin(self, section, label, p, r=AXLE_DOWN, part="61332"):
        return self.put(section, label, part, p, 0, r)

    def make_seat(self):
        deck = next(p for p in self.baseline.sections["hub-and-seat"]
                    if p.name == "removable 6x4 seat deck")
        self.sections["hub-and-seat"].append(replace(deck, p=deck.p+8*Y-60*Z))
        self.put("hub-and-seat", "seat transverse studded plate", "3029", (10,-58,250))
        self.put("hub-and-seat", "left setback plate", "3032", (-30,-66,210), 0, rotation(Y,90))
        self.put("hub-and-seat", "right setback plate", "3795", (70,-66,210), 0, rotation(Y,90))
        self.movable_service_parts.update((deck.name, "seat transverse studded plate",
                                           "left setback plate", "right setback plate"))
        for side in (-1, 1):
            for z in (220, 260):
                x = side*100
                self.pin("hub-and-seat", f"seat half pin {side}/{z}", (x, -10, z),
                         axes(-Y, X, Z), "89678")
                self.put("hub-and-seat", f"seat post {side}/{z}", "3005", (x, -34, z), 15)
                for y in (-42, -50):
                    self.put("hub-and-seat", f"seat shim {side}/{z}/{y}", "3024", (x, y, z), 0)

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

    def make_nose(self):
        offset = (self.front_pivot_z-self.baseline.front_pivot_z)*Z - 20*Y
        self.sections["retained-bodywork"].extend(translated(
            self.baseline.sections["retained-bodywork"], offset))
        self.sections["retained-bodywork"] = [
            replace(p, part="3035.dat", p=p.p-20*Z) if p.name == "nose lower donor layer" else p
            for p in self.sections["retained-bodywork"]]
        section = "front-frame"
        z = self.front_pivot_z
        # Nose bridge fastens to the middle front plane at two free holes,
        # outboard of the motor tower and inboard of the wheel ends.
        self.put(section, "removable nose mount beam", "40490", (0,-20,z+60), r=BEAM_X)
        for x in (-80,80):
            self.put(section, f"nose extension {x}", "32316", (x,0,z+40))
            self.pin(section, f"nose extension rear pin {x}", (x,-10,z))
            self.pin(section, f"nose extension front pin {x}", (x,-10,z+60))

    def flat(self, angle=0, wheel_spin=0):
        moved = {p.name:p for p in self.axle.flat(angle,wheel_spin)}
        return [replace(moved[p.name], p=moved[p.name].p+self.front_shift, color=p.color)
                if p.motion and p.name in moved else p for parts in self.sections.values() for p in parts]
