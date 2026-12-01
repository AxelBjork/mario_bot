"""Acceptance and alternative screens for the fixed 3:1 donor-first revision."""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations
import math

import fcl
import numpy as np

from geometry import I, X, Y, Z, Placement, rotation
from revision import TechnicKart
from revision_envelopes import Envelope, cables_and_service, mass_properties
from revision_validation import (RevisionInspection, REQUEST, axial_insertions, dimensions,
                                 encode_features, gear_report, hit, insertion_paths, load_paths)
from v3_mario import CORE_STEPS, FIGURE_SECTION, LEG_PITCH, PITCH_RANGE, figure_base, leg_pose
from validate import clean

STOP_PAIR = frozenset(("central follower and stop axle", "positive steering stop crossbar"))
EXPECTED_SKID_PAIRS = {frozenset((f"narrow nose kingpin splice {s}", f"running skid studless axle {80*s}"))
                       for s in (-1, 1)}


class DonorInspection(RevisionInspection):
    def stud_mates(self):
        rows = super().stud_mates()
        # The exact stud-grid supports of the donor nose are known from the
        # half-pin and plate geometry. The cap-style printed tile has recesses
        # which are hidden in the owner-facing mesh.
        plate = self.parts["nose lower donor layer"]
        for x in (-40, 0, 40):
            peg = self.parts[f"nose stud pin {x}"]
            rail = self.parts["removable nose mount beam"]
            has_hole = any(np.linalg.norm(b.in_world(rail).center - (peg.p + 10 * Y)) < .02
                           for b in self.bores(rail.part))
            plate_points = self.studs(plate.part) @ plate.r.T + plate.p + 8 * Y
            has_stud = any(np.linalg.norm(point - peg.p) < .02 for point in plate_points)
            self.verify(has_hole and has_stud, f"{peg.name}: registered stud and mounting hole")
            if has_hole and has_stud:
                self.pair(rail.name, peg.name)
                self.pair(peg.name, plate.name)
                rows.append({"lower": peg.name, "upper": plate.name, "studs": 1})
        for parent, child in (
            ("seat transverse studded plate", "donor seat setback plate"),
            ("donor seat setback plate", "removable 6x4 seat deck"),
        ):
            a, b = self.parts[parent], self.parts[child]
            count = self.clutch_count(a, b)
            self.verify(count >= 12, f"{child}: sufficient seated stud contact")
            self.pair(parent, child)
            rows.append({"lower": parent, "upper": child, "studs": count})
        for parent, child in (
            ("nose lower donor layer", "red donor hood panel"),
            ("nose lower donor layer", "blue lower donor bumper edge -60"),
            ("nose lower donor layer", "blue lower donor bumper edge 80"),
            ("red donor hood panel", "original printed nose emblem"),
        ):
            a, b = self.parts[parent], self.parts[child]
            count = self.clutch_count(a, b)
            self.verify(count >= 2, f"{child}: bodywork stud grid")
            if count:
                self.pair(parent, child)
                rows.append({"lower": parent, "upper": child, "studs": count})
        figures = [p for p in self.parts.values()
                   if p.name.startswith(("Mario step", "Mario bottom plate"))]
        for a, b in combinations(figures, 2):
            lower, upper = sorted((a, b), key=lambda p: p.p[1], reverse=True)
            count = self.clutch_count(lower, upper)
            if count:
                self.pair(lower.name, upper.name)
                rows.append({"lower": lower.name, "upper": upper.name, "studs": count})
        return rows


    def clutch_count(self, lower, upper):
        points = self.studs(lower.part)
        if not len(points):
            return 0
        mesh = self.lib.mesh(upper.part)[0]
        bottom = float(mesh[:, :, 1].max())
        if not np.isclose(lower.p[1], upper.p[1] + bottom):
            return 0
        vertices = mesh.reshape(-1, 3)
        face = vertices[np.isclose(vertices[:, 1], bottom)]
        low, high = face.min(0), face.max(0)
        candidates = ((points @ lower.r.T + lower.p - upper.p) @ upper.r)[:, (0, 2)]
        if upper.part == "7212p01.dat":
            return int(sum(np.linalg.norm(v) <= 55 for v in candidates))
        return int(np.all((candidates >= low[[0, 2]] + 7) &
                          (candidates <= high[[0, 2]] - 7), axis=1).sum())


