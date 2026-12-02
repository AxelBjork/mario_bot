"""Mechanical checks for the pinned Technic revision and its two drive ratios."""
from collections import Counter, defaultdict, deque
from dataclasses import replace
from hashlib import sha256
from itertools import combinations
import math

import fcl
import numpy as np

from ldraw.cad.geometry import I, X, Y, Z, rotation
from ldraw.cad.connections import (Bore, Inspection, PEG_PARTS, SHAFT_PARTS, axial_overlap,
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
