"""Mechanical checks for the pinned Technic revision and its two drive ratios."""
from collections import Counter, defaultdict, deque
from dataclasses import replace
from hashlib import sha256
from itertools import combinations
import math

import fcl
import numpy as np

from geometry import I, X, Y, Z, rotation
from validate import (Bore, Inspection, PEG_PARTS, SHAFT_PARTS, axial_overlap,
                      clean, interval)


AXLES = SHAFT_PARTS | {"32062.dat", "3708.dat"}
REQUEST = fcl.CollisionRequest()


def hit(check, a, b):
    return check.crosses(a, b, {a.name: check.object(a), b.name: check.object(b)})


class RevisionInspection(Inspection):
    def bores(self, part):
        if part == "32449.dat":
            result = list(super().bores(part))
            # This thin liftarm renders one of its two round holes from a paired
            # face primitive and the other as a centered 10 LDU subpart.
            for p, r, chain in self.lib.references(
                    part, lambda name: name in ("beamhol2.dat", "peghole.dat")):
                if chain[-1] == "beamhol2.dat":
                    result.append(Bore(p, r[:, 1], 5, "round", "/".join(chain)))
                elif len(chain) == 1 and p[1] < 0:
                    result.append(Bore(p + 5 * Y, r[:, 1], 5, "round", "/".join(chain)))
            return result
        return super().bores(part)

    def connections(self):
        bores = [(part, b.in_world(part)) for part in self.parts.values()
                 for b in self.bores(part.part)]
        for part in self.parts.values():
            if part.part not in PEG_PARTS | AXLES:
                continue
            span = self.lib.bounds(part.part)[1][0]
            matches = []
            a = part.r[:, 0]
            for component, bore in bores:
                if (component.name == part.name
                        or (part.part in PEG_PARTS and bore.mode != "round")):
                    continue
                engagement = axial_overlap(part.p, a, span, bore)
                if engagement < 1:
                    continue
                offset = float((bore.center - part.p) @ a)
                match = {"part": component.name, "bore": bore.source, "mode": bore.mode,
                         "engagement_ldu": round(engagement, 4),
                         "limits_ldu": [offset - bore.half_length, offset + bore.half_length]}
                if part.part in AXLES and bore.clock is not None:
                    c = bore.clock / np.linalg.norm(bore.clock)
                    angle = math.degrees(math.acos(np.clip(max(abs(c @ part.r[:, 1]),
                                                               abs(c @ part.r[:, 2])), 0, 1)))
                    match["cross_phase_error_deg"] = round(angle, 5)
                    self.verify(angle < .1, f"{part.name}: incompatible keyed phase with {component.name}")
                matches.append(match)
                self.pair(part.name, component.name)
            matches.sort(key=lambda m: m["limits_ldu"])
            if part.part in PEG_PARTS:
                length = 60 if part.part == "42924.dat" else 40
                covered = sum(m["engagement_ldu"] for m in matches)
                continuous = all(abs(v["limits_ldu"][1] - w["limits_ldu"][0]) < .02
                                 for v, w in zip(matches, matches[1:]))
                self.verify(covered >= length - 1 and continuous, f"{part.name}: incomplete pin seating")
            else:
                self.verify(len(matches) >= 2 and any(m["mode"] == "keyed" for m in matches),
                            f"{part.name}: requires a keyed mate and further support")
            self.records.append({"part": part.name, "part_id": part.part,
                                 "axis": clean(a), "matches": matches})

        for name in self.kart.integrated_pins:
            part = self.parts[name]
            axis = part.r[:, 0]
            stem = part.p + 20 * axis
            matches = [other.name for other, bore in bores if bore.mode == "round"
                       and np.linalg.norm(bore.center - stem) < .02 and abs(bore.axis @ axis) > .99]
            self.verify(len(matches) == 1, f"{name}: integrated 20 LDU pin seat")
            for other in matches:
                self.pair(name, other)
            self.records.append({"part": name, "part_id": part.part, "axis": clean(axis),
                                 "matches": [{"part": other, "engagement_ldu": 20, "mode": "round",
                                              "bore": "15100 integral pin to round socket"}
                                             for other in matches]})
        for side in (-1, 1):
            for z in (240, 300):
                name = f"seat stud pin {side}/{z}"
                rail = f"upper side rail {side}"
                part = self.parts[name]
                self.verify(any(np.linalg.norm(bore.in_world(self.parts[rail]).center
                                                - (part.p + 10 * Y)) < .02
                                for bore in self.bores(self.parts[rail].part)),
                            f"{name}: half pin at liftarm top")
                self.pair(name, rail)
                self.pair(name, f"seat stack brick {side}/{z}/-34")
        return self.records

    def wheel_interfaces(self):
        rows = []
        for prefix, kind, rim, tire, shaft, offset, deck in (
            ("drive-left", "rear", "rim", "tyre", "wheel axle", -3, 8),
            ("drive-right", "rear", "rim", "tyre", "wheel axle", -3, 8),
            ("left", "front", "front rim", "front tyre", "spindle", 0, 16),
            ("right", "front", "front rim", "front tyre", "spindle", 0, 16),
        ):
            label = lambda name: f"{prefix} {name}"
            a, b = self.parts[label(rim)], self.parts[label(tire)]
            cap_name = label(f"stock {kind} hubcap (plain CAD geometry)")
            cap, adapter = self.parts[cap_name], self.parts[label(f"{kind} hubcap adapter")]
            self.verify(np.allclose(b.p, a.p + offset * a.r[:, 2]) and np.allclose(a.r, b.r),
                        f"{prefix}: original wheel rim and tyre alignment")
            self.verify(np.allclose(cap.p + deck * cap.r[:, 1], adapter.p)
                        and np.allclose(adapter.r, cap.r), f"{prefix}: cap clutch geometry")
            self.pair(a.name, b.name)
            # Stock step 389 explicitly connects the rear dish to this round
            # brick. The dish's official subpart omits its edge stud cavities.
            self.pair(adapter.name, cap.name)
            axes = next(r["matches"] for r in self.records if r["part"] == label(shaft))
            keyed = next(m for m in axes if m["part"] == adapter.name)
            thrust_name = "wheel cap thrust collar" if kind == "rear" else "front cap thrust collar"
            thrust = self.parts[label(thrust_name)]
            outward = np.sign(a.p[0]) * X
            clearance = fcl.distance(self.object(a), self.object(thrust), fcl.DistanceRequest(),
                                     fcl.DistanceResult())
            self.verify(not hit(self, a, thrust) and abs(clearance) < .03,
                        f"{prefix}: rim shoulder must contact its thrust collar")
            self.verify(np.isclose(interval(thrust, outward, self.lib.bounds(thrust.part))[1],
                                   interval(adapter, outward, self.lib.bounds(adapter.part))[0]),
                        f"{prefix}: collar and adapter base do not meet")
            rows.append({"wheel": prefix, "adapter_engagement_ldu": keyed["engagement_ldu"],
                         "prior_engagement_ldu": 4, "outer_seat_surface_distance_ldu": clearance,
                         "cap_clutch_verified_by": "LEGO step 389 and oriented LDraw mating plane",
                         "physical_endplay_tested": False})
        return rows