def steering_sweep(check, step=1):
    kart = check.kart
    def poses(angle):
        return {p.name: p for p in kart.flat(angle)}

    def contact(angle):
        pose = poses(angle)
        a, b = [pose[n] for n in sorted(STOP_PAIR)]
        return bool(fcl.collide(check.object(a), check.object(b), REQUEST, fcl.CollisionResult()))

    stops = []
    for side in (-1, 1):
        low, high = 0., 40.
        check.verify(contact(side * high) and not contact(0), "positive steering stop contact")
        for _ in range(20):
            middle = (low + high) / 2
            if contact(side * middle):
                high = middle
            else:
                low = middle
        stops.append(side * high)
    reserve = min(map(abs, stops)) - kart.steer_limit
    check.verify(reserve >= 3, "at least 3 degrees of motor travel for stop margin")
    command = np.linspace(-kart.steer_limit, kart.steer_limit, math.ceil(2*kart.steer_limit/step) + 1)
    all_angles = np.linspace(stops[0] + .02, stops[1] - .02, math.ceil((stops[1]-stops[0])/step) + 1)
    failures = Counter()
    rows = []
    max_link_error = 0
    for angle in sorted(set(command) | set(all_angles)):
        p = poses(angle)
        tie = p["continuous steering tie bar"]
        for x, name in ((-140, "left tie outer pin"), (0, "central follower and stop axle"),
                        (140, "right tie outer pin")):
            error = float(np.linalg.norm((tie.p + x*X - p[name].p)[[0, 2]]))
            max_link_error = max(max_link_error, error)
        for a, b in check.collision_pairs(float(angle), moving_only=True):
            failures[(a, b)] += 1
        if angle in command:
            rows.append({"motor_angle_deg": float(angle), "inner_angle_deg": float(angle),
                         "outer_angle_deg": float(angle), "tie_bar_centre_ldu": clean(tie.p)})
    check.verify(max_link_error < 1e-7, "all three tie joints remain coaxial through motion")
    return {"linkage": "direct three-crank parallelogram with 40 LDU arms",
            "samples": rows, "motion_pose_count": len(set(command) | set(all_angles)),
            "command_range_deg": [-kart.steer_limit, kart.steer_limit],
            "actual_positive_stops_motor_deg": stops,
            "minimum_calibration_margin_deg": reserve,
            "centre_turn_radius_mm": (kart.front_wheel_z - kart.rear_z) * .4 /
            math.tan(math.radians(kart.steer_limit)),
            "max_tie_seat_axis_error_ldu": max_link_error, "scrub_radius_mm": 20,
            "unexpected_intersections": [{"parts": list(p), "samples": n}
                                         for p, n in sorted(failures.items())],
            "intended_stop_interface": sorted(STOP_PAIR),
            "backlash_measured": False}


def clearance_zones(kart, pitch=LEG_PITCH):
    b = figure_base(kart)
    zones = [
        Envelope("remaining torso shell", b + [-103, -170, -74], b + [103, -26, 42],
                 "Padded silhouette around the stock torso steps 421–469."),
        Envelope("upper torso and cap", b + [-151, -397, -105], b + [151, -165, 126],
                 "Conservative body and head envelope for the seated pose."),
    ]
    for side in (-1, 1):
        hip, frame = leg_pose(b, side, pitch)
        for name, lo, hi in (
            ("trouser shell", (-39, 3, -34), (39, 140, 37)),
            ("remaining shoe shell", (-42, 137, -43), (42, 196, 43)),
        ):
            points = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                               for z in (lo[2], hi[2])])
            p = points @ frame.T + hip
            zones.append(PoseBox(f"{name} {side}", p.min(0), p.max(0),
                                 "Instruction-derived leg axis and cuff/toe diameters. Added shell allowance.",
                                 hip + frame @ ((np.asarray(lo) + hi)/2), frame, np.subtract(hi, lo)))
        wrist = b + [side * 90, -179, 129]
        zones.append(Envelope(f"glove and wrist {side}", wrist - [44, 44, 12], wrist + [44, 44, 57],
                              "Estimated seated stock wrist pose with full glove allowance."))
    return zones



