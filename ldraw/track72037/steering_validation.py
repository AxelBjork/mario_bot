"""Connection and motion checks for the V4 steering coupon."""
from collections import Counter
import math
from types import SimpleNamespace

import numpy as np

from geometry import X, Y, Z
from validate import Bore, Inspection, PEG_PARTS, SHAFT_PARTS, TOLERANCE, aligned, axial_overlap, clean

TRACK_SHAFTS = SHAFT_PARTS | {"3737.dat"}


class AxleCheck(Inspection):
    shaft_parts = TRACK_SHAFTS
    def crosses(self, a, b, colliders):
        # A flush spindle thrust face is coplanar in the ideal assembly.
        # When steered, the world-axis AABBs overlap and triangulated face
        # edges may intersect. Use the actual shaft axis for this one joint.
        def limits(part, axis):
            points = self.lib.mesh(part.part)[0] @ part.r.T + part.p
            projection = points @ axis
            return projection.min(), projection.max()

        for knuckle, collar in ((a, b), (b, a)):
            side = knuckle.name.split()[0]
            if knuckle.name != f"{side} knuckle" or collar.name not in (
                    f"{side} spindle inner collar", f"{side} spindle inner spacer"):
                continue
            axis = collar.r[:, 2]
            lo, hi = limits(knuckle, axis)
            c_lo, c_hi = limits(collar, axis)
            if min(hi, c_hi) - max(lo, c_lo) <= TOLERANCE:
                return False
        return super().crosses(a, b, colliders)

    def bores(self, part):
        if part != "32056.dat":
            return super().bores(part)
        # 32056 uses a two-faced 10 LDU round hole in each thin arm.
        keyed = super().bores(part)
        faces = [(p, r[:, 1], trail) for p, r, trail in
                 self.lib.references(part, lambda name: name == "peghole.dat")]
        round_bores = [
            Bore((p + q) / 2, u, np.linalg.norm(q-p)/2, "round", "/".join(path))
            for p, u, path in faces if p[1] < 0
            for q, v, _ in faces if q[1] > 0 and aligned(p, u, q, v) and u @ v < -.99
        ]
        return keyed + round_bores

    def connections(self):
        bores = [(p.name, seat.in_world(p)) for p in self.parts.values()
                 for seat in self.bores(p.part)]
        for p in self.parts.values():
            if p.part not in PEG_PARTS | self.shaft_parts:
                continue
            axis = p.r[:, 0]
            is_pin = p.part in PEG_PARTS
            span = float(self.lib.bounds(p.part)[1][0])
            seats = []
            for name, bore in bores:
                if name == p.name or (is_pin and bore.mode != "round"):
                    continue
                engagement = axial_overlap(p.p, axis, span, bore)
                if engagement < 1:
                    continue
                offset = float((bore.center-p.p) @ axis)
                seats.append({"part": name, "bore": bore.source, "mode": bore.mode,
                              "engagement_ldu": round(engagement, 5),
                              "limits_ldu": [offset-bore.half_length, offset+bore.half_length]})
                if not is_pin and bore.clock is not None:
                    dot = max(abs(unit @ bore.clock) / np.linalg.norm(bore.clock)
                              for unit in (p.r[:, 1], p.r[:, 2]))
                    self.verify(dot > .99999, f"{p.name}: keyed phase in {name}")
                self.pair(p.name, name)
            if is_pin:
                seats.sort(key=lambda s: s["limits_ldu"])
                continuous = all(abs(a["limits_ldu"][1] - b["limits_ldu"][0]) < .02
                                 for a,b in zip(seats,seats[1:]))
                self.verify(continuous and sum(s["engagement_ldu"] for s in seats) >= 2*span-1,
                            f"{p.name}: incomplete pin seating")
            else:
                self.verify(len(seats) >= 2 and any(s["mode"] == "keyed" for s in seats),
                            f"{p.name}: axle needs a keyed seat and support")
            self.records.append({"part": p.name, "id": p.part, "axis": clean(axis), "matches": seats})
        for side in ("left", "right"):
            # These donor contacts intentionally nest a tyre on its own rim
            # and the cap on its 2x2 round mounting brick.
            self.pair(f"{side} original rim", f"{side} original tyre")
            self.pair(f"{side} hubcap adapter", f"{side} original yellow hubcap")
        return self.records

    def wheel_and_pivot_seats(self):
        rows = []
        for side in ("left", "right"):
            kingpin = next(r for r in self.records if r["part"] == f"{side} kingpin")
            seats = {r["part"]: r["engagement_ldu"] for r in kingpin["matches"]}
            for y in (-20, 20):
                self.verify(seats.get(f"{side} end bearing {y}", 0) >= 19.9,
                            f"{side}: both kingpin bearings must fully engage")
            for y in (-40, -60):
                self.verify(seats.get(f"{side} crank lower spacer {y}", 0) >= 19.9,
                            f"{side}: keyed crank stack must have lower thrust support")
            if side == "left":
                for y in (-100, -120):
                    self.verify(seats.get(f"{side} crank upper spacer {y}", 0) >= 19.9,
                                "left crank stack must seat beneath the motor bridge")
            axle = next(r for r in self.records if r["part"] == f"{side} spindle")
            seats = {r["part"]: r["engagement_ldu"] for r in axle["matches"]}
            for name, required in (("knuckle", 19.9), ("original rim", 19.9),
                                   ("hubcap adapter", 17.9), ("spindle inner collar", 4.9)):
                self.verify(seats.get(f"{side} {name}", 0) >= required, f"{side}: {name} engagement")
            rim = self.parts[f"{side} original rim"]
            line = self.parts[f"{side} kingpin"].p
            rows.append({"side": side, "scrub_radius_mm": abs(float((rim.p-line) @ X))*.4,
                         "kingpin_bearing_span_mm": 16.0,
                         "cap_axle_engagement_mm": seats.get(f"{side} hubcap adapter", 0)*.4})
        return rows


