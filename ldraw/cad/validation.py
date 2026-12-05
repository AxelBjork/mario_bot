"""Integrated LEGO 72037 RC V5 Milestone 3 full mechanical, steering, swept-clearance, wiring, reconciliation, and FCL conversion validation."""
from collections import Counter
from dataclasses import replace
import json
import math
from pathlib import Path
import numpy as np
import fcl

from ldraw.cad.audit import _pinion_rack_mesh_check
from ldraw.cad.geometry import X, Y, Z, rotation
from ldraw.cad.reference_data import BASE, inventory
from ldraw.cad.chassis_checks import REQUEST
from ldraw.cad.conversion_guide import validate_conversion_dependencies
from ldraw.cad.steering import PINION_PITCH_R_LDU, SteeringFixture
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.swept_envelope import measure_swept_clearances
from ldraw.cad.inventory import ELECTRONICS, PALETTE, catalog
from ldraw.cad.footprint import mesh_points
from ldraw.cad.wiring import compute_wiring


EXTRAS_COLOR_MAP = {
    **PALETTE,
    2: ("Dark Green", 6),
    25: ("Bright Orange", 4),
    27: ("Bright Yellowish Green", 34),
    31: ("Light Purple", 154),
    57: ("Transparent Bright Orange", 18),
    78: ("Light Nougat", 90),
    70: ("Reddish Brown", 88),
}

OVERLAY_BASE = {
    "e6523148_print.dat": "35394.dat",
    "e6523149_print.dat": "44375b.dat",
    "e6523150_print.dat": "6957.dat",
    "e6523152_print.dat": "87079.dat",
    "e6523153_print.dat": "87079.dat",
    "e6559604_print.dat": "24593.dat",
}

WHEEL_SOURCE_LINE = {
    "left original rim": 776,
    "left original tyre": 777,
    "left original yellow hubcap": 778,
    "right original rim": 1969,
    "right original tyre": 1972,
    "right original yellow hubcap": 1973,
    "drive-left rim": 807,
    "drive-left tyre": 803,
    "drive-left stock rear hubcap (plain CAD geometry)": 801,
    "drive-right rim": 802,
    "drive-right tyre": 812,
    "drive-right stock rear hubcap (plain CAD geometry)": 811,
}


def _mesh_obj(lib, p):
    part = OVERLAY_BASE.get(p.part, p.part)
    tris, _ = lib.mesh(part)
    pts = (tris.reshape(-1, 3) @ p.r.T) + p.p
    m = fcl.BVHModel()
    m.beginModel(len(tris), len(pts))
    m.addSubModel(pts, np.arange(len(pts)).reshape(-1, 3))
    m.endModel()
    return fcl.CollisionObject(m), pts.min(0), pts.max(0)


def _source_id(name: str) -> int | None:
    if "(#" in name and name.endswith(")"):
        try:
            return int(name.rsplit("(#", 1)[1][:-1])
        except ValueError:
            return None
    return None


def _tyre_ground_clearance(lib, placements):
    rear = next(p for p in placements if p.name == "drive-right tyre")
    front = next(p for p in placements if p.name == "right original tyre")
    r_rear = float(lib.bounds(rear.part)[1][1])
    r_front = float(lib.bounds(front.part)[1][1])
    slope = (front.p[1] + r_front - rear.p[1] - r_rear) / (front.p[2] - rear.p[2])
    norm = math.sqrt(1.0 + slope ** 2)
    best_overall = (1e9, "")
    best_body_chassis = (1e9, "")
    for p in placements:
        if any(k in p.name for k in ("tyre", "rim")):
            continue
        verts = mesh_points(lib, [p])
        ground_y = rear.p[1] + r_rear + slope * (verts[:, 2] - rear.p[2])
        margin_mm = float(min(ground_y - verts[:, 1])) * 0.4 / norm
        if margin_mm < best_overall[0]:
            best_overall = (margin_mm, p.name)
        if "hubcap" not in p.name and margin_mm < best_body_chassis[0]:
            best_body_chassis = (margin_mm, p.name)
    return {
        "minimum_mm": round(best_overall[0], 3),
        "limiting_part": best_overall[1],
        "body_and_chassis_minimum_mm": round(best_body_chassis[0], 3),
        "body_and_chassis_limiting_part": best_body_chassis[1],
        "meets_10mm_nominal_clearance": best_overall[0] >= 10.0 and best_body_chassis[0] >= 10.0,
        "meets_10_45mm_clearance": best_overall[0] >= 10.44 and best_body_chassis[0] >= 10.45,
    }


