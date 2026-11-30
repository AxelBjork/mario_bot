#!/usr/bin/env python3
"""Build all 72037 RC deliverables from LDraw library geometry and the Python assemblies."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil

import numpy as np

from design import Kart
from export import export_boms, export_models
from geometry import Library, Y
from validate import Inspection, clean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def geometry_report(kart, step):
    check = Inspection(kart)
    for part in kart.flat():
        check.verify(np.allclose(part.r.T @ part.r, np.eye(3), atol=1e-7)
                     and np.isclose(np.linalg.det(part.r), 1, atol=1e-7),
                     f"{part.name}: rigid and right-handed placement")
    connections = check.check_axles_and_pins()
    studs = check.stud_mates()
    check.wheel_mates()
    check.hubcap_mates()
    gears = check.gears()
    mounts = check.check_mount_faces()
    collisions = check.collision_pairs(0)
    steering = check.steering(step)
    start = "front floor 200"
    visited, pending = set(), [start]
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        for pair in check.mates:
            if name in pair:
                pending.extend(pair - visited)
    disconnected = sorted(set(check.parts) - visited)
    check.verify(not disconnected, f"parts without validated path to the floor: {disconnected}")
    rear_radius = round(float(kart.lib.bounds("44771.dat")[1][0]), 2)
    front_radius = round(float(kart.lib.bounds("41897.dat")[1][0]), 2)
    rear_tire = check.parts["drive-right tyre"]
    front_tire = check.parts["right front tyre"]
    rear_ground = rear_tire.p[1] + rear_radius
    front_ground = front_tire.p[1] + front_radius
    check.verify(abs(rear_ground - front_ground) < .02, "front and rear nominal ground planes")
    road_diameter_mm = rear_radius * 2 * .4
    rolling_rpms = [speed * 1e6 / (60 * math.pi * road_diameter_mm) for speed in (5, 10)]
    wheelbase = kart.front_wheel_z - kart.rear_z
    wheels = {p.name for p in kart.flat() if "tyre" in p.name}
    lowest = max(float(np.max(kart.lib.mesh(p.part)[0] @ p.r[1])) + p.p[1]
                 for p in kart.flat() if p.name not in wheels)

    def encode_features(values):
        return [{"origin_ldu": clean(p), "axis_or_scaled_axis": clean(axis), "files": list(path)}
                for p, axis, path in values]

    def support(label, count):
        return {"name": label, "expected_count": count,
                "actual_count": sum(p.part == label for p in kart.flat())}

    hardware_counts = [support(part, count) for part, count in (
        ("t1116c01.dat", 1), ("t1190c01.dat", 2), ("22169.dat", 1),
        ("15038.dat", 2), ("44771.dat", 2), ("56908.dat", 2), ("41897.dat", 2),
    )]
    check.verify(all(p["actual_count"] == p["expected_count"] for p in hardware_counts),
                 "required hardware and original wheel counts")
    files = sorted({p.part for p in kart.flat()})
    return {
        "status": "CAD prototype",
        "build_ready": False,
        "cad_checks_passed": not (check.failures or collisions or steering["collisions"]),
        "physical_test_performed": False,
        "coordinates": {"positive_x": "right", "positive_y": "down", "positive_z": "front",
                        "unit": "LDraw unit", "nominal_mm_per_ldu": .4},
        "conditions": {
            "mesh_source": "Official LDraw complete library",
            "part_sha256": {name: sha256(kart.lib.path(name).read_bytes()).hexdigest() for name in files},
            "collision_method": "FCL triangle surface intersections with a 0.02 LDU crossing "
                                "tolerance and explicit mating features",
            "geometry_limitations": [
                "Surface test does not detect every contained solid. Open, simplified and internal "
                "LDraw faces limit clearance accuracy.",
                "Steering is sampled quasi-statically. Part deflection, axle play, tolerances, "
                "tire compression and inertial loads are outside this test.",
                "The original Mario bottom plate is included. The remainder is a retained assembly "
                "with a separate stock inventory and without placed geometry.",
                "Coiled placeholder cables and aftermarket plug envelopes are outside the mesh.",
                "Original printed yellow hubcaps use the corresponding official plain mold geometry.",
            ],
        },
        "required_parts": hardware_counts,
        "hardware_geometry": {
            "rear_drive_holes": encode_features(kart.motor_mounts),
            "rear_keyed_outputs": encode_features(kart.motor_outputs),
            "selected_rear_output": encode_features([kart.drive_output])[0],
            "hub_side_holes": encode_features(kart.hub_mounts),
            "steering_face_holes": encode_features(kart.steer_mounts),
            "steering_output": encode_features(kart.steer_outputs),
            "rear_motor_rail_faces": mounts,
        },
        "dimensions": {
            "wheelbase_ldu": float(wheelbase), "front_track_center_ldu": float(2 * front_tire.p[0]),
            "rear_track_center_ldu": float(2 * rear_tire.p[0]), "rear_tire_nominal_diameter_mm": road_diameter_mm,
            "nominal_ground_plane_ldu": float(rear_ground),
            "minimum_static_ground_clearance_ldu": float(rear_ground - lowest),
            "motor_output_rpm_for_5_to_10_kmh": [round(v * 3) for v in rolling_rpms],
            "wheel_rpm_for_5_to_10_kmh": [round(v) for v in rolling_rpms],
            "nominal_steering_radius_mm": round(wheelbase * .4 / math.tan(math.radians(kart.steer_limit))),
        },
        "stud_mates": studs,
        "axle_and_pin_mates": connections,
        "isolated_parts": disconnected,
        "gear_mesh": gears,
        "unexpected_neutral_surface_intersections": collisions,
        "steering_sweep": steering,
        "numeric_failures": check.failures,
        "open_validation": [
            "Assemble a rolling prototype and measure pin seating, front anchor stiffness "
            "and kingpin endplay under load.",
            "Fit Mario on the modeled stock base and check figure, feet and hand clearance, "
            "attachment retention, weight distribution, and rollover behavior.",
            "Confirm rear wheel hubcap clutch and axial retention through reversals.",
            "Route real cables and verify plug, power button and charging access with Mario in place.",
            "Verify steering calibration, drivetrain direction, current, temperatures, remote stop, "
            "and loaded speed progressively on the bench and floor.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=ROOT / "models/72037-rc")
    parser.add_argument("--no-render", action="store_true")
    args = parser.parse_args()
    kart = Kart(Library(args.library))
    report = geometry_report(kart, .5)
    args.output.mkdir(parents=True, exist_ok=True)
    report["bom"] = export_boms(kart, args.output)
    export_models(kart, args.output)
    (args.output / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(HERE / "instructions.html", args.output / "construction.html")
    if not args.no_render:
        from render import Renderer

        images = args.output / "renders"
        renderer = Renderer(kart.lib)
        renderer.overview(kart, images)
        for name in ("floor", "drive-left", "steering-frame", "steering-linkage"):
            renderer.save(kart.sections[name], images / f"sub-{name}.png", (1, -1, 1), -Y,
                          name.replace("-", " ").title())
    print(f"{args.output}: CAD checks {'pass' if report['cad_checks_passed'] else 'fail'}. "
          "Physical validation is open.")
    return 0 if report["cad_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