def mechanical_stop(check, sign):
    from revision_validation import hit

    side = "left" if sign < 0 else "right"
    fixed = check.parts[f"{side} hard stop"]

    def contact(angle):
        parts = check.kart.flat(sign * angle)
        return any(hit(check, fixed, p) for p in parts if p.name.startswith(f"{side} keyed arm"))

    low, high = 0.0, 49.0 if sign < 0 else 28.75
    if contact(low) or not contact(high):
        raise ValueError(f"{side} stop must engage after neutral and before the solver limit")
    for _ in range(30):
        middle = (low + high) / 2
        if contact(middle):
            high = middle
        else:
            low = middle
    return sign * high


def audit_structure(check):
    from collections import defaultdict, deque

    labels = set(check.parts)
    graph = defaultdict(set)
    for a, b in (sorted(mates) for mates in check.mates):
        if not check.parts[a].motion and not check.parts[b].motion:
            graph[a].add(b)
            graph[b].add(a)
    start = "crossbar -40"
    visited, queue = {start}, deque([start])
    while queue:
        for destination in graph[queue.popleft()] - visited:
            queue.append(destination)
            visited.add(destination)
    expected = sorted(p for p in labels if not check.parts[p].motion)
    return {"fixed_parts": expected, "connected_fixed_parts": sorted(visited),
            "unconnected_fixed_parts": sorted(set(expected)-visited)}


def insertion_checks(check):
    from revision_validation import axial_insertions

    rows = []
    for side in ("left", "right"):
        # Install the kingpin from above, before fitting the motor, wheel or
        # lower thrust bush. Leave the brake/stop carrier pins seated.
        remove = [f"{side} lower kingpin bush", f"{side} original rim", f"{side} original tyre",
                  f"{side} spindle", f"{side} spindle inner collar", f"{side} spindle inner spacer",
                  f"{side} outer thrust collar", f"{side} hubcap adapter", f"{side} original yellow hubcap"]
        remove.extend(["88013 motor"] if side == "left" else ["right upper kingpin bush"])
        shaft = f"{side} kingpin"
        matches = next(r["matches"] for r in check.records if r["part"] == shaft)
        seats = [r["part"] for r in matches] if side == "left" else []
        rows.extend(axial_insertions(check, shaft, -Y, 220, remove,
                                    ("fit kingpin before wheel stack and motor",), seats))
        # The complete tyre and rim are placed on a preloaded spindle from
        # the outboard side, followed by the thrust bush and original cap.
        remove = [f"{side} original rim", f"{side} original tyre", f"{side} outer thrust collar",
                  f"{side} hubcap adapter", f"{side} original yellow hubcap",
                  f"{side} spindle inner collar"]
        rows.extend(axial_insertions(check, f"{side} spindle", (X if side == "right" else -X),
                                    180, remove, ("fit spindle before wheel and cap",), []))
    for row in rows:
        row.pop("tooth_interleave_requires_physical_check")
    return rows