def encode_features(features):
    return [{"origin_ldu": clean(p), "axis_or_scaled_axis": clean(axis), "files": list(path)}
            for p, axis, path in features]


def dimensions(check):
    kart = check.kart
    rear, front = (check.parts[name] for name in ("drive-right tyre", "right front tyre"))
    rear_radius = kart.lib.bounds(rear.part)[1][0]
    front_radius = kart.lib.bounds(front.part)[1][0]
    wb = front.p[2] - rear.p[2]
    # Support plane tangent to both round tyres, with the nominal tyre radii.
    low, high = -.1, .1
    dy = front.p[1] - rear.p[1]
    for _ in range(40):
        pitch = (low + high) / 2
        if dy * math.cos(pitch) - wb * math.sin(pitch) + front_radius - rear_radius > 0:
            low = pitch
        else:
            high = pitch
    down = np.array([0., math.cos(pitch), -math.sin(pitch)])
    plane = rear.p @ down + rear_radius
    candidates = []
    for part in check.parts.values():
        if not part.name.endswith((" tyre", " rim")):
            vertices = kart.lib.mesh(part.part)[0]
            candidates.append((float(plane - np.max(vertices @ (part.r.T @ down)) - part.p @ down),
                               part.name))
    gap, limiting = min(candidates)
    wheel_rpms = [speed * 1e6 / (60 * math.pi * (.8 * rear_radius)) for speed in (5, 10)]
    return {"ground_clearance_mm": round(.4 * gap, 3), "ground_clearance_limited_by": limiting,
            "static_pitch_deg": round(math.degrees(pitch), 4), "wheelbase_mm": .4 * wb,
            "rear_track_mm": .8 * rear.p[0], "front_track_mm": .8 * front.p[0],
            "target_speed_kmh": [5, 10], "wheel_rpm": [round(v) for v in wheel_rpms],
            "required_motor_output_rpm": [round(v * kart.spur_teeth[1] / kart.spur_teeth[0])
                                           for v in wheel_rpms]}


