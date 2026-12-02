"""Milestone 2 mass properties, swept footprint, and Rust kart-sim V5 vs V4 driving comparison."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import numpy as np

from mass_screen import PRIOR_MASSES_G
from outputs import projected_hull
from vehicle_layout import mesh_points
from validate_m2 import OVERLAY_BASE


def compute_mass_properties(kart):
    """Estimate total mass, CG, static wheel loads, yaw/pitch/roll inertia, and tip threshold from all explicit CAD parts."""
    entries = []
    for sec, parts in kart.sections.items():
        for p in parts:
            base_part = OVERLAY_BASE.get(p.part, p.part)
            low, high = kart.lib.bounds(base_part)
            dims = (high - low) * 0.0004
            pos = (p.p + p.r @ ((low + high) * 0.5)) * 0.0004
            inferred = max(0.16, float(dims.prod()) * 1e6 * 1.04 * 0.26)
            mass = np.array(PRIOR_MASSES_G.get(base_part, (inferred, 0.55 * inferred, 1.6 * inferred))) * 0.001
            entries.append((sec, pos, dims, p.r, mass))

    def summarize(j):
        total = float(sum(v[4][j] for v in entries))
        centre = sum((p * m[j] for _, p, _, _, m in entries), np.zeros(3)) / total
        return total, centre

    mass, centre = summarize(0)
    front_m = float((kart.front_wheel_z - centre[2] / 0.0004) * 0.0004)
    rear_m = float((centre[2] / 0.0004 - kart.rear_z) * 0.0004)
    front_frac = rear_m / (front_m + rear_m)
    rear_frac = 1.0 - front_frac
    half_track = (0.184 * front_frac + 0.208 * rear_frac) / 2.0
    right_frac = 0.5 + float(centre[0]) / (2.0 * half_track)
    loads = mass * 9.81 * np.outer([front_frac, rear_frac], [1.0 - right_frac, right_frac])
    ground_m = (90.0 * front_frac + 86.118 * rear_frac) * 0.0004
    cg_height_m = ground_m - float(centre[1])

    inertia = np.zeros((3, 3))
    for _, p, dims, r, m in entries:
        d = centre - p
        inertia += m[0] * (r @ np.diag(((dims @ dims) - dims ** 2) / 12.0) @ r.T + (d @ d) * np.eye(3) - np.outer(d, d))

    return {
        "method": "Explicit part-by-part LEGO/hardware mass priors and 26% ABS envelope fill, box inertias, and parallel-axis terms (identical methodology to V4 product baseline).",
        "measured": False,
        "explicit_parts": len(entries),
        "estimated_mass_kg": round(mass, 4),
        "assembly_mass_kg": {s: round(float(sum(m[0] for n, _, _, _, m in entries if n == s)), 4) for s in kart.sections},
        "cg_x_down_y_forward_z_mm": [round(float(v * 1000.0), 2) for v in centre],
        "cg_height_mm": round(cg_height_m * 1000.0, 2),
        "cg_to_front_m": round(front_m, 4),
        "cg_to_rear_m": round(rear_m, 4),
        "rear_fraction": round(rear_frac, 4),
        "left_fraction": round(1.0 - right_frac, 4),
        "axle_loads_n_front_rear": [round(float(v), 3) for v in loads.sum(1)],
        "wheel_loads_n_fl_fr_rl_rr": [round(float(v), 3) for v in loads.ravel()],
        "yaw_pitch_roll_kg_m2": [round(float(v), 6) for v in inertia.diagonal()[[1, 0, 2]]],
        "estimated_lateral_tip_threshold_g": round(float((half_track - abs(centre[0])) / cg_height_m), 3),
        "uncertainty": [
            {
                "assumptions": label,
                "mass_kg": round(summarize(i)[0], 4),
                "cg_mm": [round(float(v * 1000.0), 2) for v in summarize(i)[1]],
            }
            for i, label in ((1, "all low"), (2, "all high"))
        ],
    }


def compute_swept_footprint(kart, angles=(-25.0, 0.0, 25.0)):
    hulls = []
    for ang in angles:
        cloud = mesh_points(kart.lib, kart.flat(ang))[:, [2, 0]]
        hulls.append(projected_hull((cloud - [kart.rear_z, 0.0]) * 0.0004))
    hull = projected_hull(np.concatenate(hulls))
    return {
        "basis": "Exact V5 Milestone 2 modeled LEGO and hardware meshes projected to track plane; convex union of [-25, 0, +25] deg poses.",
        "polygon_forward_right_m": np.round(hull, 5).tolist(),
        "width_m": round(float(np.ptp(hull[:, 1])), 4),
        "length_m": round(float(np.ptp(hull[:, 0])), 4),
    }


def run_v5_dynamics(kart, clearance, out_dir: Path, root: Path = Path(".")):
    """Compute mass properties & run unchanged Rust kart-sim comparing V3.1, V4 C, V4 Product, and V5 M2."""
    out_dir.mkdir(parents=True, exist_ok=True)
    v4_c_dir = root / "ldraw/baselines/v4-c"
    v4_prod_dir = root / "ldraw/baselines/v4-product"

    mass = compute_mass_properties(kart)
    fp = compute_swept_footprint(kart)
    (out_dir / "mass-properties.json").write_text(json.dumps({**mass, "footprint": fp}, indent=2) + "\n", encoding="utf-8")

    # Build V5 physics-config.json starting from V4 C baseline, updating BOTH:
    # 1. Explicit V5 CAD mass, CG, ground clearance, and yaw inertia
    # 2. Actual mechanically derived V5 Option C motor-to-equivalent-steering transfer!
    base_cfg = json.loads((v4_c_dir / "physics-config.json").read_text(encoding="utf-8"))
    v5_cfg = deepcopy(base_cfg)
    v5_cfg["vehicle"].update(
        mass_kg=mass["estimated_mass_kg"],
        cg_height_m=round(mass["cg_height_mm"] * 0.001, 5),
        cg_to_front_m=mass["cg_to_front_m"],
        cg_to_rear_m=mass["cg_to_rear_m"],
        ground_clearance_m=round(clearance["minimum_mm"] * 0.001, 5),
    )
    if "yaw_inertia_kg_m2" in v5_cfg["vehicle"]:
        v5_cfg["vehicle"]["yaw_inertia_kg_m2"] = mass["yaw_pitch_roll_kg_m2"][0]
    # Populate exact 21-point V5 Option C symmetric motor_rad -> equivalent_rad transfer (matches Rust [f64; 21])
    # Rust requires hard_stops_motor_rad strictly outside [motor_rad[0], motor_rad[20]] and |eq_end| >= max_angle_rad (25 deg).
    sample_limit_deg = 98.0  # -> +-26.8 deg eq (> 25 deg operating), strictly inside +-103.13 deg mechanical hard stops!
    motor_grid = np.linspace(-sample_limit_deg, sample_limit_deg, 21)
    states = [kart.kin.solve_motor(float(-m)) for m in motor_grid]
    stop_state = kart.kin.solve_motor(-kart.kin.motor_stop_deg)
    v5_cfg["steering_transfer"] = {
        "motor_rad": [0.0 if abs(m) < 1e-9 else round(float(np.radians(m)), 6) for m in motor_grid],
        "equivalent_rad": [0.0 if abs(st.equivalent_deg) < 1e-9 else round(float(np.radians(st.equivalent_deg)), 6) for st in states],
        "hard_stops_motor_rad": [
            round(float(np.radians(-kart.kin.motor_stop_deg)), 6),
            round(float(np.radians(kart.kin.motor_stop_deg)), 6),
        ],
    }
    v5_cfg["steering"]["mechanical_stop_rad"] = round(float(np.radians(abs(stop_state.equivalent_deg))), 6)
    (out_dir / "physics-config.json").write_text(json.dumps(v5_cfg, indent=2) + "\n", encoding="utf-8")

    # Use identical tight stadium course as V4 product comparison
    course = json.loads((v4_prod_dir / "tight-course.json").read_text(encoding="utf-8"))
    start = json.loads((v4_prod_dir / "tight-course-start.json").read_text(encoding="utf-8"))
    (out_dir / "tight-course.json").write_text(json.dumps(course, indent=2) + "\n", encoding="utf-8")
    (out_dir / "tight-course-start.json").write_text(json.dumps(start, indent=2) + "\n", encoding="utf-8")

    import shutil
    cargo_bin = shutil.which("cargo") or str(Path.home() / ".cargo/bin/cargo")
    cmd_base = [cargo_bin, "run", "--locked", "-q", "-p", "kart-sim", "--", "track-study"]
    sim_results = {}
    traces = out_dir / "traces"
    traces.mkdir(exist_ok=True)
    for label, cfg_path in (
        ("v4_c", v4_c_dir / "physics-config.json"),
        ("v4_product", v4_prod_dir / "physics-config.json"),
        ("v5_m2", out_dir / "physics-config.json"),
    ):
        dest = traces / f"{label}-course.json"
        subprocess.run(
            cmd_base + [str(cfg_path), str(dest), str(out_dir / "tight-course.json"), str(out_dir / "tight-course-start.json")],
            cwd=root,
            check=True,
        )
        sim_results[label] = json.loads(dest.read_text(encoding="utf-8"))

    # Collect matched runs: V3.1 shared, V4 C shared, V4 Product shared, V5 M2 shared, V5 M2 open-loop diff
    runs = [
        {**sim_results["v4_c"]["runs"][0], "name": "V3.1 shared"},
        {**sim_results["v4_c"]["runs"][1], "name": "V4 C shared"},
        {**sim_results["v4_product"]["runs"][1], "name": "V4 product shared"},
        {**sim_results["v5_m2"]["runs"][1], "name": "V5 M2 shared"},
        {**sim_results["v5_m2"]["runs"][2], "name": "V5 M2 open loop"},
    ]

    # Keep metrics in the versioned report and sampled trajectories in the run files.
    for run in runs:
        run["track_following"].pop("trace", None)
        for maneuver in run["maneuvers"]:
            maneuver.pop("trace", None)

    # Attach compact summary table comparing V4 product vs V5 M2
    v4p_mass = json.loads((v4_prod_dir / "physics-config.json").read_text(encoding="utf-8"))["vehicle"]
    comparison = {
        "kind": "simulation",
        "measured": False,
        "course_centreline_hairpin_radius_m": 0.492,
        "model": "Unchanged Rust kart-sim bicycle plant; identical BuWizz motor/current, shared surface, latency, and control assumptions across all variants.",
        "v4_product_vs_v5_m2_vehicle_params": {
            "v4_product_mass_kg": v4p_mass["mass_kg"],
            "v5_m2_mass_kg": mass["estimated_mass_kg"],
            "mass_delta_kg": round(mass["estimated_mass_kg"] - v4p_mass["mass_kg"], 4),
            "v4_product_cg_height_mm": round(v4p_mass["cg_height_m"] * 1000.0, 2),
            "v5_m2_cg_height_mm": mass["cg_height_mm"],
            "v5_m2_rear_load_fraction": mass["rear_fraction"],
            "v5_m2_lateral_tip_threshold_g": mass["estimated_lateral_tip_threshold_g"],
        },
        "runs": runs,
    }
    (out_dir / "driving-comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    return mass, fp, comparison


if __name__ == "__main__":
    from v5_model import V5Kart
    from validate_m2 import _tyre_ground_clearance
    kart = V5Kart()
    cl = _tyre_ground_clearance(kart.lib, kart.flat(0.0))
    mass, fp, comp = run_v5_dynamics(kart, cl, Path("models/72037-rc-v5-m2"))
    print("Mass properties:", {k: mass[k] for k in ("estimated_mass_kg", "cg_height_mm", "rear_fraction", "estimated_lateral_tip_threshold_g", "yaw_pitch_roll_kg_m2")})
    print("Footprint:", fp["width_m"], "m W x", fp["length_m"], "m L")
    print("Driving comparison:")
    for r in comp["runs"]:
        tf = r["track_following"]
        print(f"  {r['name']:22s}: completed={tf.get('completed')} rms_err={tf.get('rms_cross_track_error_m', tf.get('rms_error_m'))} max_err={tf.get('max_cross_track_error_m', tf.get('max_error_m'))} time_s={tf.get('elapsed_s', tf.get('lap_time_s'))}")