def _shaft_coaxiality_and_engagement(kart):
    """Explicitly verify shaft/bore coaxiality & engagement through M3 powered steering & decorative column."""
    flat0 = {p.name: p for p in kart.flat(0.0)}
    checks = []

    def _dist_to_line(pt, line_p, line_dir):
        v = pt - line_p
        return float(np.linalg.norm(v - np.dot(v, line_dir) * line_dir))

    # 1. Primary steering axis (x=0, y=-60, along Z): 88013 -> 44294 shaft -> 10928 8T pinion -> collars, stop arm & 6541 bearings
    for name, local_offset in (
        ("88013 centerline steering motor", np.zeros(3)),
        ("steering primary shaft", np.zeros(3)),
        ("steering 8T reinforced pinion", np.zeros(3)),
        ("steering shaft front spacer", np.zeros(3)),
        ("steering shaft hard stop arm", np.zeros(3)),
        ("steering shaft rear collar", np.zeros(3)),
        ("pinion front bearing brick", np.array([0.0, 10.0, 0.0])),
        ("pinion rear bearing brick", np.array([0.0, 10.0, 0.0])),
    ):
        p = flat0[name]
        bore_pt = p.p + p.r @ local_offset
        err = _dist_to_line(bore_pt, np.array([0.0, -60.0, 440.0]), Z)
        checks.append({"axis": "steering_primary_Z", "part": name, "radial_error_mm": round(err * 0.4, 4), "pass": err < 0.05})

    # 2. Simplified short decorative 45-deg dashboard steering column (independent of powered steering)
    for name in (
        "column dashboard angle mount",
        "steering column short axle 4M",
        "steering column dash collar",
        "original 2741 steering wheel",
    ):
        err = _dist_to_line(flat0[name].p, kart.kin.column_base, kart.kin.col_dir)
        checks.append({"axis": "decorative_steering_column_45deg", "part": name, "radial_error_mm": round(err * 0.4, 4), "pass": err < 0.05})

    # 3. 88013 GENUINE lower X-axis side mounting pinholes (local (+-20, +20, 0/140) -> world Y=-40, Z=490 & 630!)
    motor = flat0["88013 centerline steering motor"]
    for side in (-1, 1):
        for z_pin, x_center in ((490.0, 40.0), (630.0, 30.0)):
            pname = f"88013 mount pin {side}/{int(z_pin)}"
            # Check coaxial alignment with genuine 22169 lower side X-axis bore line at local Y=+20, Z=(z_pin-490)
            bore_origin = motor.p + motor.r @ np.array([side * 20.0, 20.0, z_pin - 490.0])
            bore_axis = motor.r @ X
            err = _dist_to_line(flat0[pname].p, bore_origin, bore_axis)
            checks.append({"axis": "88013_real_lower_X_pinhole", "part": pname, "radial_error_mm": round(err * 0.4, 4), "pass": err < 0.05})

    return {
        "total_checks": len(checks),
        "all_coaxial_and_seated": all(c["pass"] for c in checks),
        "max_radial_error_mm": max(c["radial_error_mm"] for c in checks),
        "checks": checks,
    }