def gear_report(check, step):
    teeth = check.kart.spur_teeth
    # Integer tooth counts give the repeat across both asymmetric wheel stacks.
    period = 360 * teeth[1] // math.gcd(*teeth)
    report = []
    for prefix in ("drive-left", "drive-right"):
        parts = {n.removeprefix(prefix + " "): p for n, p in check.parts.items()
                 if n.startswith(prefix + " ")}
        a, b = [parts[label] for label in ("pinion", "driven gear")]
        separation = float(np.linalg.norm(a.p - b.p))
        phase_aligned = bool(abs((a.p - b.p) @ X) < .02)
        check.verify(abs(separation - 40) < .02 and phase_aligned,
                     f"{prefix}: rear center distance and alignment")
        check.pair(a.name, b.name)
        orbit = {"pinion": 1, "input axle": 1, "input thrust inner": 1, "input outer collar": 1,
                 **{name: -teeth[0] / teeth[1] for name in
                    ("driven gear", "wheel axle", "wheel inner collar", "wheel outer collar",
                     "wheel cap thrust collar", "rim", "tyre", "rear hubcap adapter",
                     "stock rear hubcap (plain CAD geometry)")}}
        nearby = list(check.parts.values())
        pairs = []
        for name in orbit:
            p = parts[name]
            lo, hi = interval(p, X, check.lib.bounds(p.part))
            radius = np.linalg.norm(check.lib.mesh(p.part)[0].reshape(-1, 3)[:, :2], axis=1).max()
            if "axle" in name:
                radius = 7
            for other in nearby:
                if (other.name == p.name
                        or (other.name in {parts[v].name for v in orbit}
                            and not (p.name == a.name and other.name == b.name))
                        or frozenset((p.name, other.name)) in check.mates):
                    continue
                spans = [interval(other, axis, check.lib.bounds(other.part)) for axis in I]
                if min(hi, spans[0][1]) - max(lo, spans[0][0]) <= .02:
                    continue
                q = p.p[1:]
                nearest = np.clip(q, [s[0] for s in spans[1:]], [s[1] for s in spans[1:]])
                if np.linalg.norm(q - nearest) <= radius:
                    pairs.append((name, other))
        hits = Counter()
        mesh_hits = 0
        samples = np.linspace(0, period, math.ceil(period / step) + 1)
        # Exact tooth profile mesh gets finer sampling than the full assembly.
        tooth_samples = np.linspace(0, 360 / teeth[0], 181)
        for theta in tooth_samples:
            pinion = check.moving_part(a, X, theta)
            driven = check.moving_part(b, X, -theta * teeth[0] / teeth[1])
            mesh_hits += bool(fcl.collide(check.object(pinion), check.object(driven),
                                          REQUEST, fcl.CollisionResult()))
        for theta in samples:
            current = {n: check.moving_part(parts[n], X, theta * ratio) for n, ratio in orbit.items()}
            for name, other in pairs:
                if hit(check, current[name], other):
                    hits[(name, other.name)] += 1
        supports = []
        for name in ("input axle", "wheel axle"):
            matching = next(r["matches"] for r in check.records if r["part"] == parts[name].name)
            bearings = [m for m in matching if "bearing rail" in m["part"] or
                        m["part"].endswith("outer bearing T")]
            bearing_x = sorted(abs(check.parts[m["part"]].p[0]) for m in bearings)
            check.verify(len(bearing_x) == 3 and all(m["engagement_ldu"] >= 19 for m in bearings),
                         f"{parts[name].name}: three bearing seats")
            supports.append({"shaft": name, "bearing_centres_outward_ldu": bearing_x,
                             "bearing_span_mm": .4 * (max(bearing_x) - min(bearing_x)),
                             "bearing_seats": bearings,
                             "tyre_centre_overhang_mm": .4 * (abs(parts["tyre"].p[0]) - max(bearing_x))
                             if name == "wheel axle" else None})
        report.append({"side": prefix, "parts": [a.part, b.part], "teeth": teeth,
                       "centre_distance_mm": .4 * separation, "gear_axis_alignment": phase_aligned,
                       "tooth_period_samples": len(tooth_samples), "tooth_intersection_samples": mesh_hits,
                       "full_pinion_rotation_deg": period, "full_rotation_samples": len(samples),
                       "sweep_intersections": [{"rotating_part": a, "other": b, "samples": n}
                                               for (a, b), n in sorted(hits.items())],
                       "supports": supports})
    return report



