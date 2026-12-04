"""Corrected original LEGO 72037 CAD reference, canonical coordinates, and 15-subassembly decomposition."""
from collections import Counter, defaultdict
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.reference_data import (
    BASE,
    DECORATIONS,
    NOSE_INDEX,
    REFERENCE,
    STOCK_BASE_LINE,
    STOCK_SOURCE,
    STOCK_TO_KART,
    StockLibrary,
    is_stand,
    read_stock,
)
from ldraw.cad.decoration import PARTS_DIR, ensure_prints

PRINT_MESHES = {
    778: "e6523148_print.dat",
    1973: "e6523148_print.dat",
    801: "e6523149_print.dat",
    811: "e6523149_print.dat",
    874: "e6559604_print.dat",
    887: "e6559604_print.dat",
    1532: "e6523153_print.dat",
    1534: "e6523152_print.dat",
    1712: "e6523150_print.dat",
}

# Official LEGO 72037 instruction step mapping (from 6580463.pdf audit)
SUBASSEMBLY_META = {
    "original-structural-chassis": {
        "official_steps": "Bags 1-2, steps 1-42, 74-95",
        "purpose": "Central Technic beam + plate backbone carrying front bulkhead, cockpit floor, side-pod mounts, and rear axle box.",
        "interfaces": "Pinned 11M center beams (64290), 4x8/2x16 studded floor plates, front 5M bulkhead, side-pod stud pins, rear engine floor.",
        "internal_space": "2-stud wide central channel (x in [-20,+20] mm) occupied by steering shaft and structural bricks; insufficient width for BuWizz 3.0 Pro (32 mm).",
        "rc_conflicts": "Blocks central BuWizz cradle, forward-reaching 88013 drive, and rear track layout motor cages.",
        "conversion_status": "Partially reconstructed / replaced internally",
    },
    "internal-mounting-structures": {
        "official_steps": "Bags 1-3, steps 16-36, 95-115",
        "purpose": "SNOT brackets, cross-pins, side-pod anchor trusses, and hood/bumper hinge blocks.",
        "interfaces": "1x2 SNOT bricks and 89678/2780 pins linking chassis core to side pods, front bumper, and rear engine.",
        "internal_space": "Solidly braced stud/pin grid; leaves zero enclosed electronics bay.",
        "rc_conflicts": "Side-pod mounts sit inside track layout chassis rail footprint; front hinge brackets conflict with track layout double-supported front axle.",
        "conversion_status": "Replaced / adapted to new RC mounts",
    },
    "front-axle": {
        "official_steps": "Bag 2, steps 43-65, 72-73",
        "purpose": "Stock steering knuckles (15460/31794), front kingpins, and 5L/9L transverse axle bulkhead.",
        "interfaces": "Pins to front chassis plates and 6536 cross-blocks at z=360 mm? (stock WB=144 mm, z=360 LDU); single-shear kingpin mount.",
        "internal_space": "Tight 144 mm wheelbase places front tyres close to cockpit/feet; scrub radius & play unsuitable for RC torque.",
        "rc_conflicts": "Single-shear kingpins and stock tie linkage lack mechanical end stops and sufficient steering-motor torque transfer.",
        "conversion_status": "Replaced by track layout double-supported Ackermann front axle (wheel-ends, stops)",
    },
    "original-steering-mechanism": {
        "official_steps": "Bag 2, steps 66-71",
        "purpose": "Central 5M bellcrank (32316), dual 6628 ball-joints, two 6M track rods (32005), and bevel/angle U-coupler to column.",
        "interfaces": "Driven by angled steering shaft via 32039/59443/24316; drives front knuckles via ball-joint track rods.",
        "internal_space": "Occupies center tunnel z=330..460 LDU at y=0..20 LDU.",
        "rc_conflicts": "Direct conflict with 88013 actuator and track layout Ackermann tie bar; lacks servo centering.",
        "conversion_status": "Replaced by powered 88013 steering + coupled steering-wheel U-joint train",
    },
    "steering-wheel-and-column": {
        "official_steps": "Bag 7, steps 246-252",
        "purpose": "Original 2741 steering wheel on multi-piece 26287/32062 shaft inclined ~29 deg into cockpit.",
        "interfaces": "93571 ball cup at hood collar (z~460 LDU); rear 2741 wheel sits at z~316 LDU, y~-163 LDU between Mario's hands.",
        "internal_space": "Passes directly above central front hood cavity.",
        "rc_conflicts": "Stock lower column passes through 88013 envelope unless shortened/coupled via U-joint at upper collar.",
        "conversion_status": "Retained with modified lower linkage (functional U-joint coupling)",
    },
    "red-front-hood": {
        "official_steps": "Bag 7, steps 253-305 (135 pcs incl. white trim)",
        "purpose": "Signature inclined red sculpted hood with white side trim, stepped nose, and 7212pr0001 M emblem.",
        "interfaces": "Hinges/seats onto front bumper & bulkhead; upper cowl meets steering collar.",
        "internal_space": "Hollow wedge underside ~60 mm wide x 45 mm tall near front, tapering toward cockpit.",
        "rc_conflicts": "Stock length (144 mm WB) is too short for RC wheelbase (208 mm) and interferes slightly with 88013 top casing unless raised/extended.",
        "conversion_status": "Expanded using original hood assembly + matching curved red slopes & white trim",
    },
    "white-front-shoulders": {
        "official_steps": "Bag 8, steps 338-358",
        "purpose": "Sculpted white rounded wing shoulders flanking the red hood ahead of the front tyres.",
        "interfaces": "Stud-mounted onto the blue lower bumper top deck.",
        "internal_space": "Covers front chassis corners and crossbeam ends.",
        "rc_conflicts": "Stock width (150 mm track) clips ±25 deg steered 184 mm-track front tyres unless widened and pushed slightly forward.",
        "conversion_status": "Expanded / widened around 184 mm track and ±25 deg wheel sweep",
    },
    "blue-lower-bumper": {
        "official_steps": "Bag 8, steps 306-337",
        "purpose": "Full-width rounded blue front wraparound bumper framing the lower nose.",
        "interfaces": "SNOT-pinned to front chassis nose plates; supports white front shoulders on top studs.",
        "internal_space": "Conceals front crossbeam and tie-bar nose.",
        "rc_conflicts": "Must be widened (~2 studs each side) and braced to track layout front frame while preserving ±25 deg tyre sweep clearance.",
        "conversion_status": "Expanded using original blue curved bumper halves + center filler",
    },
    "left-side-pod": {
        "official_steps": "Bag 6, steps 180-212",
        "purpose": "Chunky red-white-blue sculpted left side pod between front and rear wheels.",
        "interfaces": "Pinned/studded laterally to chassis mid-rails.",
        "internal_space": "Mostly solid SNOT core; sits outboard of track layout longitudinal rails.",
        "rc_conflicts": "Stock length (~10 studs) leaves gap in longer RC wheelbase; must shift outward and lengthen with matching slopes/plates.",
        "conversion_status": "Expanded using original pod + matching rear/front extension section",
    },
    "right-side-pod": {
        "official_steps": "Bag 6, steps 213-245",
        "purpose": "Chunky red-white-blue sculpted right side pod symmetric to left pod.",
        "interfaces": "Pinned/studded laterally to chassis mid-rails.",
        "internal_space": "Mostly solid SNOT core; sits outboard of track layout longitudinal rails.",
        "rc_conflicts": "Must shift outward and lengthen symmetrically to bridge longer RC wheelbase.",
        "conversion_status": "Expanded using original pod + matching rear/front extension section",
    },
    "cockpit-and-seat": {
        "official_steps": "Bag 1, steps 25-27 & Bag 3-4 seat surround",
        "purpose": "Sculpted black seat tub, side bolsters, and 6x4 mounting deck securing Mario.",
        "interfaces": "Supports Mario's 3032 bottom plate (step 419); integrates into chassis mid-deck.",
        "internal_space": "Directly above BuWizz 3.0 Pro hub location.",
        "rc_conflicts": "Stock low floor drops into BuWizz space; must elevate slightly onto chassis side cradles while keeping Mario seated low.",
        "conversion_status": "Partially reconstructed around lowered BuWizz cradle (retains original curved bolsters & backrest)",
    },
    "rear-axle": {
        "official_steps": "Bag 1-2 & Bag 3-4 steps 96-140 (incl. rear wheel arches)",
        "purpose": "Solid 1-piece rear axle (154 mm track) and red rear brake/hub housings.",
        "interfaces": "Transverse technic bricks/axles through rear chassis block.",
        "internal_space": "No differential or motor gearboxes; occupies exact zone needed by dual BuWizz drive motors and 8T:24T cages.",
        "rc_conflicts": "Incompatible with independent dual-motor drive.",
        "conversion_status": "Replaced by track layout independent dual 3:1 rear gearbox cages (retains rear brake styling)",
    },
    "engine-housing": {
        "official_steps": "Bag 4, steps 141-158",
        "purpose": "Black/dark-gray sculpted rear engine block, intake caps, and manifold mounts behind Mario.",
        "interfaces": "Sits on rear chassis deck behind seat backrest; carries twin exhaust manifolds.",
        "internal_space": "Sits directly over track layout motor cages and rear of BuWizz hub.",
        "rc_conflicts": "Must be widened and raised slightly over dual BuWizz drive motors, incorporating hinged/removable USB-C service hatch.",
        "conversion_status": "Expanded / adapted over BuWizz rear drive cages with service access hatch",
    },
    "exhaust-assemblies": {
        "official_steps": "Bag 5, steps 159-179",
        "purpose": "Signature large angled twin exhausts (grey curved manifolds, 24593pr0014 black/yellow barrels, 79850 yellow domes).",
        "interfaces": "Cross-axle manifolds plugged into engine housing sides at ~35 deg elevation.",
        "internal_space": "External to chassis; must clear rear tyres and Mario's shoulders.",
        "rc_conflicts": "Mount points widen slightly with track layout 208 mm rear track; otherwise fully compatible.",
        "conversion_status": "Retained and repositioned onto expanded rear engine housing",
    },
    "wheel-assemblies": {
        "official_steps": "Bag 9, steps 359-374",
        "purpose": "Original 4 wheels, tyres, and printed yellow hubcaps (35394pr0006 front, 44375bpr0019 rear).",
        "interfaces": "Mounted on front spindles and rear drive axles with 6143/4032 adapters.",
        "internal_space": "N/A (external rolling stock).",
        "rc_conflicts": "None — directly retained.",
        "conversion_status": "Retained unchanged (installed on track layout axles)",
    },
}