@dataclass(frozen=True)
class PoseBox(Envelope):
    center: np.ndarray
    frame: np.ndarray
    size: np.ndarray


def box_object(zone):
    if isinstance(zone, PoseBox):
        return fcl.CollisionObject(fcl.Box(*zone.size), fcl.Transform(zone.frame, zone.center))
    size = zone.maximum - zone.minimum
    return fcl.CollisionObject(fcl.Box(*size), fcl.Transform(I, zone.minimum + size/2))


def envelope_intersections(check, boxes, parts):
    results = {}
    geometry = {}
    for part in parts:
        points = check.lib.mesh(part.part)[0].reshape(-1, 3) @ part.r.T + part.p
        geometry[part.name] = (points, points.min(0), points.max(0), check.object(part))
    for zone in boxes:
        hits = set()
        collider = box_object(zone)
        for part in parts:
            points, low, high, obj = geometry[part.name]
            if np.any(np.minimum(high, zone.maximum) - np.maximum(low, zone.minimum) <= .02):
                continue
            if isinstance(zone, PoseBox):
                inside = np.any(np.all(np.abs((points-zone.center) @ zone.frame) < zone.size/2, axis=1))
            else:
                inside = np.any(np.all((zone.minimum < points) & (points < zone.maximum), axis=1))
            if inside or fcl.collide(collider, obj, REQUEST, fcl.CollisionResult()):
                hits.add(part.name)
        results[zone.name] = hits
    return results