def overhang_study(check):
    mount = check.parts["drive-right outer bearing T"]
    wheel = check.parts["drive-right tyre"]
    placements = [
        ("relieved installed bearing", mount),
        ("relieved 12 mm screen", replace(mount, p=mount.p + 10 * X)),
        ("straight 12 mm screen", replace(check.parts["drive-right bearing rail 200"],
                                         part="32523.dat", p=np.array([230., 0., -60.]))),
    ]
    output = []
    angles = list(range(0, 360, 5))
    for label, bearing in placements:
        collisions = {}
        for part in (wheel, check.parts["drive-right rim"]):
            count = sum(hit(check, bearing, check.moving_part(part, X, angle)) for angle in angles)
            collisions[part.part] = count
        output.append({"case": label, "bearing_part": bearing.part,
                       "overhang_mm": .4 * (wheel.p[0] - bearing.p[0]),
                       "wheel_samples": len(angles), "intersections_by_part": collisions,
                       "mounting_verified": label == "relieved installed bearing"})
    return output

def steering_report(check, step):
    k = check.kart
    block_names = [f"rack end stop block {side}" for side in (-1, 1)]
    slide = check.parts["rack cross slide"]
    pinion = check.parts["rack drive pinion"]
    stops = []
    for side, block in zip((-1, 1), block_names):
        low, high = 0., 35.
        for _ in range(20):
            mid = (low + high) / 2
            moving = replace(slide, p=slide.p + side * mid * X)
            if fcl.collide(check.object(moving), check.object(check.parts[block]),
                           REQUEST, fcl.CollisionResult()):
                high = mid
            else:
                low = mid
        stops.append(side * high)
    steer_gain = 360 / (8 * 12)
    range_ldu = np.linspace(-k.rack_travel, k.rack_travel, math.ceil(2 * k.rack_travel / step) + 1)
    samples = []
    hits = Counter()
    sensitivity_hits = 0
    for travel in range_ldu:
        angles = [row[0] for row in k.linkage(travel).values()]
        a, b = np.radians(angles)
        equivalent = math.degrees(math.atan(2 * math.tan(a) * math.tan(b)
                                            / (math.tan(a) + math.tan(b)))) if abs(travel) > .001 else 0.
        end_error = max(abs(np.linalg.norm(row[1] - (side * np.array([60, 0])
                        + np.array([travel, k.rack_z]))) - 80) for side, row in k.linkage(travel).items())
        check.verify(end_error < 1e-6, f"steering link closure at {travel:g} LDU")
        direction = 1 if travel > 0 else -1
        inner, outer = (angles[1], angles[0]) if direction > 0 else tuple(angles)
        ideal_outer = 0.
        if abs(equivalent) > .001:
            radius = (k.front_wheel_z - k.rear_z) / abs(math.tan(math.radians(equivalent)))
            ideal_outer = math.copysign(math.degrees(math.atan(
                (k.front_wheel_z - k.rear_z) / (radius + k.front_pivot_x))), travel)
        samples.append({"rack_travel_ldu": float(travel), "motor_angle_deg": -travel * steer_gain,
                        "left_deg": angles[0], "right_deg": angles[1], "inner_deg": inner,
                        "outer_deg": outer, "equivalent_deg": equivalent, "ideal_outer_deg": ideal_outer,
                        "tie_rod_length_error_ldu": end_error})
        for a, b in check.collision_pairs(travel * k.steer_limit / k.rack_travel, moving_only=True):
            hits[(a, b)] += 1
        sensitivity_hits += hit(check, replace(slide, p=slide.p + travel * X),
                                replace(pinion, p=pinion.p - .25 * Y,
                                        r=rotation(Z, -travel * steer_gain) @ pinion.r))
    check.verify(min(map(abs, stops)) > k.rack_travel, "positive stop lies beyond neutral command range")
    stop_sweep = Counter()
    for travel in np.linspace(stops[0] + .02, stops[1] - .02, math.ceil((stops[1] - stops[0]) / step) + 1):
        if abs(travel) <= k.rack_travel:
            continue
        for a, b in check.collision_pairs(travel * k.steer_limit / k.rack_travel, moving_only=True):
            stop_sweep[(a, b)] += 1
    pivot_to_tyre = {}
    for label, side in (("left", -1), ("right", 1)):
        wheel = check.parts[f"{label} front tyre"]
        pin = check.parts[f"{label} short kingpin"]
        pivot_to_tyre[label] = round(abs(wheel.p[0] - pin.p[0]) * .4, 3)
    return {"calibration_stops_ldu": stops, "target_equivalent_deg": 25,
            "equivalent_range_deg": [samples[0]["equivalent_deg"], samples[-1]["equivalent_deg"]],
            "geometry_turn_radius_mm": .4 * (k.front_wheel_z - k.rear_z) /
            math.tan(math.radians(samples[-1]["equivalent_deg"])),
            "minimum_motor_calibration_margin_deg": (min(map(abs, stops)) - k.rack_travel) * steer_gain,
            "rows": samples, "scrub_radius_mm_at_straight": pivot_to_tyre,
            "prior_kingpin_offset_mm": 28, "kingpin_layout": "nominally vertical in chassis coordinates",
            "command_intersections": [{"parts": p, "samples": n} for p, n in sorted(hits.items())],
            "overtravel_intersections": [{"parts": p, "samples": n}
                                         for p, n in sorted(stop_sweep.items())],
            "rack_mesh_sensitivity": {"upward_pinion_offset_ldu": .25,
                                      "sweep_intersection_samples": sensitivity_hits,
                                      "tested_sample_count": len(samples),
                                      "included_in_model": False}}