def report(kart, step_deg=.5):
    from steering import bisect_angle, sweep_row

    check = AxleCheck(kart)
    check.connections()
    interfaces = check.wheel_and_pivot_seats()
    for part in kart.flat():
        check.verify(np.allclose(part.r.T @ part.r, np.eye(3)) and np.isclose(np.linalg.det(part.r), 1),
                     f"{part.name}: proper rigid placement")
    stops = [mechanical_stop(check, side) for side in (-1, 1)]
    command = [bisect_angle(kart.link, sign * 30, stops) for sign in (-1, 1)]
    reserve = [abs(s-c) for s,c in zip(stops, command)]
    sample = sorted(set(np.linspace(stops[0] + .02, stops[1] - .02,
                                   math.ceil((stops[1]-stops[0])/step_deg) + 1)) | set(command) | {0.0})
    intersections = Counter()
    for angle in sample:
        for pair in check.collision_pairs(float(angle)):
            intersections[tuple(pair)] += 1
    # Localized contact records at the stop discovery positions, distinct
    # from the ordinary sweep. No parts are dropped from collision checking.
    stop_contacts = [check.collision_pairs(angle + math.copysign(.005, angle)) for angle in stops]
    roll_intersections = []
    for angle in (command[0], 0.0, command[1]):
        pose = SimpleNamespace(lib=kart.lib, flat=lambda spin=0: kart.flat(angle, spin))
        rolling_check = AxleCheck(pose)
        rolling_check.mates = check.mates
        for spin in range(0, 360, 15):
            pairs = rolling_check.collision_pairs(spin)
            if pairs:
                roll_intersections.append({"motor_angle_deg": angle, "wheel_spin_deg": spin, "pairs": pairs})
    structure = audit_structure(check)
    insertions = insertion_checks(check)
    rows = [sweep_row(kart.link, float(angle)) for angle in sample]
    bounds = [(kart.lib.mesh(p.part)[0] @ p.r.T + p.p).reshape(-1, 3) for p in kart.flat()]
    points = np.concatenate(bounds)
    nominal = {"min_ldu": clean(points.min(0)), "max_ldu": clean(points.max(0))}
    safe = {
        "neutral_intersections_clear": not check.collision_pairs(0),
        "command_and_calibration_sweep_clear": not intersections,
        "linkage_closure_at_all_samples": bool(max(r["linkage_closure_error_ldu"] for r in rows) < 1e-8),
        "numeric_connections_and_retention_passed": not check.failures,
        "each_stop_has_at_least_three_motor_deg_reserve": min(reserve) >= 3,
        "fixed_frame_and_motor_are_connected": not structure["unconnected_fixed_parts"],
        "sampled_axle_paths_clear": not any(r["preview_path_interferences"] for r in insertions),
        "stop_contact_limited_to_designated_arm_and_stop": all(
            hits and all(stop in pair and any(arm in name for name in pair) for pair in hits)
            for hits, stop, arm in zip(stop_contacts, ("left hard stop", "right hard stop"),
                                       ("left keyed arm", "right keyed arm"))),
        "sampled_wheel_rotation_clear": not roll_intersections,
    }
    return {
        "revision": "V4 steering milestone",
        "build_ready": False,
        "vehicle_cad_acceptance": False,
        "steering_coupon_cad_acceptance": all(safe.values()),
        "physical_validation": False,
        "checks": safe, "validation_failures": check.failures,
        "sample_count": len(sample), "max_sample_interval_deg": step_deg,
        "tolerance_ldu": .02,
        "intersections": [{"parts": list(pair), "sample_count": count}
                          for pair, count in sorted(intersections.items())],
        "neutral_bom_placement_count": len(check.parts),
        "geometry_bounds": nominal, "wheel_interfaces": interfaces,
        "connection_seats": check.records, "structure": structure, "insertion_checks": insertions,
        "hard_stop_motor_deg": stops, "hard_stop_contact_pairs": stop_contacts,
        "command_motor_deg": command, "calibration_reserve_motor_deg": reserve,
        "wheel_spin_sweep": {"pose_count": 72, "spin_step_deg": 15, "intersections": roll_intersections},
        "points": rows,
        "limitations": [
            "Triangle crossing checks with sampled poses and explicit pin, keyed, tyre and cap contacts.",
            "The named knuckle-to-spindle thrust faces use the existing 0.02 LDU surface tolerance "
            "along the real spindle axis to distinguish zero-gap contact from axial overlap.",
            "Chassis, charging access, bodywork, lower figure and compliant cable fit are outside the axle coupon.",
            "No fatigue, deflection, wheel play, friction, motor-stall response or app behavior has been physically measured.",
        ]
    }