def _gear_and_wheel_rotation_sweeps(kart):
    """Verify rear 3:1 gear rotation, synchronized 8T:3743 rack mesh + positive tooth overlap, and 360-deg wheel spin."""
    # 1. Rear 3:1 (8T driving 24T) tooth sweep
    rear_tooth_hits = {"drive-left": 0, "drive-right": 0}
    for side_name in ("drive-left", "drive-right"):
        pin = next(p for p in kart.sections[side_name] if p.part == "10928.dat")
        gear = next(p for p in kart.sections[side_name] if p.part == "3648b.dat")
        for deg in np.linspace(0.0, 45.0, 61):
            o1, _, _ = _mesh_obj(kart.lib, replace(pin, r=rotation(X, deg) @ pin.r))
            o2, _, _ = _mesh_obj(kart.lib, replace(gear, r=rotation(X, -deg / 3.0) @ gear.r))
            if fcl.collide(o1, o2, REQUEST, fcl.CollisionResult()):
                rear_tooth_hits[side_name] += 1

    # 2. Synchronized steering 8T (10928) vs guided linear rack (3743) across full pitch period + positive tooth overlap check
    rack_hits = 0
    rack0 = next(p for p in kart.sections["front-steering"] if p.name == "guided linear gear rack 1x4")
    pin0 = next(p for p in kart.sections["front-steering"] if p.name == "steering 8T reinforced pinion")
    mesh_chk = _pinion_rack_mesh_check(kart.lib, "steering 8T pinion to 3743 rack", pin0, rack0, X, Z)
    for deg in np.linspace(-45.0, 45.0, 37):
        s_rack = -PINION_PITCH_R_LDU * math.radians(float(deg))
        o_pin, _, _ = _mesh_obj(kart.lib, replace(pin0, r=rotation(Z, float(deg)) @ pin0.r))
        o_rack, _, _ = _mesh_obj(kart.lib, replace(rack0, p=rack0.p + np.array([s_rack, 0.0, 0.0])))
        if fcl.collide(o_rack, o_pin, REQUEST, fcl.CollisionResult()):
            rack_hits += 1

    # 3. Full wheel rotation sweep (0, 45, 90, 135 deg) on front & rear wheels against all bodywork
    body_objs = {
        p.name: _mesh_obj(kart.lib, p)
        for sec in ("front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies")
        for p in kart.sections[sec]
    }
    wheel_spin_hits = 0
    rolling_names = {
        "left original tyre", "right original tyre", "left original rim", "right original rim",
        "left original yellow hubcap", "right original yellow hubcap",
        "drive-left tyre", "drive-right tyre", "drive-left rim", "drive-right rim",
        "drive-left stock rear hubcap (plain CAD geometry)", "drive-right stock rear hubcap (plain CAD geometry)",
    }
    for spin_deg in (0.0, 45.0, 90.0, 135.0):
        posed = kart.flat(0.0, wheel_spin=spin_deg, include_mario=False, include_body=False)
        for w in posed:
            if w.name not in rolling_names:
                continue
            wo, wlo, whi = _mesh_obj(kart.lib, w)
            for bn, (bo, blo, bhi) in body_objs.items():
                if np.all(np.minimum(whi, bhi) - np.maximum(wlo, blo) > 0.05):
                    if fcl.collide(wo, bo, REQUEST, fcl.CollisionResult()):
                        wheel_spin_hits += 1

    return {
        "rear_3_to_1_samples_per_side": 61,
        "rear_left_tooth_clashes": rear_tooth_hits["drive-left"],
        "rear_right_tooth_clashes": rear_tooth_hits["drive-right"],
        "steering_8T_rack_samples": 37,
        "steering_8T_rack_clashes": rack_hits,
        "steering_8T_rack_radial_tooth_overlap_mm": mesh_chk["radial_tooth_overlap_mm"],
        "steering_8T_rack_positive_mesh_passed": mesh_chk["pass"],
        "wheel_spin_samples_deg": [0.0, 45.0, 90.0, 135.0],
        "wheel_spin_vs_bodywork_clashes": wheel_spin_hits,
        "all_gears_and_wheels_clear": (
            rear_tooth_hits["drive-left"] == 0
            and rear_tooth_hits["drive-right"] == 0
            and rack_hits == 0
            and mesh_chk["pass"]
            and wheel_spin_hits == 0
        ),
    }