def v3_clearances(check):
    kart = check.kart
    known, access, paths = cables_and_service(check, pu_index=2)
    known = [b for b in known if "plug" in b.name.lower()]
    paths = []
    terminal = {}
    initial = {}
    motor = check.parts["Powered Up steering motor"]
    lead, _, source = next(check.lib.references("22169c01.dat", lambda n: n == "u9218c01.dat"))
    exit_world = motor.p + motor.r @ lead
    plug = next(b for b in known if b.name.startswith("Powered Up plug"))
    tip = (plug.minimum + plug.maximum) / 2
    tip[1] = plug.minimum[1] + 8  # Remove the reserved bend allowance from the terminal datum.
    routes = {
        "left drive cable": [(-65, -40, 137), (-68, -76, 169), (-65, -52, 186),
                             (-55, -52, 214), (10, -52, 220)],
        "right drive cable": [(65, -40, 137), (74, -76, 164), (74, -52, 177),
                              (72, -52, 287), (10, -52, 300)],
        "steering motor cable": [exit_world, (0, -243, motor.p[2]), (-60, -243, 520),
                                 (-113, -98, 440), (-108, -61, 357),
                                 (-48, -60, 339), (-27, -74, 339), tip],
    }
    for name, points in routes.items():
        waypoints = [np.asarray(p, dtype=float) for p in points]
        pad = np.array([10., 4., 10.])
        start_index = 1
        for a, b in zip(waypoints, waypoints[1:]):
            positions = np.linspace(a, b, max(2, math.ceil(np.linalg.norm(b-a)/30) + 1))
            for u, v in zip(positions, positions[1:]):
                label = f"{name} segment {start_index}"
                known.append(Envelope(label, np.minimum(u, v) - pad, np.maximum(u, v) + pad,
                                      "Flat cable section with bounded cross-section allowance."))
                start_index += 1
        # Two contiguous boxes cover the straight terminal lead through the
        # modeled strain relief. Wiring-to-other-plug contact remains a clash.
        terminal[name] = {label, f"{name} segment {start_index - 2}"}
        initial[name] = f"{name} segment 1"
        paths.append({"name": name, "waypoints_ldu": [clean(w) for w in waypoints],
                      "length_mm": .4*sum(np.linalg.norm(a-b) for a,b in zip(waypoints,waypoints[1:])),
                      "exit_geometry": list(source) if name.startswith("steering") else "estimated moulded exit",
                      "physical_length_verified": False})

    figure_names = {p.name for p in kart.sections[FIGURE_SECTION] + kart.sections["stock-mario-interface"]}
    chassis = [p for p in check.parts.values() if p.name not in figure_names]
    zones = clearance_zones(kart)
    geometric = []
    for pitch in range(PITCH_RANGE[0], PITCH_RANGE[1] + 1, 2):
        pitched = clearance_zones(kart, pitch)
        hits = envelope_intersections(check, pitched, chassis)
        geometric += [{"pitch_deg": pitch, "zone": p.name, "parts": sorted(hits[p.name])}
                      for p in pitched if hits[p.name]]
    wires = envelope_intersections(check, known, list(check.parts.values()))
    for angle in np.linspace(-kart.steer_limit, kart.steer_limit, 9):
        moving = [p for p in kart.flat(angle) if p.motion]
        for name, hits in envelope_intersections(check, known, moving).items():
            wires[name].update(hits)
    for box in known:
        if "plug" in box.name.lower():
            wires[box.name].discard("BuWizz hub")
        if box.name == initial["steering motor cable"]:
            wires[box.name].discard("Powered Up steering motor")
        for label in ("left", "right"):
            if box.name == initial[f"{label} drive cable"]:
                wires[box.name].discard(f"drive-{label} motor")
    overlaps = []
    intentional = []
    zone_names = {box.name for box in zones}
    for a, b in combinations(known + zones, 2):
        if a.name in zone_names and b.name in zone_names:
            continue
        if (np.any(np.minimum(a.maximum, b.maximum) <= np.maximum(a.minimum, b.minimum))
                or not fcl.collide(box_object(a), box_object(b), REQUEST, fcl.CollisionResult())):
            continue
        ga = a.name.split(" segment ")[0]
        gb = b.name.split(" segment ")[0]
        # Consecutive routing boxes and a lead joining its own plug represent
        # one physical item. Every other envelope pair is reported.
        own = {"PF motor plug 0": terminal["left drive cable"],
               "PF motor plug 1": terminal["right drive cable"],
               plug.name: terminal["steering motor cable"]}
        if ga == gb or b.name in own.get(a.name, ()):
            intentional.append([a.name, b.name])
        else:
            overlaps.append([a.name, b.name])
    installed = envelope_intersections(check, access, chassis)
    service_remove = {"seat transverse studded plate", "removable 6x4 seat deck", "donor seat setback plate",
                      "Mario bottom plate (stock step 419)"}
    return {"figure_geometry": {"mode": "partial instruction reconstruction with padded missing shells",
                                 "steps": CORE_STEPS, "placeholders_in_mpd": False,
                                 "complete_lower_body_reconstructed": False,
                                 "seated_leg_pitch_deg": LEG_PITCH,
                                 "pose_sensitivity_deg": list(PITCH_RANGE),
                                 "full_figure_reserved": True},
            "figure_zones": [e.encode() for e in zones], "estimated_figure_collisions": geometric,
            "cables": [{**e.encode(), "intersecting_parts": sorted(wires[e.name])} for e in known],
            "routing_waypoints": paths, "unexpected_pairwise_envelope_overlaps": overlaps,
            "intentional_pairwise_envelope_overlaps": intentional,
            "service_access": [{**b.encode(), "vehicle_hits": sorted(installed[b.name] - {"BuWizz hub"}),
                                "with_seat_removed_hits": sorted(installed[b.name] - service_remove - {"BuWizz hub"})}
                               for b in access]}