def load_paths(check):
    adjacency = defaultdict(set)
    for pair in check.mates:
        a, b = sorted(pair)
        adjacency[a].add(b)
        adjacency[b].add(a)

    blocked = {p.name for p in check.parts.values() if p.part in AXLES or p.motion
               or p.name.endswith((" pinion", " driven gear"))}

    def path(start, end, rigid_only=False):
        pending = deque([(start, [start])])
        visited = {start} | (blocked if rigid_only else set())
        while pending:
            here, hops = pending.popleft()
            if here == end:
                return hops
            for next_part in sorted(adjacency[here] - visited):
                visited.add(next_part)
                pending.append((next_part, hops + [next_part]))
        return []

    rows = []
    for side, sign in (("left", -1), ("right", 1)):
        for station in (160, 200, "T"):
            suffix = f"bearing rail {station}" if station != "T" else "outer bearing T"
            start = f"drive-{side} {suffix}"
            end = f"longitudinal rail {sign}"
            rows.append({"from": start, "to": end, "verified_mating_path": path(start, end, rigid_only=True)})
        for end in ("lower kingpin crossbeam", "Mario bottom plate (stock step 419)"):
            start = f"longitudinal rail {sign}"
            rows.append({"from": start, "to": end, "verified_mating_path": path(start, end, rigid_only=True)})
    rows.append({"from": "longitudinal rail -1", "to": "longitudinal rail 1",
                 "verified_mating_path": path("longitudinal rail -1", "longitudinal rail 1",
                                              rigid_only=True)})
    check.verify(all(row["verified_mating_path"] for row in rows), "continuous fixed chassis load paths")
    disconnected = sorted(set(check.parts) - set(path_name for path_name in adjacency
                                               if path("longitudinal rail -1", path_name)))
    return {"connections": rows, "isolated_parts": disconnected,
            "strength": {"status": "estimated static bearing reactions only",
                         "method": "two support limit case from inner and outer stations; intermediate "
                                   "bearing load share depends on friction, clearances and compliance",
                         "outer_reaction_times_wheel_load": (260 - 160) / (220 - 160),
                         "inner_reaction_times_wheel_load": -(260 - 220) / (220 - 160),
                         "baseline_bending_arm_mm": 24, "revision_bending_arm_mm": 16,
                         "stress_or_fatigue_measured": False}}