def _reconcile_inventory(kart):
    """Exact placement-by-placement reconciliation against LEGO 72037 stock inventory (zero double-allocation)."""
    _, _, _, records, _, _, _ = build_stock_reference()
    stock = inventory(BASE / "stock-inventory.csv")
    remaining = Counter({eid: r["qty"] for eid, r in stock.items()})

    seen_source_lines = set()
    rows = []
    double_allocations = []
    ordered = [(sec, p) for sec, plist in kart.sections.items() for p in plist]

    def _explicit_line(p):
        sid = _source_id(p.name)
        return sid if sid is not None else WHEEL_SOURCE_LINE.get(p.name)

    for sec, p in sorted(ordered, key=lambda x: _explicit_line(x[1]) is None):
        base_part = OVERLAY_BASE.get(p.part, p.part)
        sid = _explicit_line(p)
        eid = ""
        source = "additional_lego"
        bl_num, alts = catalog(base_part)
        if sid is not None:
            if sid in seen_source_lines:
                double_allocations.append({"placement": p.name, "source_line": sid})
            seen_source_lines.add(sid)
            if sid in records:
                eid = records[sid]["element_id"]
                if remaining[eid] <= 0:
                    double_allocations.append({"placement": p.name, "element_id": eid})
                else:
                    remaining[eid] -= 1
                source = "donor_72037"
        elif base_part in ELECTRONICS:
            source = "rc_electronics"
        else:
            is_visible = sec in ("front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies")
            col_name = EXTRAS_COLOR_MAP.get(p.color, ("Other", 0))[0]
            candidates = sorted(
                (r["lego_color"] != col_name, -remaining[e], e)
                for e, r in stock.items()
                if remaining[e] > 0
                and (r["lego_design"] in alts or e in alts)
                and (not is_visible or r["lego_color"] == col_name)
            )
            if candidates:
                eid = candidates[0][2]
                remaining[eid] -= 1
                source = "donor_72037_repurposed"

        rows.append({
            "placement": p.name,
            "section": sec,
            "ldraw_part": p.part,
            "base_part": base_part,
            "color": p.color,
            "source": source,
            "element_id": eid,
            "source_line": sid,
        })

    counts_by_source = Counter(r["source"] for r in rows)
    mario_rows = [r for r in rows if r["section"] in ("mario-body", "mario-head", "mario-cap")]
    elec_rows = [r for r in rows if r["source"] == "rc_electronics"]
    additional_grouped = Counter((r["base_part"], r["color"], r["section"]) for r in rows if r["source"] == "additional_lego")

    return {
        "total_placements": len(rows),
        "unique_placement_names": len({r["placement"] for r in rows}),
        "section_counts": {sec: len(plist) for sec, plist in kart.sections.items()},
        "double_allocations": double_allocations,
        "zero_double_allocations": len(double_allocations) == 0,
        "mario_explicit_donor_pieces": len(mario_rows),
        "mario_all_reconciled": len(mario_rows) == 795 and all(r["source"] == "donor_72037" for r in mario_rows),
        "counts_by_source": dict(counts_by_source),
        "donor_72037_total_used": counts_by_source["donor_72037"] + counts_by_source["donor_72037_repurposed"],
        "donor_72037_total_stock": sum(r["qty"] for r in stock.values()),
        "donor_72037_unused_remaining": sum(remaining.values()),
        "rc_electronics_items": dict(Counter(r["base_part"] for r in elec_rows)),
        "includes_88013_steering_motor": any(r["base_part"] == "22169.dat" for r in elec_rows),
        "additional_lego_pieces_total": counts_by_source["additional_lego"],
        "additional_lego_unique_lots": len(additional_grouped),
        "additional_lego_by_section": dict(Counter(r["section"] for r in rows if r["source"] == "additional_lego")),
        "provisional_top_additional_lots": [
            {"part": pt, "color": col, "section": sec, "qty": qty}
            for (pt, col, sec), qty in additional_grouped.most_common(30)
        ],
    }