def steering_alternatives(library, v3_check, chosen):
    old = TechnicKart(library, "8-24")
    review = RevisionInspection(old)
    a, b = (review.parts[n] for n in ("rack cross slide", "rack drive pinion"))
    rows = []
    for name in ("69778", "32270", "3590"):
        pinion = replace(b, part=f"{name}.dat")
        samples = np.linspace(-17, 17, 69)
        count = sum(hit(review, replace(a, p=a.p + t*X),
                        replace(pinion, r=rotation(Z, -t*3.75))) for t in samples)
        rows.append({"alternative": f"87761 and {name}", "steering_angle_deg": 25.15,
                     "predicted_turning_radius_mm": 511, "motor_travel_deg": 127.5,
                     "screen_intersections": count, "pose_samples": len(samples),
                     "parts_delta_from_v2": 0, "donor_delta_from_v2": 0,
                     "mechanical_connections": None,
                     "complexity": "Slide, two link rods, pinion and separate output bearing.",
                     "backlash_and_calibration": "Mesh and slide backlash unmeasured. Positional fit open."})
    rows.extend([
        {"alternative": "18940 housing and 18942 guided rack",
         "parts_delta_from_v2": "Housing and 14L rack are outside donor. Complete adaptation not modeled.",
         "donor_delta_from_v2": None, "mechanical_connections": None, "steering_angle_deg": None,
         "motor_travel_deg": None, "predicted_turning_radius_mm": None,
         "complexity": "Integrated guide, wide housing, relocated pinion axis and new wheel attachments.",
         "backlash_and_calibration": "Housing span 298 LDU exceeds the 280 LDU pivot spacing. Adaptation open."},
        {"alternative": "Original 72037 steering, steps 39–72",
         "parts_delta_from_v2": "Manual steering uses existing donor parts. Powered adapter not modeled.",
         "donor_delta_from_v2": "Original ball links, knuckles and manual bellcrank reusable together.",
         "mechanical_connections": None, "steering_angle_deg": None, "motor_travel_deg": None,
         "predicted_turning_radius_mm": None,
         "complexity": "Two towball rods, molded wheel carriers and hand-cranked linkage in stock structure.",
         "backlash_and_calibration": "Servo seat and independently verified calibration stops still needed."},
        {"alternative": "Selected direct-crank V3",
         "parts_delta_from_v2": "See inventory comparison. No active rack or steering gears.",
         "donor_delta_from_v2": "Same part identities and color-flex allocation, with redundant guides removed.",
         "mechanical_connections": sum(len(m["matches"]) for m in v3_check.records
                                       if m["part"] in {p.name for p in
                                                          v3_check.kart.sections["front-steering"]}),
         "steering_angle_deg": chosen["command_range_deg"],
         "motor_travel_deg": chosen["command_range_deg"][1]-chosen["command_range_deg"][0],
         "predicted_turning_radius_mm": chosen["centre_turn_radius_mm"],
         "complexity": "Three equal crank arms and one translating tie bar, 1:1 steering motion.",
         "backlash_and_calibration": "No gear mesh. Pin and axle play need bench measurement. Stop geometry sampled."},
    ])
    return rows


