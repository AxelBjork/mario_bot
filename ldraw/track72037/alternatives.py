"""Wheel interface audit and rack/bellcrank comparisons."""
from dataclasses import asdict, replace
import math

import numpy as np

from geometry import I, O, X, Y, Z, Placement
from revision_validation import hit
from validate import Inspection, clean

from steering import socket_family_screen, sweep_row


def wheel_interface(library):
    # 42214 steps 393 and 395 show the same rim and tyre on two wheel
    # assemblies, with the three-pin family on the unpowered front.
    hub = Placement("92909 hub", "92909.dat", 72, O, I)
    rim = Placement("56908 original rim", "56908.dat", 0, -20*Z, I)
    check = object.__new__(Inspection)
    check.lib = library
    pegs = [(p, r[:, 1]) for p, r, trail in
            library.references(hub.part, lambda name: name == "connect.dat")]
    bores = [rim.p+p for p, _, trail in
             library.references(rim.part, lambda name: name == "connhole.dat") if len(trail) == 1]
    matches = [
        {"hub_pin_base_ldu": clean(p), "rim_hole_ldu": clean(min(bores, key=lambda q:
             np.linalg.norm(q-(p-10*direction)))), "centre_error_ldu": float(min(
                 np.linalg.norm(q-(p-10*direction)) for q in bores))}
        for p,direction in pegs
    ]
    holder = Placement("11949 kingpin holder", "11949.dat", 71, O, I)
    return {
        "holder": "11949.dat", "separate_rotating_hub": "92909.dat",
        "catalog_assembly": "11949c01",
        "rim": rim.part,
        "three_pin_axes_align": len(matches) == 3 and all(m["centre_error_ldu"] < .002 for m in matches),
        "three_pin_matches": matches,
        "trial_rim_to_hub_seated_offset_ldu": -20,
        "trial_hub_to_holder_offset_ldu": -30,
        "unsuppressed_seated_mesh_crossing": bool(hit(check, hub, rim)),
        "unsuppressed_hub_to_holder_crossing_at_trial_offset": bool(
            hit(check, holder, replace(hub, p=-30*Z))),
        "scrub_at_trial_seats_mm": 20.0,
        "physical_reference": {
            "url": "https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6597350.pdf#page=246",
            "scope": "Set 42214 step 395 shows the stock rim/tyre attaching without a centre axle on "
                     "the related 11950/92909 front hub. This supports three-pin fit. The V4 cap "
                     "adapter, holder-to-hub CAD seating and swivel clearance are open.",
        },
        "other_geometry_examined": {
            "11950.dat": "Same hub family. Needs a separate keyed steering arm.",
            "23801.dat": "Slotted axle-hole arms. Needs separate towballs. Shares the deep front hub envelope.",
            "32495c01.dat": "Official shortcut includes a four-ball holder and 32496 hub. "
                            "Its pin base is 40 LDU outboard of the ball-line kingpin, "
                            "giving a longer nominal offset with this rim.",
        },
    }


def assess(library):
    data = {"wheel_interface_audit": wheel_interface(library), "candidates": {}}
    for mode in ("rack", "bellcrank"):
        (link, points), n = socket_family_screen(mode)
        if mode == "bellcrank":
            # 3:1 trial steering reduction, independent of the rear gearboxes.
            # Exact shaft supports and tooth engagement are open.
            link = replace(link, crank_ratio=3.0)
            points = [sweep_row(link, r["motor_deg"]*3) for r in points]
        end = points[-1]
        data["candidates"][mode] = {
            "scope": "linkage kinematics only",
            "non_singular_neutral_layouts_screened": n,
            "layout": asdict(link), "last_screened_useful_pose": end, "points": points,
            "rms_per_wheel_error_deg": math.sqrt(np.mean([
                r[f"{side}_error_deg"]**2 for side in ("left", "right") for r in points])),
            "estimated_pinion_or_crank_range_total_deg": 2*end["motor_deg"],
            "assembly_cad_acceptance": False,
            "assembly_parts_and_incremental_procurement_validated": False,
            "stop_and_calibration_reserve_verified": False,
        }
    return data