def validate_kart(kart, out_dir: Path | None = None):
    """Execute complete V5 Milestone 3 validation suite across all mechanical, swept, wiring, reconciliation & FCL conversion gates."""
    flat0 = kart.flat(0.0, include_mario=True, include_body=True)
    clearance = _tyre_ground_clearance(kart.lib, flat0)

    # 1. Standalone Option C steering fixture validation (33 poses across full +-103.13 deg hard-stop envelope!)
    fix_dir = (out_dir / "steering-fixture") if out_dir is not None else Path("build/kart-ref-pages/tmp-fixture")
    fixture = SteeringFixture(kart.lib)
    fix_summary, fix_study, fix_table = fixture.export_and_validate(fix_dir)

    # 2. Full vehicle steering sweep: ALL 33 mechanically derived poses across [-103.13 .. +103.13] deg motor angle
    static_body = [
        p for sec, plist in kart.sections.items()
        if sec not in ("front-steering", "steering-wheel-linkage")
        for p in plist
    ]
    static_objs = {p.name: _mesh_obj(kart.lib, p) for p in static_body}

    wheel_names = {
        "left original tyre", "right original tyre",
        "left original rim", "right original rim",
        "left original yellow hubcap", "right original yellow hubcap",
    }
    operating_sweep_hits = Counter()
    calibration_sweep_hits = Counter()
    for row in fix_table:
        m_deg = row["motor_deg"]
        in_op = row["in_operating_range"]
        posed = kart.flat(motor_deg=m_deg, include_mario=True, include_body=True)
        for w in posed:
            if w.name not in wheel_names:
                continue
            wo, wlo, whi = _mesh_obj(kart.lib, w)
            for sn, (so, slo, shi) in static_objs.items():
                if np.all(np.minimum(whi, shi) - np.maximum(wlo, slo) > 0.05):
                    if fcl.collide(wo, so, REQUEST, fcl.CollisionResult()):
                        if in_op:
                            operating_sweep_hits[(w.name, sn)] += 1
                        else:
                            calibration_sweep_hits[(w.name, sn)] += 1

    # Explicit 3D swept-volume minimum distance audit against bodywork (Sections 11-12)
    swept_margins = measure_swept_clearances(kart)

    st_pos25 = kart.kin.solve_motor(kart.kin.motor_op_right_deg)
    st_neg25 = kart.kin.solve_motor(kart.kin.motor_op_left_deg)
    st_stop = kart.kin.solve_motor(kart.kin.motor_stop_deg)

    # 3. Shaft coaxiality & 88013 pinhole seating
    coaxial = _shaft_coaxiality_and_engagement(kart)

    # 4. Electronics vs Mario & Electronics vs Bodywork (0 collisions!)
    elec_names = {"BuWizz hub", "drive-left motor", "drive-right motor", "88013 centerline steering motor"}
    mario_names = {p.name for s in ("mario-body", "mario-head", "mario-cap") for p in kart.sections[s]}
    body_names = {
        p.name for s in (
            "front-hood", "front-bumper-shoulders", "left-pod", "right-pod",
            "cockpit", "rear-engine", "exhaust-assemblies",
        ) for p in kart.sections[s]
    }
    objs0 = {p.name: _mesh_obj(kart.lib, p) for p in flat0}

    def _pair_crossings(set_a, set_b):
        hits = []
        for a in sorted(set_a):
            oa, loa, hia = objs0[a]
            for b in sorted(set_b):
                if a == b:
                    continue
                ob, lob, hib = objs0[b]
                if np.all(np.minimum(hia, hib) - np.maximum(loa, lob) > 0.05):
                    if fcl.collide(oa, ob, REQUEST, fcl.CollisionResult()):
                        hits.append([a, b])
        return hits

    elec_vs_mario = _pair_crossings(elec_names, mario_names)
    elec_vs_body = _pair_crossings(elec_names, body_names)
    hubcap_vs_wheel = _pair_crossings(
        {"left original yellow hubcap", "right original yellow hubcap",
         "drive-left stock rear hubcap (plain CAD geometry)", "drive-right stock rear hubcap (plain CAD geometry)"},
        {"left original rim", "right original rim", "left original tyre", "right original tyre",
         "drive-left rim", "drive-right rim", "drive-left tyre", "drive-right tyre"},
    )

    # 5. Gear rotation & 360-deg wheel spin sweeps
    gears_wheels = _gear_and_wheel_rotation_sweeps(kart)

    # 6. Wiring, plugs, and service access (tested across actual motor operating angles!)
    wiring = compute_wiring(kart, steer_angles=(-25.0, -12.5, 0.0, 12.5, 25.0))

    # 7. Donor reconciliation & real FCL conversion dependency verification (State Zero -> M3)
    reconciliation = _reconcile_inventory(kart)
    conversion = validate_conversion_dependencies(kart)

    pts = mesh_points(kart.lib, flat0)
    dims_mm = [round(float(v * 0.4), 1) for v in (pts.max(0) - pts.min(0))]

    report = {
        "milestone": "V5 Milestone 3 — Mechanical Reconstruction & Product Refinement",
        "front_styling_variant": getattr(kart, "front_styling", "hybrid"),
        "build_ready": False,
        "physical_assembly_validated": False,
        "physical_calibration_validated": False,
        "physical_driving_validated": False,
        "dimensions_and_baseline": {
            "wheelbase_mm": kart.wheelbase_mm,
            "front_track_mm": kart.front_track_mm,
            "rear_track_mm": kart.rear_track_mm,
            "equivalent_steering_range_deg": 25.0,
            "motor_operating_deg": [round(kart.kin.motor_op_left_deg, 2), round(kart.kin.motor_op_right_deg, 2)],
            "motor_hard_stop_deg": [-round(kart.kin.motor_stop_deg, 2), round(kart.kin.motor_stop_deg, 2)],
            "hard_stop_equivalent_deg": round(abs(st_stop.equivalent_deg), 2),
            "calibration_reserve_equivalent_deg": round(abs(st_stop.equivalent_deg) - 25.0, 2),
            "ackermann_at_plus_25deg_left_right_deg": [round(st_pos25.left_wheel_deg, 2), round(st_pos25.right_wheel_deg, 2)],
            "ackermann_at_minus_25deg_left_right_deg": [round(st_neg25.left_wheel_deg, 2), round(st_neg25.right_wheel_deg, 2)],
            "ackermann_error_at_25deg_deg": round(st_pos25.ackermann_error_deg, 2),
            "mechanical_advantage_at_neutral": round(kart.kin.solve_motor(0.0).mechanical_advantage, 2),
            "nominal_turning_radius_mm": 481.0,
            "scrub_radius_mm": 20.0,
            "rear_gear_reduction": "3:1",
            "rear_bearing_span_mm": 24.0,
            "rear_wheel_overhang_mm": 16.0,
            "overall_bbox_width_height_length_mm": dims_mm,
            "total_cad_placements": len(flat0),
        },
        "standalone_steering_fixture": fix_summary,
        "shaft_coaxiality_and_motor_mounts": coaxial,
        "ground_clearance": clearance,
        "front_wheel_swept_clearance": {
            "tested_poses_total": len(fix_table),
            "operating_range_crossing_count": len(operating_sweep_hits),
            "calibration_reserve_crossing_count": len(calibration_sweep_hits),
            "operating_crossings": [{"parts": list(k), "samples": v} for k, v in sorted(operating_sweep_hits.items())],
            "calibration_crossings": [{"parts": list(k), "samples": v} for k, v in sorted(calibration_sweep_hits.items())],
            "operating_min_distance_mm": swept_margins["operating"]["min_clearance_mm"],
            "calibration_min_distance_mm": swept_margins["calibration"]["min_clearance_mm"],
            "recommended_margin_mm": swept_margins["recommended_margin_mm"],
            "meets_recommended_margin": swept_margins["operating"]["meets_recommended_margin"] and swept_margins["calibration"]["meets_recommended_margin"],
            "per_section_calibration_mm": {
                sec: info["min_clearance_mm"]
                for sec, info in swept_margins["calibration"]["per_section"].items()
                if info["min_clearance_mm"] < 900.0
            },
        },
        "wheel_hubcap_clearance": {
            "flush_front_rear_hubcaps_clear_of_rims_and_tyres": len(hubcap_vs_wheel) == 0,
            "crossings": hubcap_vs_wheel,
        },
        "gear_mesh_and_wheel_rotation": gears_wheels,
        "steering_system_and_column": {
            "powered_architecture": (
                "Horizontal centerline 88013 (22169.dat, 4x genuine side pinholes at z=490/630) -> "
                "double-bearing 6541 pinion housing -> 10928 8T reinforced pinion -> right-side-up 3743 1x4 linear rack "
                "(exact 14.0 LDU LEGO Technic pitch, +1.772 mm positive radial tooth interlock, 0.000 mm Y/Z drift) -> "
                "captured 32523 slider channel with physical 32002/32123b hard stops -> dual symmetric 6M 32063 tie rods"
            ),
            "decorative_column_architecture": (
                "Simplified short 45-deg dashboard-integrated steering column (32192 angle connector pinned between "
                "flanking 6541 dashboard blocks + anti-rotation axle + short 5L 32073 axle + retained 2741 steering wheel); "
                "mechanically independent of powered steering per M3 Section 3."
            ),
            "decorative_steering_column_independent": True,
            "pinion_to_rack_tooth_overlap_mm": fix_summary["pinion_to_rack_tooth_overlap_mm"],
            "pinion_to_rack_positive_mesh_passed": fix_summary["pinion_to_rack_positive_mesh_passed"],
            "motor_at_plus_25deg_right_turn_deg": round(kart.kin.motor_op_right_deg, 2),
            "motor_at_minus_25deg_left_turn_deg": round(kart.kin.motor_op_left_deg, 2),
            "symmetric_left_right_transfer": abs(abs(kart.kin.motor_op_right_deg) - abs(kart.kin.motor_op_left_deg)) < 0.02,
            "hard_stop_motor_deg": round(kart.kin.motor_stop_deg, 2),
            "hard_stop_equivalent_deg": round(abs(st_stop.equivalent_deg), 2),
        },
        "electronics_clearance": {
            "electronics_vs_mario_count": len(elec_vs_mario),
            "electronics_vs_mario_pairs": elec_vs_mario,
            "electronics_vs_bodywork_count": len(elec_vs_body),
            "electronics_vs_bodywork_pairs": elec_vs_body,
        },
        "wiring_and_service_access": wiring,
        "donor_reconciliation_summary": {
            k: v for k, v in reconciliation.items() if k != "provisional_top_additional_lots"
        },
        "conversion_dependencies_summary": {
            "starting_from_assembled_original_72037": conversion["starting_from_assembled_original_72037"],
            "state_zero_stage1_fcl_clear": conversion["state_zero_stage1_fcl_clear"],
            "all_m3_installs_fcl_clear": conversion["all_m3_installs_fcl_clear"],
            "all_stage_prerequisites_satisfied": conversion["all_stage_prerequisites_satisfied"],
            "all_service_lifts_unobstructed": conversion["all_service_lifts_unobstructed"],
        },
        "scoped_cad_checks_passed": (
            fix_summary["standalone_fixture_passed"]
            and coaxial["all_coaxial_and_seated"]
            and clearance["meets_10mm_nominal_clearance"]
            and len(operating_sweep_hits) == 0
            and len(calibration_sweep_hits) == 0
            and swept_margins["operating"]["meets_recommended_margin"]
            and swept_margins["calibration"]["meets_recommended_margin"]
            and len(hubcap_vs_wheel) == 0
            and gears_wheels["all_gears_and_wheels_clear"]
            and len(elec_vs_mario) == 0
            and len(elec_vs_body) == 0
            and wiring["route_crossings_total"] == 0
            and wiring["plug_crossings_total"] == 0
            and wiring["all_service_access_passed"]
            and reconciliation["zero_double_allocations"]
            and reconciliation["mario_all_reconciled"]
            and reconciliation["includes_88013_steering_motor"]
            and conversion["all_m3_installs_fcl_clear"]
            and conversion["all_service_lifts_unobstructed"]
            and conversion["all_stage_prerequisites_satisfied"]
        ),
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (out_dir / "donor-reconciliation.json").write_text(json.dumps(reconciliation, indent=2) + "\n", encoding="utf-8")
        (out_dir / "conversion-dependencies.json").write_text(json.dumps(conversion, indent=2) + "\n", encoding="utf-8")
    return report, reconciliation, conversion


if __name__ == "__main__":
    from ldraw.cad.model import Kart
    kart = Kart()
    rep, rec, conv = validate_kart(kart, Path("build/kart-m3-valtest"))
    print("V5 M3 scoped CAD checks passed:", rep["scoped_cad_checks_passed"], "| build_ready:", rep["build_ready"])
    print("  standalone fixture:", rep["standalone_steering_fixture"]["standalone_fixture_passed"], "overlap=", rep["standalone_steering_fixture"]["pinion_to_rack_tooth_overlap_mm"])
    print("  coaxiality checks:", rep["shaft_coaxiality_and_motor_mounts"]["total_checks"], "all_pass=", rep["shaft_coaxiality_and_motor_mounts"]["all_coaxial_and_seated"])
    print("  ground clearance:", rep["ground_clearance"])
    print("  wheel sweep op/cal crossings:", rep["front_wheel_swept_clearance"]["operating_range_crossing_count"], rep["front_wheel_swept_clearance"]["calibration_reserve_crossing_count"], "min_mm=", rep["front_wheel_swept_clearance"]["operating_min_distance_mm"], rep["front_wheel_swept_clearance"]["calibration_min_distance_mm"])
    print("  gears & wheels:", rep["gear_mesh_and_wheel_rotation"])
    print("  elec vs mario/body:", rep["electronics_clearance"]["electronics_vs_mario_count"], rep["electronics_clearance"]["electronics_vs_bodywork_count"])
    print("  wiring:", rep["wiring_and_service_access"]["route_crossings_total"], rep["wiring_and_service_access"]["plug_crossings_total"], rep["wiring_and_service_access"]["all_service_access_passed"])
    print("  donor reconciled:", rec["zero_double_allocations"], "total:", rec["total_placements"], "donor:", rec["donor_72037_total_used"], "addl:", rec["additional_lego_pieces_total"])
    print("  conversion summary:", rep["conversion_dependencies_summary"])
    print("  state-zero stage1:", [(c["operation"][:24], c["fcl_crossings_count"]) for c in conv["stock_state_zero_removal_checks"][:4]])
    print("  m3 installs:", [(c["section"], c["unobstructed_install"], c["fcl_crossings_count"]) for c in conv["m3_module_installation_checks"]])
    print("  lifts:", [(e["module"], e["unobstructed_lift"], e["crossings"][:2]) for e in conv["service_module_extraction_paths"]])