class KartLibrary(StockLibrary):
    """LDraw library layered with integrated kart custom print overlays and track layout reference parts."""

    @lru_cache(maxsize=None)
    def path(self, part):
        norm = part.lower().replace("\\", "/")
        candidate = PARTS_DIR / norm
        if candidate.is_file():
            return candidate
        return super().path(part)


def fix_stock_pose(raw, mario):
    """Repair documented DBIX reconstruction errors verified against official 72037 PDF."""
    parts = dict(raw)

    # 1. Mario nose (step 641, p. 297) & clean eye tiles (L1532/L1534):
    #    7256.dat clips flush onto the center studs of mustache plate L1608 (7211.dat)
    #    at jumper.p + 10*X (removing the 8 LDU forward air gap from reference_model.py).
    jumper = parts[1607]
    parts[NOSE_INDEX] = replace(parts[NOSE_INDEX], p=jumper.p + 10.0 * X)
    parts[1532] = replace(parts[1532], part=PRINT_MESHES[1532])
    parts[1534] = replace(parts[1534], part=PRINT_MESHES[1534])

    # 1b. Mario rear head connectors (step 666, p. 308), rear cap 11153.dat slopes
    #     (steps 656/658, p. 303 & step 690, p. 316), and Studio-vs-LDraw 3573.dat cap bows:
    #     - DBIX displaced white #3 connectors L1568/L1613 backward by +60 LDU; seat them
    #       onto the blue hinge pin axis [+-20, -498.4, -80.0].
    #     - DBIX misplaced the 4 rear cap 11153.dat slopes (L1794/L1797 lower row, L1809/L1802
    #       upper row) off their true back-of-head bracket frame (ry = parts[1807].r[:,1] =
    #       [0, -0.3827, -0.9239]); seat all four symmetrically at x=+-40 flush onto the rear
    #       bracket (#1803/#1810/#1807/#1795/#1572) so they form a smooth closed rear rim
    #       without jutting backward, and mirror side slope L1770 to x=-80 matching L1746.
    #     - DBIX exported 3573.dat (1x4x1.667 curved bow) with a bottom-referenced Studio
    #       origin instead of LDraw's top-referenced [0..+40] origin, burying Mario's front
    #       brow (#1704/#1709/#1714/#1718) and side cap (#1707/#1708/#1740/#1741) bows inside
    #       his head and exposing raw anti-stud undersides. Shift them outward along their local
    #       normals into their true smooth rounded cap dome envelope.
    for idx, sx in ((1568, 20.0), (1613, -20.0)):
        parts[idx] = replace(parts[idx], p=np.array([sx, -498.4, -80.0]))
    ry_bh = parts[1807].r[:, 1]  # [0, -0.3827, -0.9239] (+Y into head, -Y out back of cap)
    u_out = -ry_bh
    u_up = np.array([0.0, -0.9238795, 0.3826834])
    r_left = axes(np.cross(ry_bh, X), ry_bh, X)
    r_right = axes(np.cross(ry_bh, -X), ry_bh, -X)
    base_low = np.array([0.0, -480.9, -11.5]) + 12.0 * u_out - 4.0 * u_up
    base_hi = base_low + 20.0 * u_up
    parts[1794] = replace(parts[1794], p=base_low + np.array([-40.0, 0.0, 0.0]), r=r_left)
    parts[1797] = replace(parts[1797], p=base_low + np.array([40.0, 0.0, 0.0]), r=r_right)
    parts[1809] = replace(parts[1809], p=base_hi + np.array([-40.0, 0.0, 0.0]), r=r_left)
    parts[1802] = replace(parts[1802], p=base_hi + np.array([40.0, 0.0, 0.0]), r=r_right)
    parts[1770] = replace(parts[1770], p=np.array([-80.0, -518.2, -70.8]))
    for idx in (1704, 1709, 1714, 1718):
        p = parts[idx]
        parts[idx] = replace(p, p=p.p + p.r @ np.array([0.0, -24.0, -26.0]))
    for idx in (1707, 1708, 1740, 1741):
        p = parts[idx]
        parts[idx] = replace(p, p=p.p + p.r @ np.array([0.0, -32.0, -6.0]))

    # 1c. Mario cap upper shell (steps 691-696, pp. 317-318):
    #     - Center & mount L1712 (e6523150_print.dat) upright flush onto the front brow studs.
    #     - Seat L1731 (5274.dat) crown shell cleanly onto L1724/L1732 ([0, -40, 70] in L1723 frame).
    #     - Close the upper cap forward by +23 deg around L1723.p so the rear crown seals
    #       tightly against the rear cap ring and the front visor meets the forehead cleanly.
    cap = {
        n
        for n, line in enumerate(STOCK_SOURCE.read_text(encoding="utf-8-sig").splitlines(), 1)
        if n in mario and "0.8788" in line
    }
    piv = parts[1723].p.copy()
    r0 = parts[1723].r
    parts[1712] = replace(
        parts[1712],
        part=PRINT_MESHES[1712],
        p=piv + r0 @ np.array([0.0, 38.5, -154.0]),
        r=r0 @ axes(-X, Z, Y),
    )
    cover = parts[1731]
    parts[1731] = replace(cover, p=cover.p + r0 @ np.array([0.0, -40.0, 70.0]))
    roll = rotation(X, 23.0)
    seat_shift = np.array([0.0, 13.5, 15.0])
    for n in cap:
        p = parts[n]
        parts[n] = replace(p, p=piv + roll @ (p.p - piv) + seat_shift, r=roll @ p.r)

    # 1d. Mario neck ball-socket connector L1604 (93571.dat) & neck axle L1174 (24316.dat):
    #     DBIX placed 93571 horizontally at the ball origin so its axle end missed head axle L1605 by 40 LDU
    #     (detaching the 351-piece head assembly). Seat 93571 vertically at midpoint y=-398.4 so its ball cup
    #     (local z=-20) seats concentrically on ball L1181 (-378.4) and its end axlehole (local z=+20, axis Y)
    #     engages head axle L1605 (-418.4, axis X); pull L1174 1.0 LDU flush with L1181 ball outer surface.
    parts[1604] = replace(
        parts[1604],
        p=np.array([0.0, -398.4, -110.0]),
        r=axes(-Z, X, -Y),
    )
    parts[1174] = replace(
        parts[1174],
        p=parts[1174].p + np.array([0.0, 1.0, 0.0]),
    )

    # 2. Front and rear wheels + printed yellow hubcaps:
    for side, front, rear in (
        (-1, (776, 777, 778), (807, 803, 801)),
        (1, (1969, 1972, 1973), (802, 812, 811)),
    ):
        x, y, z = parts[front[2]].p
        axle_frame = axes(-side * Z, Y, side * X)
        cap_frame = axes(Y, -side * X, side * Z)
        for n in front[:2]:
            parts[n] = replace(parts[n], p=np.array([186.8 * side, y, z]), r=axle_frame)
        parts[front[2]] = replace(
            parts[front[2]],
            part=PRINT_MESHES[front[2]],
            p=np.array([x, y, z]),
            r=cap_frame,
        )
        wheel = parts[rear[0]]
        for n in rear[:2]:
            parts[n] = replace(parts[n], p=wheel.p, r=axle_frame)
        parts[rear[2]] = replace(
            parts[rear[2]],
            part=PRINT_MESHES[rear[2]],
            p=np.array([side * 237.0, *wheel.p[1:]]),
            r=cap_frame,
        )

    # 3. Exhaust yellow-striped & plain half-cylinders (L872/874 left, L887/890 right):
    #    DBIX shifted all four 24593 halves off the 60474..79850 barrel axis. Seat both
    #    halves squarely between 60474 (L873/L886) and 79850 (L875/L888), with BOTH yellow
    #    stripes facing symmetrically outward on left and right exhausts (step 366, p. 194).
    for tip_idx, outer_idx, inner_idx, outer_yaw in (
        (875, 874, 872, 0.0),
        (888, 887, 890, 180.0),
    ):
        tip = parts[tip_idx]
        cyl_p = tip.p + tip.r @ np.array([0.0, 16.0, 0.0])
        parts[outer_idx] = replace(
            parts[outer_idx],
            part=PRINT_MESHES[outer_idx],
            p=cyl_p,
            r=tip.r @ rotation(Y, outer_yaw),
        )
        parts[inner_idx] = replace(
            parts[inner_idx],
            p=cyl_p,
            r=tip.r @ rotation(Y, outer_yaw + 180.0),
        )

    # 4. Hood M emblem (L1464, 7212p01.dat):
    #    Keep RAW upright orientation (do NOT rotate Y by 180!), center x=0,
    #    and lift +9 LDU along outward normal (-Y_local) so it seats on L1455/L1458 cleanly.
    emblem = parts[1464]
    out_normal = emblem.r @ np.array([0.0, -1.0, 0.0])
    parts[1464] = replace(
        emblem,
        p=np.array([0.0, emblem.p[1], emblem.p[2]]) + 9.0 * out_normal,
    )

    # 4b. Hood rear underside brackets L1425 & L1433 (6970.dat):
    #     DBIX dropped these to y_raw=-90.9 (below the front bumper). Seat them under
    #     the hood rear frame (near L1420) matching the hood slope.
    for idx, sx in ((1425, -10.0), (1433, 10.0)):
        parts[idx] = replace(parts[idx], p=np.array([sx, -252.0, -455.0]))

    # 5. Front steering track rods L743 & L771 (32005.dat):
    #    Connect ball joints at [+-40, -149.7, -356] horizontally out to [+-140, -149.7, -356].
    parts[743] = replace(parts[743], p=np.array([40.0, -149.7, -356.0]), r=axes(-Z, Y, X))
    parts[771] = replace(parts[771], p=np.array([-40.0, -149.7, -356.0]), r=axes(Z, Y, -X))

    # 6. Central chassis longitudinal 11M Technic beams L770 & L786 (64290.dat, step 37):
    #    Sit symmetrically at x=+-30, y=-123.4, z=-240 along Z (r=I).
    parts[770] = replace(parts[770], p=np.array([30.0, -123.4, -240.0]), r=I)
    parts[786] = replace(parts[786], p=np.array([-30.0, -123.4, -240.0]), r=I)

    return parts, cap