def insertion_paths(check):
    """Sample rigid linear insertions and identify access gained by preassembly."""
    rows = []
    for prefix, side in (("drive-left", -1), ("drive-right", 1)):
        for name, reach, remove, skip in (
            ("input axle", 130, ("input outer collar", "rim", "tyre", "rear hubcap adapter",
                                 "stock rear hubcap (plain CAD geometry)"), ()),
            ("wheel axle", 210, ("wheel cap thrust collar", "rim", "tyre", "rear hubcap adapter",
                                "stock rear hubcap (plain CAD geometry)"), ()),
            ("pinion", 70, ("bearing rail 200", "outer bearing T",
                            "outer bearing round pin", "outer bearing vertical spacer",
                            "outer bearing brace pin", "outer bearing brace lower pin",
                            "input axle", "input outer collar", "rim", "tyre", "rear hubcap adapter",
                            "stock rear hubcap (plain CAD geometry)"), ("driven gear",)),
            ("driven gear", 70, ("bearing rail 200", "outer bearing T",
                                 "outer bearing round pin", "outer bearing vertical spacer",
                                 "outer bearing brace pin", "outer bearing brace lower pin",
                                 "wheel axle", "wheel outer collar", "input outer collar", "wheel cap thrust collar",
                                 "rim", "tyre", "rear hubcap adapter",
                                 "stock rear hubcap (plain CAD geometry)"), ("pinion",)),
            ("gearbox rear cross tie -160", 60, ("tyre", "rim"), ()),
        ):
            rows.extend(axial_insertions(check, f"{prefix} {name}", side * X, reach,
                                         [f"{prefix} {item}" for item in remove], remove,
                                         [f"{prefix} {item}" for item in skip]))
    for prefix in ("left", "right"):
        rows.extend(axial_insertions(check, f"{prefix} short kingpin", -Y, 160,
                                     [f"{prefix} upper kingpin collar"], ("upper collar",),
                                     []))
    return rows


def axial_insertions(check, name, direction, reach, remove, description, extra_mates):
    part = check.parts[name]
    mates = set(extra_mates)
    if part.part in PEG_PARTS | AXLES:
        for record in check.records:
            if record["part"] == name:
                mates.update(m["part"] for m in record["matches"])
    endpoints = np.array([part.p, part.p + reach * direction])
    mesh = check.lib.mesh(part.part)[0] @ part.r.T
    lower = endpoints.min(0) + mesh.min((0, 1))
    upper = endpoints.max(0) + mesh.max((0, 1))
    candidates = []
    for other in check.parts.values():
        if other.name == name or other.name in mates:
            continue
        bounds = np.array([interval(other, axis, check.lib.bounds(other.part)) for axis in I])
        if np.all(np.minimum(upper, bounds[:, 1]) - np.maximum(lower, bounds[:, 0]) > .02):
            candidates.append(other)
    collisions = set()
    positions = np.linspace(reach, 0, math.ceil(reach / 2.5) + 1)
    for distance in positions:
        current = replace(part, p=part.p + distance * direction)
        for other in candidates:
            if hit(check, current, other):
                collisions.add(other.name)
    return [{"part": name, "method": "linear outside-to-seat samples, with validated coaxial seats exempted",
             "samples": len(positions), "insertion_axis": clean(-direction),
             "closed_assembly_interferences": sorted(collisions),
             "preassembly_remove": list(description),
             "preview_path_interferences": sorted(collisions - set(remove)),
             "tooth_interleave_requires_physical_check": bool(extra_mates)}]


