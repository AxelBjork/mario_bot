"""Check LDraw connection axes, gear rotation, and triangle intersections."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

import fcl
import numpy as np

from geometry import X, Y, Z, rotation

PEG_PARTS = {"61332.dat", "3673.dat", "42924.dat"}
SHAFT_PARTS = {"3707.dat", "3705.dat", "3706.dat", "4519.dat", "44294.dat", "32073.dat"}
STUD_PARTS = {
    "3958.dat", "7212p01.dat", "15535.dat", "3894.dat", "2456.dat", "3004.dat", "3005.dat", "3007.dat", "3009.dat", "3010.dat", "3024.dat", "3029.dat",
    "3031.dat", "3032.dat", "3036.dat", "3623.dat", "3666.dat", "3700.dat", "3701.dat",
    "3702.dat", "3710.dat", "3795.dat", "6541.dat", "6636.dat", "39789.dat", "92438.dat",
}
BORE_PRIMITIVES = {
    "connhole.dat", "connhol3.dat", "peghole.dat", "axlehole.dat", "axlehol4.dat",
    "axl3hole.dat", "axlehol5.dat", "axl2hol8.dat", "axl5hol8.dat", "axl3hol8.dat", "bush.dat", "bush0.dat",
}
TOLERANCE = 0.02


@dataclass
class Bore:
    center: np.ndarray
    axis: np.ndarray
    half_length: float
    mode: str
    source: str
    clock: np.ndarray | None = None

    def in_world(self, part):
        return Bore(part.p + part.r @ self.center, part.r @ self.axis, self.half_length,
                    self.mode, self.source, None if self.clock is None else part.r @ self.clock)


def aligned(p, u, q, v):
    return (np.linalg.norm(np.cross(u, v)) < TOLERANCE
            and np.linalg.norm(np.cross(q - p, u)) < TOLERANCE)


def axial_overlap(p, u, half_length, bore):
    if not aligned(p, u, bore.center, bore.axis):
        return 0
    offset = float(np.dot(bore.center - p, u))
    return float(max(0.0, min(half_length, offset + bore.half_length)
                     - max(-half_length, offset - bore.half_length)))


def interval(placement, axis, bounds):
    lower, upper = bounds
    direction = placement.r.T @ axis
    return float(placement.p @ axis + np.minimum(lower * direction, upper * direction).sum()), \
        float(placement.p @ axis + np.maximum(lower * direction, upper * direction).sum())




def clip_to_slab(vertices, axis, low, high):
    polygon = list(vertices)
    for boundary, side in ((low, 1), (high, -1)):
        if not polygon:
            break
        result = []
        for start, end in zip(polygon, polygon[1:] + polygon[:1]):
            first = side * (start[axis] - boundary)
            second = side * (end[axis] - boundary)
            if (first >= 0) != (second >= 0):
                result.append(start + (end - start) * (first / (first - second)))
            if second >= 0:
                result.append(end)
        polygon = result
    return polygon


def clean(vector):
    return [round(float(value), 6) for value in vector]


class Inspection:
    def __init__(self, kart):
        self.kart = kart
        self.lib = kart.lib
        flat = kart.flat()
        self.parts = {p.name: p for p in flat}
        if len(self.parts) != len(flat):
            raise ValueError("All placements must have unique names")
        self.mates = set()
        self.records = []
        self.failures = []

    def verify(self, condition, description):
        if not condition:
            self.failures.append(description)

    def pair(self, a, b):
        self.mates.add(frozenset((a, b)))

    @lru_cache(maxsize=None)
    def bores(self, part):
        if part in PEG_PARTS | SHAFT_PARTS:
            return []
        # These molded parts model the cross-hole with individual faces or a bush primitive.
        if part == "15535.dat":
            return [Bore(4 * Y, Y, 4, "round", "s/15535s01.dat + p/stud4h.dat")]
        if part == "3648b.dat":
            return [Bore(np.zeros(3), Z, 9.625, "keyed", "s/3648s02.dat (cross bore faces)", X)]
        if part == "3713.dat":
            return [Bore(np.zeros(3), Z, 10, "keyed", "bush.dat (axis local Z)", X)]
        result = []
        rim = part in ("15038.dat", "56908.dat")
        faces = []
        for p, matrix, path in self.lib.references(part, BORE_PRIMITIVES.__contains__):
            primitive = path[-1]
            if (part == "t1190c01.dat" and "s/t1190s01.dat" not in path and "991.dat" not in path
                    or part == "t1116c01.dat" and "s/t1119s01.dat" not in path
                    or part == "22169.dat" and "47157.dat" not in path and path[-1] != "connhol3.dat"
                    or rim and primitive != "axlehole.dat"):
                continue
            if part in STUD_PARTS and part not in ("3700.dat", "3701.dat", "3702.dat", "3894.dat", "39789.dat"):
                continue
            if part == "39789.dat" and primitive != "axl3hol8.dat":
                continue
            v = matrix[:, 1]
            norm = np.linalg.norm(v)
            if norm == 0:
                continue
            axis = v / norm
            if primitive == "peghole.dat":
                faces.append((p, axis, "/".join(path)))
                continue
            if primitive.startswith("conn"):
                center, length, mode = p, 20.0, "round"
            elif primitive == "bush0.dat":
                center, length, mode = p, 20.0, "keyed"
                axis = matrix[:, 2] / np.linalg.norm(matrix[:, 2])
            elif norm >= 4:
                center, length, mode = p + v / 2, norm, "keyed"
            else:
                continue
            clock = matrix[:, 0] if mode == "keyed" else None
            result.append(Bore(center, axis, length / 2, mode, "/".join(path), clock))
        for (p, u, path), (q, v, _) in combinations(faces, 2):
            distance = np.linalg.norm(q - p)
            if aligned(p, u, q, v) and 15 <= distance <= 21 and np.dot(u, v) < -.99:
                result.append(Bore((p + q) / 2, u, distance / 2, "round", path))
        return result

    def check_axles_and_pins(self):
        source = [(p, bore.in_world(p)) for p in self.parts.values() for bore in self.bores(p.part)]
        for part in self.parts.values():
            if part.part not in PEG_PARTS | SHAFT_PARTS:
                continue
            span = self.lib.bounds(part.part)[1][0]
            axis = part.r[:, 0]
            matches, seats = [], []
            for other, bore in source:
                if part.name == other.name or (part.part in PEG_PARTS and bore.mode != "round"):
                    continue
                shared = axial_overlap(part.p, axis, span, bore)
                if shared < 1:
                    continue
                offset = float((bore.center - part.p) @ axis)
                seats.append((offset - bore.half_length, offset + bore.half_length))
                matches.append({"part": other.name, "mode": bore.mode, "engagement_ldu": round(shared, 4),
                                "axis_point_ldu": clean(bore.center), "geometry": bore.source,
                                "on_positive_side": bool((bore.center - part.p) @ axis > 0)})
                if part.part in SHAFT_PARTS and bore.clock is not None:
                    clock = bore.clock / np.linalg.norm(bore.clock)
                    on_cross = max(abs(clock @ part.r[:, 1]), abs(clock @ part.r[:, 2]))
                    error = float(np.rad2deg(np.arccos(np.clip(on_cross, -1, 1))))
                    matches[-1]["cross_phase_error_deg"] = round(error, 6)
                    self.verify(error < .1, f"{part.name} to {other.name}: incompatible cross phase")
                self.pair(part.name, other.name)
            if part.part in PEG_PARTS:
                expected = 3 if part.part == "42924.dat" else 2
                if "stop post" in part.name or part.name == "moving stop pin":
                    expected = 1
                seats.sort()
                contiguous = all(abs(a[1] - b[0]) < TOLERANCE for a, b in zip(seats, seats[1:]))
                self.verify(len(matches) == expected and contiguous
                            and all(m["engagement_ldu"] >= 19 for m in matches),
                            f"{part.name}: expected {expected} full and contiguous pin seats")
            else:
                self.verify(len(matches) >= 2 and sum(m["mode"] == "keyed" for m in matches) >= 1,
                            f"{part.name}: expected at least two engagements including a keyed bore")
            self.records.append({"part": part.name, "part_id": part.part, "axis": clean(axis),
                                 "start_ldu": clean(part.p - span * axis),
                                 "end_ldu": clean(part.p + span * axis), "matches": matches})
        return self.records

    @lru_cache(maxsize=None)
    def studs(self, part):
        primitives = {"stud.dat", "stud2.dat", "stud2a.dat", "stud2s.dat"}
        points = self.lib.references(part, primitives.__contains__)
        return np.asarray([p for p, r, _ in points if np.isclose(p[1], 0) and r[1, 1] > .5])

    def stud_mates(self):
        by_name = {p.name: p for p in self.parts.values() if p.part in STUD_PARTS}
        joins = []
        for bottom, top in combinations(by_name.values(), 2):
            if bottom.p[1] < top.p[1]:
                top, bottom = bottom, top
            if abs(bottom.p[1] - top.p[1] - self.lib.bounds(top.part)[1][1]) > TOLERANCE:
                continue
            lower_studs = self.studs(bottom.part)
            if not lower_studs.size:
                continue
            upper_studs = self.studs(top.part)
            if not upper_studs.size and top.part == "15535.dat":
                upper_studs = np.array([[x, 0, z] for x in (-10, 10) for z in (-10, 10)])
            if not upper_studs.size and top.part == "7212p01.dat":
                positions = (-50, -30, -10, 10, 30, 50)
                upper_studs = np.array([[x, 0, z] for x in positions for z in positions
                                        if x * x + z * z <= 55 * 55])
            if not upper_studs.size and top.part == "6636.dat":
                upper_studs = np.array([[x, 0, 0] for x in (-50, -30, -10, 10, 30, 50)])
            if not upper_studs.size:
                continue
            lower = (lower_studs @ bottom.r.T + bottom.p)[:, (0, 2)]
            upper = (upper_studs @ top.r.T + top.p)[:, (0, 2)]
            count = int(np.any(np.all(np.abs(lower[:, None] - upper) < TOLERANCE, axis=2), axis=1).sum())
            if count:
                self.pair(bottom.name, top.name)
                joins.append({"lower": bottom.name, "upper": top.name, "studs": count})
        return joins

    def wheel_mates(self):
        for prefix, rim, tire, z_offset in (
            ("drive-left", "rim", "tyre", -3), ("drive-right", "rim", "tyre", -3),
            ("left", "front rim", "front tyre", 0), ("right", "front rim", "front tyre", 0),
        ):
            a, b = self.parts[f"{prefix} {rim}"], self.parts[f"{prefix} {tire}"]
            self.verify(np.allclose(a.r, b.r) and np.allclose(b.p - a.p, z_offset * a.r[:, 2]),
                        f"{prefix}: coaxial matching stock rim and tyre")
            self.pair(a.name, b.name)
        # Retainers contact the rim hub's end face, and running collars contact the knuckle
        # thrust faces. Their positions are checked from the same transformed bore intervals.
        for prefix, wheel_axis, shaft, stack in (
            ("drive-left", X, "wheel axle", ("wheel spacer half", "rim", "wheel hubcap spacer")),
            ("drive-right", X, "wheel axle", ("wheel spacer half", "rim", "wheel hubcap spacer")),
            ("left", X, "front spindle", ("spindle inner collar", "knuckle", "spindle spacer inboard",
                                          "spindle spacer outboard", "front rim", "front hubcap spacer")),
            ("right", X, "front spindle", ("spindle inner collar", "knuckle", "spindle spacer inboard",
                                           "spindle spacer outboard", "front rim", "front hubcap spacer")),
        ):
            shaft_part = self.parts[f"{prefix} {shaft}"]
            elements = []
            for name in stack:
                part = self.parts[f"{prefix} {name}"]
                bores = [bore.in_world(part) for bore in self.bores(part.part)]
                matching = [b for b in bores if aligned(shaft_part.p, wheel_axis, b.center, b.axis)]
                if len(matching) != 1:
                    self.failures.append(f"{part.name}: missing coaxial thrust bore")
                    continue
                bore = matching[0]
                elements.append((part.name, float(bore.center @ X), bore.half_length))
            for a, b in zip(elements, elements[1:]):
                gap = abs(a[1] - b[1]) - a[2] - b[2]
                self.verify(abs(gap) < TOLERANCE, f"{a[0]} and {b[0]}: thrust gap {gap:g} LDU")
                self.pair(a[0], b[0])

    def hubcap_mates(self):
        for prefix, kind, seat in (
            ("drive-left", "rear", 8), ("drive-right", "rear", 8),
            ("left", "front", 16), ("right", "front", 16),
        ):
            adapter = self.parts[f"{prefix} {kind} hubcap adapter"]
            cap = self.parts[f"{prefix} stock {kind} hubcap (plain CAD geometry)"]
            spacer_label = "wheel hubcap spacer" if kind == "rear" else "front hubcap spacer"
            spacer = self.parts[f"{prefix} {spacer_label}"]
            self.verify(np.allclose(cap.r, adapter.r) and np.allclose(cap.p + seat * cap.r[:, 1], adapter.p),
                        f"{cap.name}: stock stud attachment")
            side = np.sign(adapter.p[0])
            adapter_base = adapter.p + self.lib.bounds(adapter.part)[1][1] * adapter.r[:, 1]
            _, spacer_end = interval(spacer, side * X, self.lib.bounds(spacer.part))
            self.verify(abs(side * adapter_base[0] - spacer_end) < TOLERANCE,
                        f"{adapter.name}: wheel hub thrust face")
            self.pair(adapter.name, cap.name)
            self.pair(adapter.name, spacer.name)

    @lru_cache(maxsize=None)
    def bvh(self, part):
        faces, _ = self.lib.mesh(part)
        vertices, ids = np.unique(np.round(faces.reshape(-1, 3), 6), axis=0, return_inverse=True)
        triangles = ids.reshape(-1, 3)
        mesh = fcl.BVHModel()
        mesh.beginModel(len(vertices), len(triangles))
        mesh.addSubModel(vertices, triangles)
        mesh.endModel()
        return mesh

    def object(self, part):
        return fcl.CollisionObject(self.bvh(part.part), fcl.Transform(part.r, part.p))

    def moving_part(self, part, axis, theta):
        return type(part)(part.name, part.part, part.color, part.p,
                          rotation(axis, theta) @ part.r, part.motion)

    def check_mount_faces(self):
        results = []
        for prefix, side in (("drive-left", -1), ("drive-right", 1)):
            motor = self.parts[f"{prefix} motor"]
            triangles = self.lib.mesh(motor.part)[0] @ motor.r.T + motor.p
            for y in (-40, 40):
                rail = self.parts[f"{prefix} motor rail {y}"]
                x0, x1 = interval(rail, X, self.lib.bounds(rail.part))
                near_face = x0 if side > 0 else -x1
                limits = [(i, *interval(rail, axis, self.lib.bounds(rail.part)))
                          for i, axis in ((1, Y), (2, Z))]
                mask = np.ones(len(triangles), dtype=bool)
                for axis, low, high in limits:
                    mask &= ((triangles[:, :, axis].max(axis=1) >= low)
                             & (triangles[:, :, axis].min(axis=1) <= high))
                exterior = list(triangles[mask])
                for axis, low, high in limits:
                    exterior = [polygon for triangle in exterior
                                if (polygon := clip_to_slab(triangle, axis, low, high))]
                furthest = max(float(np.max(side * np.asarray(face)[:, 0])) for face in exterior)
                intrusion = furthest - near_face
                self.verify(intrusion <= TOLERANCE, f"{rail.name}: housing intrudes {intrusion:g} LDU")
                if intrusion <= TOLERANCE:
                    self.pair(motor.name, rail.name)
                results.append({"motor": motor.name, "rail": rail.name,
                                "maximum_intrusion_ldu": round(intrusion, 6),
                                "method": "clip housing triangles to rail Y and Z slabs"})
        return results

    def gears(self):
        report = []
        parts = self.parts
        teeth = self.kart.spur_teeth
        pitch = self.kart.gear_pitch_radius_per_tooth
        for prefix in ("drive-left", "drive-right"):
            a, b = (parts[f"{prefix} {label}"] for label in ("8 tooth pinion", "24 tooth gear"))
            separation = float(np.linalg.norm(a.p - b.p))
            self.verify(abs(separation - sum(teeth) * pitch) < TOLERANCE, f"{prefix}: gear pitch distance")
            self.verify(abs((a.p - b.p) @ X) < TOLERANCE, f"{prefix}: axial gear alignment")
            for shaft_name in ("input axle", "wheel axle"):
                record = next(r for r in self.records if r["part"] == f"{prefix} {shaft_name}")
                supports = [m for m in record["matches"] if m["mode"] == "round"
                            and "bearing tower" in m["part"]]
                self.verify(len(supports) == 2 and all(m["engagement_ldu"] >= 19 for m in supports),
                            f"{record['part']}: both tower bearings must fully engage")
            failures = []
            for angle in np.linspace(0, 360 / teeth[0], 181):
                pinion = self.moving_part(a, X, angle)
                driven = self.moving_part(b, X, -angle * teeth[0] / teeth[1])
                if fcl.collide(self.object(pinion), self.object(driven),
                               fcl.CollisionRequest(), fcl.CollisionResult()):
                    failures.append(float(angle))
            self.verify(not failures, f"{prefix}: spur tooth sweep intersections at {failures}")
            self.pair(a.name, b.name)
            report.append({"drive": prefix, "center_distance_ldu": separation, "gear_ratio": 3,
                           "sample_count_per_tooth_period": 181, "collision_angles_deg": failures})
        return report

    def crosses(self, a, b, colliders):
        request = fcl.CollisionRequest(num_max_contacts=800, enable_contact=True)
        result = fcl.CollisionResult()
        if not fcl.collide(colliders[a.name], colliders[b.name], request, result):
            return False
        indices = np.array([(contact.b1, contact.b2) for contact in result.contacts])
        if not len(indices):
            return False
        ta = self.lib.mesh(a.part)[0][indices[:, 0]] @ a.r.T + a.p
        tb = self.lib.mesh(b.part)[0][indices[:, 1]] @ b.r.T + b.p

        def straddle(u, v):
            normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            length = np.linalg.norm(normal, axis=1)
            offset = np.einsum("ijk,ik->ij", u - v[:, :1], normal)
            margin = TOLERANCE * length
            return (offset.min(axis=1) < -margin) & (offset.max(axis=1) > margin)

        return bool(np.any(straddle(ta, tb) & straddle(tb, ta)))

    def collision_pairs(self, angle, moving_only=False):
        objects = self.kart.flat(angle)
        colliders = {p.name: self.object(p) for p in objects}
        bounds = {}
        for p in objects:
            vertices = self.lib.mesh(p.part)[0].reshape(-1, 3) @ p.r.T + p.p
            bounds[p.name] = (vertices.min(axis=0), vertices.max(axis=0))
        failures = []
        for a, b in combinations(objects, 2):
            if moving_only and not (a.motion or b.motion):
                continue
            pair = frozenset((a.name, b.name))
            if pair in self.mates or self.stop_pair(a, b):
                continue
            a_min, a_max = bounds[a.name]
            b_min, b_max = bounds[b.name]
            if np.any(np.minimum(a_max, b_max) - np.maximum(a_min, b_min) <= TOLERANCE):
                continue
            if self.crosses(a, b, colliders):
                failures.append(sorted(pair))
        return failures

    @staticmethod
    def stop_pair(a, b):
        a, b = sorted((a.name, b.name))
        return a == "moving stop pin" and b.startswith("stop post")

    def stop_contact(self, angle):
        moving, *fixed = [p for name in ["moving stop pin", "stop post -20", "stop post 20"]
                          for p in self.kart.flat(angle) if p.name == name]
        return any(fcl.collide(self.object(moving), self.object(post),
                               fcl.CollisionRequest(), fcl.CollisionResult()) for post in fixed)

    def steering(self, step):
        stops = []
        for side in (-1, 1):
            free, touching = 0, 45
            if not self.stop_contact(side * touching):
                self.failures.append(f"steering direction {side}: no hard stop found")
                continue
            for _ in range(12):
                middle = (free + touching) / 2
                if self.stop_contact(side * middle):
                    touching = middle
                else:
                    free = middle
            stops.append(side * touching)
        if len(stops) != 2:
            return {"stops_deg": stops, "collisions": []}
        left, right = stops
        margin = min(-left, right) - self.kart.steer_limit
        self.verify(margin >= 3, "steering command limit must have at least three degrees to each stop")
        sample_angles = np.linspace(left, right, int(np.ceil((right - left) / step)) + 1)
        candidates = {}
        error = 0
        for angle in sample_angles:
            parts = {p.name: p for p in self.kart.flat(angle)}
            tie = parts["continuous tie bar"]
            for x in (-self.kart.front_pivot_x, 0, self.kart.front_pivot_x):
                pin = parts[f"tie bar pin {x}"].p
                error = max(error, np.linalg.norm((tie.p + x * X)[[0, 2]] - pin[[0, 2]]))
            for a, b in self.collision_pairs(angle, moving_only=True):
                candidates.setdefault((a, b), []).append(round(float(angle), 4))
        self.verify(error < TOLERANCE, "steering tie bar closure")
        return {"stops_deg": [round(x, 4) for x in stops], "command_limit_deg": self.kart.steer_limit,
                "minimum_margin_deg": round(margin, 4), "maximum_closure_error_ldu": float(error),
                "sample_count": len(sample_angles), "maximum_sample_step_deg": step,
                "collisions": [{"parts": list(names), "angles_deg": angles}
                               for names, angles in candidates.items()]}