def to_kart_frame(parts, rear_y, rear_z):
    """Transform stock DBIX world frame into canonical Kart frame (rear axle = 0,0,0; +Z fwd, -Y up)."""
    origin = np.array([0.0, rear_y, rear_z])
    out = {}
    for idx, p in parts.items():
        out[idx] = replace(
            p,
            name=f"{p.name} (#{idx})",
            p=STOCK_TO_KART @ (p.p - origin),
            r=STOCK_TO_KART @ p.r,
        )
    return out


def classify_stock_parts(parts_raw, parts_kart, mario, cap):
    """Partition all 1,972 placements cleanly with zero duplicates and zero orphans."""
    groups = defaultdict(list)
    wheel_ids = {776, 777, 778, 1969, 1972, 1973, 807, 803, 801, 802, 812, 811}
    steering_mech_ids = set(range(725, 749)) - {742, 744} | {771, 772, 773, 774, 780, 781, 784, 787, 1282, 1970, 1971}
    # Separate front axle knuckles/spindles/crossbeams from internal steering linkage
    front_axle_ids = {
        727, 728, 729, 730, 745, 746, 747, 772, 773, 774, 780, 781, 784, 787,
        1282, 1969, 1970, 1971,
    } - wheel_ids
    steering_linkage_ids = {
        731, 732, 733, 734, 735, 736, 737, 738, 739, 740, 741, 743, 748, 771,
        142, 158, 148, 200, 143, 144, 145, 147, 201, 203, 204, 205, 858, 861,
    }
    column_ids = set(range(1294, 1303))
    exhaust_ids = set(range(872, 901))
    hood_ids = set(range(1406, 1471)) | {10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 46, 47, 48, 49, 50, 51, 52, 53, 84, 1974}
    # Include white side trim on hood (L22..39, L54..75, L1860..1863; L1864 is a blue bumper 1x1 plate)
    hood_trim_ids = {
        i for i in parts_kart
        if i not in mario and (
            22 <= i <= 39 or 54 <= i <= 75 or 1860 <= i <= 1863
        )
    }
    engine_intake_ids = {
        495, 496, 497, 568, 569, 570, 573, 579, 580, 581, 582, 583, 584, 585, 586,
        596, 597, 598, 599, 600, 901, 902, 903, 906, 908, 909, 913, 914, 916, 917,
        918, 920, 926, 927,
    }
    hood_all = (hood_ids | hood_trim_ids) & set(parts_kart)

    for idx, p in sorted(parts_kart.items()):
        kp = p.p
        if idx in mario:
            if idx in cap or (parts_raw[idx].p[1] < -496 and p.color == 4):
                sec = "mario-cap"
            elif parts_raw[idx].p[1] < -372 and idx not in (1480, 1481, 1892, 1894):
                sec = "mario-head"
            else:
                sec = "mario-body"
        elif idx == 83:
            sec = "brick-separator"
        elif is_stand(idx, parts_raw[idx], mario):
            sec = "display-stand"
        elif idx in wheel_ids:
            sec = "wheel-assemblies"
        elif idx in column_ids:
            sec = "steering-wheel-and-column"
        elif idx in exhaust_ids:
            sec = "exhaust-assemblies"
        elif idx in hood_all and kp[2] > 370:
            sec = "red-front-hood"
        elif idx in steering_linkage_ids:
            sec = "original-steering-mechanism"
        elif idx in front_axle_ids:
            sec = "front-axle"
        elif kp[2] > 380:
            if p.color == 15 and kp[1] < -5:
                sec = "white-front-shoulders"
            elif p.color in (1, 19, 71, 72, 0) and kp[1] >= -15 and abs(kp[0]) >= 60:
                sec = "blue-lower-bumper"
            elif p.color == 1 and kp[2] > 470:
                sec = "blue-lower-bumper"
            elif p.color == 15 and kp[1] >= -5 and abs(kp[0]) >= 80:
                sec = "white-front-shoulders"
            else:
                sec = "front-axle" if kp[2] < 430 else "blue-lower-bumper"
        elif abs(kp[0]) > 115 and 95 <= kp[2] <= 325:
            sec = "left-side-pod" if kp[0] < 0 else "right-side-pod"
        elif idx in engine_intake_ids or (kp[2] < -15 and kp[1] < -20 and abs(kp[0]) <= 125):
            sec = "engine-housing"
        elif -50 <= kp[2] <= 55 and abs(kp[0]) > 95:
            sec = "rear-axle"
        elif -40 <= kp[2] <= 60 and kp[1] >= -20:
            sec = "rear-axle"
        elif 55 < kp[2] < 270 and kp[1] < -25 and abs(kp[0]) <= 118:
            sec = "cockpit-and-seat"
        elif 95 <= kp[2] <= 330 and abs(kp[0]) > 85 and p.color in (1, 4, 15):
            sec = "left-side-pod" if kp[0] < 0 else "right-side-pod"
        elif idx in (90, 94, 223, 224, 143, 144, 145, 201, 203, 205) or (
            p.part in ("89678.dat", "32064a.dat", "99780.dat", "99207.dat", "36840.dat", "36841.dat")
            and abs(kp[0]) > 45
        ):
            sec = "internal-mounting-structures"
        else:
            sec = "original-structural-chassis"
        groups[sec].append(p)
    return dict(groups)


