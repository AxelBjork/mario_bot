"""Parametric 72037 replacement chassis. Dimensions are LDraw units (+Y down)."""

import numpy as np

from ldraw.cad.geometry import X, Y, Z, axes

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