def report(kart, steering_step=.5, gear_step=6.):
    from revision_envelopes import clearances, mass_properties

    check = RevisionInspection(kart)
    for part in check.parts.values():
        check.verify(np.allclose(part.r.T @ part.r, I, atol=1e-7)
                     and np.isclose(np.linalg.det(part.r), 1, atol=1e-7),
                     f"{part.name}: rigid and right-handed transform")
    connections = check.connections()
    studs = check.stud_mates()
    wheels = check.wheel_interfaces()
    mounts = check.check_mount_faces()
    measurements = dimensions(check)
    gears = gear_report(check, gear_step)
    collisions = check.collision_pairs(0)
    steering = steering_report(check, steering_step)
    load = load_paths(check)
    insertion = insertion_paths(check)
    envelopes = clearances(check)
    mass = mass_properties(check, measurements)
    static_rear_load = mass["total_mass_g"] / 1000 * 9.81 * mass["rear_axle_static_load_percent"] / 200
    load["strength"]["estimated_rear_wheel_force_n"] = round(static_rear_load, 2)
    load["strength"]["estimated_outer_bearing_reaction_n"] = round(
        static_rear_load * load["strength"]["outer_reaction_times_wheel_load"], 2)
    required = {"t1116c01.dat": 1, "t1190c01.dat": 2, "22169.dat": 1,
                "15038.dat": 2, "44771.dat": 2, "56908.dat": 2, "41897.dat": 2}
    count = Counter(p.part for p in check.parts.values())
    check.verify(all(count[p] == n for p, n in required.items()), "required hardware and donor wheels")
    open_gear = any(g["sweep_intersections"] or g["tooth_intersection_samples"] for g in gears)
    open_envelope = any(z["part_intersections"] for section in ("mario_envelopes", "cable_and_plug_envelopes")
                        for z in envelopes[section])
    return {
        "status": "engineering CAD revision",
        "ratio": kart.ratio.label,
        "build_ready": False,
        "cad_checks_passed": not (check.failures or collisions or steering["command_intersections"]
                                  or steering["overtravel_intersections"] or open_gear or open_envelope
                                  or load["isolated_parts"]
                                  or any(p["preview_path_interferences"] for p in insertion)),
        "physical_test_performed": False,
        "coordinate_system": {"x": "right", "y": "down", "z": "front", "mm_per_ldu": .4},
        "conditions": {"reference_library": "LDraw Official Complete",
                       "bundled_reference_archive_sha256": "5aa29ab0e89f8956922eb3ccee8bdc98b99c1b51f2766ca3419315b9ad210241",
                       "nominal_mesh_surface_tolerance_ldu": .02, "gear_step_pinion_deg": gear_step,
                       "steering_step_ldu": steering_step,
                       "method": "Triangle crossings plus feature-based joints. Covers sampled motion, "
                                 "with padded AABB checks for estimated envelopes.",
                       "limits": ["Open or simplified library surfaces and molded tolerances limit accuracy.",
                                  "Coaxial round and keyed seats and the stock dish clutch are checked by "
                                  "their features and exempted from general crossing counts.",
                                  "No strength, friction, backlash, cable flexibility or dynamic loads "
                                  "are validated by the CAD checks."]},
        "source_parts_sha256": {name: sha256(kart.lib.path(name).read_bytes()).hexdigest()
                                for name in sorted(count)},
        "hardware_geometry": {
            "drive_outputs": encode_features(kart.motor_outputs),
            "drive_mount_holes": encode_features(kart.motor_mounts),
            "drive_mount_faces": mounts,
            "hub_mount_holes": encode_features(kart.hub_mounts),
            "motor_88013_face_holes": encode_features(kart.steer_mounts),
            "motor_88013_output": encode_features(kart.steer_outputs),
            "motor_88013_side_connections": [p for p in connections
                                             if p["part"].startswith("steering motor mount pin")],
            "required_part_counts": required,
        },
        "dimensions": measurements,
        "stud_connections": studs,
        "pin_and_axle_connections": connections,
        "wheel_and_hubcap_interfaces": wheels,
        "gearboxes": gears,
        "rear_overhang_screens": overhang_study(check),
        "load_paths": load,
        "unexpected_neutral_surface_intersections": collisions,
        "steering": steering,
        "assembly_insertions": insertion,
        "figure_electronics_and_cables": envelopes,
        "mass_estimate": mass,
        "numeric_failures": check.failures,
        "physical_acceptance": [
            "First verify rack tooth travel, stop contact order and return to center by hand. "
            "Measure range and center backlash before powering the steering motor.",
            "Check the captive assembly order, endplay and pin retention on both sides. Load both wheels "
            "in steering and drive directions and inspect the gearbox, seat and rail joints.",
            "Fit Mario, secure the leads without moving-part contact and check both access modes with actual plugs.",
            "Verify BuWizz low-power position stops, independent wheel direction and remote shutdown on a stand.",
            "Measure axle masses, temperatures, current and loaded speed for both ratios on level ground.",
        ],
    }