def build_stock_reference():
    lib = KartLibrary(Path("build/ldraw/library/ldraw"))
    ensure_prints(lib)
    raw, records, mario = read_stock(lib)
    fixed_raw, cap = fix_stock_pose(raw, mario)
    rl = fixed_raw[803].p
    rear_y, rear_z = float(rl[1]), float(rl[2])
    kart_parts = to_kart_frame(fixed_raw, rear_y, rear_z)
    sections = classify_stock_parts(fixed_raw, kart_parts, mario, cap)
    total = sum(len(v) for v in sections.values())
    if total != 1972:
        raise RuntimeError(f"Stock reconciliation mismatch: {total} != 1972")
    return lib, fixed_raw, kart_parts, records, mario, cap, sections


def write_mpd(path: Path, title: str, sections: dict[str, list[Placement]]):
    lines = [f"0 FILE {path.name}", f"0 {title}", "0 Name: " + path.name]
    for name in sections:
        lines.append(f"1 16 0 0 0 1 0 0 0 1 0 0 0 1 {name}.ldr")
    lines.append("0 NOFILE")
    for name, plist in sections.items():
        lines.extend(["", f"0 FILE {name}.ldr", f"0 {name}"])
        for p in plist:
            lines.append(p.line())
        lines.append("0 NOFILE")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_stock_reference(out_dir: Path):
    lib, fixed_raw, kart_parts, records, mario, cap, sections = build_stock_reference()
    stock_dir = out_dir / "stock"
    sub_dir = stock_dir / "subassemblies"
    sub_dir.mkdir(parents=True, exist_ok=True)

    write_mpd(stock_dir / "stock-72037.mpd", "LEGO 72037 Corrected Stock Reference (integrated kart)", sections)
    for name, plist in sections.items():
        content = [f"0 {name} ({len(plist)} pcs)", f"0 Name: {name}.ldr"] + [p.line() for p in plist]
        (sub_dir / f"{name}.ldr").write_text("\n".join(content) + "\n", encoding="utf-8")

    # Build decomposition.json
    decomp = {"total_pieces": 1972, "mario_pieces": 795, "stand_pieces": 65, "separator_pieces": 1, "kart_pieces": 1111, "subassemblies": {}}
    for name, plist in sections.items():
        mins, maxs = [], []
        for p in plist:
            lo, hi = lib.bounds(p.part)
            corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            wc = (corners @ p.r.T) + p.p
            mins.append(wc.min(0))
            maxs.append(wc.max(0))
        mn = np.min(mins, 0)
        mx = np.max(maxs, 0)
        entry = {
            "piece_count": len(plist),
            "bbox_min_ldu": [round(float(v), 1) for v in mn],
            "bbox_max_ldu": [round(float(v), 1) for v in mx],
            "size_mm": [round(float(v * 0.4), 1) for v in (mx - mn)],
        }
        if name in SUBASSEMBLY_META:
            entry.update(SUBASSEMBLY_META[name])
        decomp["subassemblies"][name] = entry

    (stock_dir / "decomposition.json").write_text(json.dumps(decomp, indent=2) + "\n", encoding="utf-8")
    return lib, kart_parts, records, mario, sections, decomp


if __name__ == "__main__":
    out = Path("build/72037-rc-kart-m1")
    lib, kart_parts, records, mario, sections, decomp = export_stock_reference(out)
    print("Exported stock reference. Subassembly counts:")
    for k, v in sections.items():
        print(f"  {k:32s}: {len(v):4d} pcs")