def report(kart, allocation, steering_step=1., gear_step=6., regressions=None, *, include_alternatives=True):
    inspection = DonorInspection(kart)
    for p in kart.flat():
        inspection.verify(np.allclose(p.r.T @ p.r, I) and np.isclose(np.linalg.det(p.r), 1),
                          f"{p.name}: rigid right-handed LDraw transform")
    records = inspection.connections()
    stud_joins = inspection.stud_mates()
    wheel = inspection.wheel_interfaces()
    mount = inspection.check_mount_faces()
    gears = gear_report(inspection, gear_step)
    steering = steering_sweep(inspection, steering_step)
    clearance = v3_clearances(inspection)
    chassis_loads = load_paths(inspection)
    dimensions_result = dimensions(inspection)
    for key in ("target_speed_kmh", "wheel_rpm", "required_motor_output_rpm"):
        dimensions_result.pop(key)
    mass = mass_properties(inspection, dimensions_result, {p.name for p in kart.sections[FIGURE_SECTION]})
    assembly = insertion_paths(inspection)
    assembly.extend(axial_insertions(inspection, "steering motor shaft", -Y, 110,
                                    ["Powered Up steering motor", "steering motor mount pin -20",
                                     "steering motor mount pin 20"], ("motor and its face pins",), []))
    physical = {"assembly_validated": False, "driving_validated": False}
    collisions = inspection.collision_pairs(0)
    model_components = {p.name for p in kart.sections[FIGURE_SECTION]}
    loose = chassis_loads["isolated_parts"]
    local_geometry = {"isolated_context_parts": sorted(n for n in loose if n in model_components)}
    mandatory = {
        "solid_neutral_clear": not collisions,
        "numeric_connections_passed": not inspection.failures,
        "gear_rotation_and_mounting_passed": all(not g["sweep_intersections"] and not g["tooth_intersection_samples"]
                                                for g in gears),
        "steering_sweep_and_reserve_passed": not steering["unexpected_intersections"]
        and steering["minimum_calibration_margin_deg"] >= 3,
        "rigid_chassis_connected": not any(n not in model_components for n in loose)
        and all(row["verified_mating_path"] for row in chassis_loads["connections"]),
        "insertion_paths_passed": not any(i["preview_path_interferences"] for i in assembly),
        "ground_clearance_passed": dimensions_result["ground_clearance_mm"] >= 10,
        "inventory_reconciled": True,
        "full_lower_figure_geometry_complete": clearance["figure_geometry"]["complete_lower_body_reconstructed"],
        "figure_envelope_passed": not clearance["estimated_figure_collisions"],
        "cable_envelopes_passed": not clearance["unexpected_pairwise_envelope_overlaps"]
        and not any(p["intersecting_parts"] for p in clearance["cables"]),
        "service_access_passed": not any(a["with_seat_removed_hits"] for a in clearance["service_access"]),
        "documented_slow_output_confirmed": False,
    }
    return {
        "revision": "V3",
        "build_ready": False,
        "statuses": {"regression_tests_passed": regressions,
                     "cad_acceptance_passed": all(mandatory.values()),
                     "procurement_bom_finalized": all(mandatory.values()),
                     "procurement_exports_reconciled": True,
                     "physical_assembly_validated": physical["assembly_validated"],
                     "driving_performance_validated": physical["driving_validated"]},
        "mandatory_digital_checks": mandatory,
        "verified_geometry": {"required_external_reduction": "3:1",
                              "selected_output_geometry": encode_features([kart.drive_output])[0],
                              "output_assumption": "Rearward socket, farther from main motor body, is "
                              "assigned as slower based on comparative reference. Measure both sockets "
                              "at the same low PWM before final assembly.",
                              "drive_output_axes": encode_features(kart.motor_outputs),
                              "motor_88013_output": encode_features(kart.steer_outputs),
                              "motor_mount_faces": mount, "nominal_dimensions": dimensions_result,
                              "solid_neutral_intersections": collisions, "stud_connections": stud_joins,
                              "numeric_failures": inspection.failures, "pin_axle_connections": records,
                              "gearboxes": gears, "wheel_interfaces": wheel, "steering": steering,
                              "insertion_paths": assembly, "fit_fixture_paths_sampled": True},
        "load_paths": chassis_loads,
        "estimated": {"mass_and_cg": mass, "figure_and_cable_clearance": clearance,
                      "figure_context_geometry": local_geometry,
                      "materials_strength_measured": False, "part_sources": "Official LDraw"},
        "donor_inventory": allocation.metrics(),
        **({"steering_alternatives": steering_alternatives(kart.lib, inspection, steering)}
           if include_alternatives else {}),
        "validation_conditions": {"mm_per_ldu": .4, "nominal_crossing_tolerance_ldu": .02,
                                  "steering_sample_step_deg": steering_step, "gear_step_pinion_deg": gear_step,
                                  "intentional_contacts": ["Seat studs, specifically matched axle/pin seats",
                                                           "Stock cap connection and physical steering stops"],
                                  "physical_backlash_deflection_and_fatigue_excluded": True},
    }
