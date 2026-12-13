"""Instruction-derived Mario clearance model and removable donor trim.

Parts reconstructed from the manual use the original element identities. The
leg and wrist poses and hidden shell geometry remain review assumptions.
"""
import numpy as np

from ldraw.cad.mounts import AXLE_DOWN, BEAM_X, BLACK, BLUE, DARK, GREY, RED
from ldraw.cad.geometry import I, X, Y, Z, axes, rotation

FIGURE_SECTION = "mario-lower-body"
CORE_STEPS = [419, 420, 421, 422, 429, 470, 473, 492, 493, 496, 518, 519, 552]
LEG_PITCH = 14
PITCH_RANGE = (8, 24)
LEG_ROOT_X = 40
HIP_YZ = (-52, 40)


def figure_base(kart):
    return kart.sections["stock-mario-interface"][0].p


def leg_pose(base, side, pitch=LEG_PITCH):
    direction = np.array([0., np.sin(np.radians(pitch)), np.cos(np.radians(pitch))])
    frame = axes(X, direction, np.cross(X, direction))
    hip = base + np.array([side * LEG_ROOT_X, *HIP_YZ])
    return hip, frame


def add_mario(kart):
    base = figure_base(kart)
    def put(name, part, colour, offset, mat=I):
        return kart.add(FIGURE_SECTION, f"Mario {name}", part, colour, base + offset, mat)

    # Steps 419 and 420 give the two lower plate layers and complete seated datum.
    put("step 419 central plate", "3020", BLACK, np.array([0, -8, 0]), rotation(Y, 90))
    for side in (-1, 1):
        put(f"step 420 side plate {side}", "3021", BLACK,
            np.array([side * 40, -8, 10]), rotation(Y, 90))

    put("step 421 rear lower bracket", "99207", BLACK, np.array([0, -16, -30]))
    put("step 422 lower torso cross plate", "3795", DARK, np.array([0, -16, 0]))
    for side in (-1, 1):
        put(f"step 422 lower torso jumper {side}", "34103", BLACK,
            np.array([side * 30, -16, 30]))

    for side in (-1, 1):
        hip, frame = leg_pose(base, side)
        socket_r = rotation(Y, -90)
        socket = next(p for p, _, _ in kart.lib.references("14418.dat",
                                                            lambda name: name == "joint8socket1.dat"))
        put(f"hip socket {side}", "14418", GREY, hip - base - socket_r @ socket, socket_r)

        def limb(name, part, colour, local, matrix=I):
            return put(f"{name} {side}", part, colour, hip - base + frame @ np.asarray(local),
                       frame @ matrix)

        for index in range(3):
            limb(f"leg core layer {index}", "67329", BLUE, (0, 14 + index * 40, 0), rotation(Y, 180))
        limb("step 473 leg upper brace", "3020", 19, (0, 54, 18), axes(Y, -Z, -X))
        limb("shoe ankle cuff", "60474", BLUE, (0, 142, 0))
        # Toe position and roll are estimated from steps 492 and 518. The
        # actual stock toe disc and cuff constrain the clearance envelope.
        limb("shoe toe disc", "67095", 84, (0, 184, 0), rotation(X, 180))

        # Circular cuff from stock steps 552 and the mirror hand assembly.
        # The fist and each finger roll still have separate padded bounds.
        wrist = base + np.array([side * 90, -179, 129])
        hand_frame = axes(X, Z, -Y)
        kart.add(FIGURE_SECTION, f"Mario glove cuff {side}", "60474", 15, wrist, hand_frame)


def add_trim(kart):
    section = "retained-bodywork"
    # Thin donor nose panel pitches and stud attachment register to a separate
    # beam forward of the entire motion of the centre follower and tie bar.
    z = kart.front_pivot_z + 60
    kart.add("front-frame", "removable nose mount beam", "40490", DARK, (0, 0, z), BEAM_X)
    for side in (-1, 1):
        kart.pin("front-frame", f"nose mount beam pin {side}", (side * 80, 10, z), AXLE_DOWN)
    for x in (-40, 0, 40):
        kart.add(section, f"nose stud pin {x}", "4274", GREY, (x, -10, z), axes(-Y, X, Z))
    kart.add(section, "nose lower donor layer", "3034", GREY, (10, -18, z + 10))
    kart.add(section, "red donor hood panel", "3032", RED, (10, -26, z + 30))
    for x in (-60, 80):
        kart.add(section, f"blue lower donor bumper edge {x}", "3069", BLUE,
                 (x, -26, z + 10), rotation(Y, 90))
    kart.add(section, "original printed nose emblem", "7212p01", 15, (10, -34, z + 50))
