"""Step 5: Preliminary Milestone 1 CAD geometry & steering validation for V5Kart."""
import json
import math
from pathlib import Path
import numpy as np

from geometry import X, Y, Z, rotation
from validate import Inspection
from vehicle_layout import mesh_points


def _tyre_ground_clearance(lib, placements):
    tyres = [
        next(p for p in placements if p.name == "drive-right tyre"),
        next(p for p in placements if p.name == "right original tyre"),
    ]
    rear, front = tyres
    r_rear = float(lib.bounds(rear.part)[1][1])
    r_front = float(lib.bounds(front.part)[1][1])
    slope = (front.p[1] + r_front - rear.p[1] - r_rear) / (front.p[2] - rear.p[2])
    norm = math.sqrt(1.0 + slope ** 2)
    best = (1e9, "")
    for p in placements:
        if any(k in p.name for k in ("tyre", "rim")):
            continue
        verts = mesh_points(lib, [p])
        ground_y = rear.p[1] + r_rear + slope * (verts[:, 2] - rear.p[2])
        margin_mm = float(min(ground_y - verts[:, 1])) * 0.4 / norm
        if margin_mm < best[0]:
            best = (margin_mm, p.name)
    return {"minimum_mm": round(best[0], 3), "limiting_part": best[1]}


def _crossings_between(check, group_a, group_b, objs):
    aabbs = {}
    for p in group_a + group_b:
        if p.name not in aabbs:
            pts = mesh_points(check.lib, [p])
            aabbs[p.name] = (pts.min(0), pts.max(0))
    hits = []
    for a in group_a:
        amin, amax = aabbs[a.name]
        for b in group_b:
            if a.name == b.name:
                continue
            bmin, bmax = aabbs[b.name]
            if np.all(np.minimum(amax, bmax) - np.maximum(amin, bmin) > 0.05) and check.crosses(a, b, objs):
                hits.append([a.name, b.name])
    return hits


def validate_v5_m1(kart, out_path: Path | None = None):
    """Run scoped Milestone 1 geometry, swept-wheel, electronics, and steering-wheel checks."""
    check = object.__new__(Inspection)
    check.lib = kart.lib

    posed_0 = kart.flat(0.0, include_mario=True, include_body=True)
    clearance = _tyre_ground_clearance(kart.lib, posed_0)

    # Check steered front-wheel swept clearance across [-25, 0, +25] deg
    body_check_secs = ("front-bumper-shoulders", "front-hood", "left-pod", "right-pod", "front-frame")
    body_parts = [p for sec in body_check_secs for p in kart.sections[sec]]
    body_objs = {p.name: check.object(p) for p in body_parts}

    wheel_swept_hits = {}
    for angle in (-25.0, 0.0, 25.0):
        posed = kart.flat(angle, include_mario=False, include_body=True)
        front_wheels = [
            p for p in posed
            if any(w in p.name for w in ("original tyre", "original rim", "yellow hubcap", "hubcap adapter"))
        ]
        objs = {**body_objs, **{p.name: check.object(p) for p in front_wheels}}
        hits = _crossings_between(check, front_wheels, body_parts, objs)
        wheel_swept_hits[f"{angle:g}_deg"] = hits

    # Check electronics vs Mario and vs bodywork
    electronics = [
        p for p in posed_0
        if p.part in ("t1116c01.dat", "t1190c01.dat", "22169.dat")
    ]
    mario_parts = [p for sec in ("mario-body", "mario-head", "mario-cap") for p in kart.sections[sec]]
    body_all = [
        p for sec in ("front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies")
        for p in kart.sections[sec]
    ]
    all_objs = {p.name: check.object(p) for p in electronics + mario_parts + body_all}
    elec_vs_mario = _crossings_between(check, electronics, mario_parts, all_objs)
    elec_vs_body = _crossings_between(check, electronics, body_all, all_objs)

    # Check functional steering wheel rotation direction & travel:
    # At angle = +25 deg (right turn), verify wheel_2741 rotates CW when viewed from Mario looking forward (-col_dir)
    w0 = next(p for p in kart.flat(0.0) if p.part == "2741.dat")
    w_right = next(p for p in kart.flat(25.0) if p.part == "2741.dat")
    # Vector in wheel plane (local +X of 2741.dat)
    v0 = w0.r @ X
    v1 = w_right.r @ X
    view_dir = -kart.col_dir  # looking from Mario forward along steering column
    signed_angle_deg = math.degrees(math.atan2(float(np.dot(np.cross(v0, v1), view_dir)), float(np.dot(v0, v1))))
    wheel_cw_on_right_turn = bool(24.0 < signed_angle_deg < 26.0)

    # Check overall V5 footprint (mm)
    all_pts = mesh_points(kart.lib, posed_0)
    dims_mm = [round(float(v * 0.4), 1) for v in (all_pts.max(0) - all_pts.min(0))]

    report = {
        "milestone": "Milestone 1 — Architecture & Appearance Review",
        "build_ready": False,
        "physical_evidence_recorded": False,
        "dimensions_and_baseline": {
            "wheelbase_mm": kart.wheelbase_mm,
            "front_track_mm": kart.front_track_mm,
            "rear_track_mm": kart.rear_track_mm,
            "equivalent_steering_range_deg": kart.steer_limit_deg,
            "nominal_turning_radius_mm": 481.0,
            "scrub_radius_mm": 20.0,
            "rear_gear_reduction": "3:1",
            "rear_bearing_span_mm": 24.0,
            "rear_wheel_overhang_mm": 16.0,
            "overall_bbox_width_height_length_mm": dims_mm,
            "total_cad_placements": len(posed_0),
        },
        "ground_clearance": clearance,
        "front_wheel_swept_crossings": {
            k: {"count": len(v), "pairs": v[:20]} for k, v in wheel_swept_hits.items()
        },
        "electronics_clearance": {
            "electronics_vs_mario_count": len(elec_vs_mario),
            "electronics_vs_mario_pairs": elec_vs_mario[:20],
            "electronics_vs_bodywork_count": len(elec_vs_body),
            "electronics_vs_bodywork_pairs": elec_vs_body[:20],
        },
        "functional_steering_wheel": {
            "coupled_via": "Centerline 88013 -> 12T bevel pair -> vertical transfer shaft + rack/pinion + 61903 U-joint -> 2741 wheel",
            "wheel_rotation_at_plus_25deg_right_turn_deg": round(signed_angle_deg, 3),
            "cw_viewed_from_driver_on_right_turn": wheel_cw_on_right_turn,
        },
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    from v5_model import V5Kart
    kart = V5Kart()
    rep = validate_v5_m1(kart, Path("models/72037-rc-v5-m1/validation-m1.json"))
    print(json.dumps(rep, indent=2))
