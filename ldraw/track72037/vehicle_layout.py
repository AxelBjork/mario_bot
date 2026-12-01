"""Screen component layouts downstream of the standalone axle check."""
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations
from types import SimpleNamespace
import math

import numpy as np

from geometry import X, Y, Z, axes, rotation
from mass_screen import screening_mass
from revision_envelopes import cables_and_service
from v31 import PrototypeKart
from v3_mario import FIGURE_SECTION
from v3_validate import clearance_zones, envelope_intersections
from validate import Inspection, clean


def translated(parts, offset):
    return [replace(p, p=p.p + offset) for p in parts]


def mesh_points(library, parts):
    return np.concatenate([(library.mesh(p.part)[0] @ p.r.T + p.p).reshape(-1, 3) for p in parts])


def fits(check, groups):
    aabbs = {}
    objects = {}
    for parts in groups.values():
        for p in parts:
            points = mesh_points(check.lib, [p])
            aabbs[p.name] = (points.min(0), points.max(0))
            objects[p.name] = check.object(p)
    hits = []
    for sa, sb in combinations(groups, 2):
        for a in groups[sa]:
            amin, amax = aabbs[a.name]
            for b in groups[sb]:
                bmin, bmax = aabbs[b.name]
                if np.all(np.minimum(amax, bmax) - np.maximum(amin, bmin) > .02) and check.crosses(a,b,objects):
                    hits.append((sa, sb, a.name, b.name))
    return hits


def travel_envelope(library, parts, rear_axle_z, signed_radius):
    xy = mesh_points(library, parts)[:, [0, 2]]*.4 - [signed_radius, rear_axle_z*.4]
    radial = np.linalg.norm(xy, axis=1)
    return {"inside_vertex_radius_mm": float(radial.min()),
            "outer_swept_radius_mm": float(radial.max()),
            "outer_swept_diameter_mm": float(2*radial.max())}


def fit_turn_centre(front_parts, steering, rear_z):
    wheel_names = ("left original tyre", "right original tyre")
    positions = [next(p.p for p in front_parts if p.name == name) for name in wheel_names]
    theta = np.radians([steering.left_deg, steering.right_deg])
    longitudinal = np.array([p[2]-rear_z for p in positions])
    lateral = np.array([p[0] for p in positions])
    sines = np.sin(theta)
    # Fit the rotation centre on the rear axle, minimizing the sum of
    # squared wheel-direction dot products with the two radial vectors.
    radius = float(sines @ (lateral*sines + longitudinal*np.cos(theta)) / (sines@sines))
    separate = lateral + longitudinal / np.tan(theta)
    return radius, clean(separate*.4)


def nominal_clearance(lib, groups):
    tyres = [next(p for p in groups[group] if p.name == name) for group, name in (
        ("rear_drive", "drive-right tyre"), ("front_axle", "right original tyre"))]
    rear, front = tyres
    r_rear, r_front = (float(lib.bounds(p.part)[1][1]) for p in tyres)
    slope = (front.p[1]+r_front-rear.p[1]-r_rear)/(front.p[2]-rear.p[2])
    norm = math.sqrt(1+slope**2)
    candidates = []
    for parts in groups.values():
        for p in parts:
            if p.name.endswith((" tyre", " rim")):
                continue
            vertices = mesh_points(lib, [p])
            ground_y = rear.p[1]+r_rear+slope*(vertices[:,2]-rear.p[2])
            candidates.append((float(min(ground_y-vertices[:,1]))*.4/norm, p.name))
    margin, part = min(candidates)
    return {"minimum_mm": margin, "limiting_modeled_part": part,
            "basis": "Nominal tyre tangent interpolation. Production chassis and bodywork absent."}


def layouts(axle, validation):
    frozen = PrototypeKart(axle.lib)
    check = object.__new__(Inspection)
    check.lib = axle.lib
    rear = frozen.sections["drive-left"] + frozen.sections["drive-right"]
    figure = frozen.sections["stock-mario-interface"] + frozen.sections[FIGURE_SECTION]
    stock_hub = next(p for p in frozen.sections["hub-and-seat"] if p.part == "t1116c01.dat")
    nose = frozen.sections["retained-bodywork"]
    cases = []
    previews = {}
    for wheelbase in (208, 216, 224):
        dz = frozen.rear_z + wheelbase/.4 - 20
        front_shift = frozen.front_y*Y + dz*Z
        nose_shift = (dz-frozen.front_pivot_z)*Z
        for variant in ("stock-controller", "rearward-controller", "horizontal-motor-packaging",
                        "lower-rear-seat", "lower-rear-seat-and-port", "lower-seat-low-controller"):
            hub = stock_hub
            low_controller = variant == "lower-seat-low-controller"
            seated_lower = variant in ("lower-rear-seat", "lower-rear-seat-and-port",
                                       "lower-seat-low-controller")
            reverse_hub = variant in ("rearward-controller", "lower-rear-seat-and-port")
            seat_offset = 8*Y-60*Z if seated_lower else 0*Z
            posed_figure = translated(figure, seat_offset)
            datum = SimpleNamespace(sections={"stock-mario-interface": posed_figure[:1]})
            zones = clearance_zones(datum)
            fixed = translated(axle.flat(), front_shift)
            if reverse_hub:
                hub = replace(hub, p=hub.p-40*Z, r=rotation(Y, 180)@hub.r)
            if low_controller:
                hub = replace(hub, p=hub.p+20*Y)
            if variant == "horizontal-motor-packaging":
                # A fore/aft motor case with a transverse extension would
                # need a bevel drive. There is deliberately no mocked gear.
                mount = {p.name for p in axle.sections["motor-mount"]}
                fixed = [p for p in fixed if p.name not in mount]
                original = next(p for p in axle.sections["motor-mount"] if p.part == "22169.dat")
                fixed.append(replace(original, p=front_shift + [-120,-20,-40], r=axes(X, -Y, -Z)))
            steady = {"rear_drive": rear, "front_axle": fixed, "controller": [hub],
                      "figure_sample": posed_figure, "short_donor_nose": translated(nose, nose_shift)}
            motor = next(p for p in fixed if p.part == "22169.dat")
            service_check = SimpleNamespace(lib=check.lib, parts={
                "BuWizz hub": replace(hub, r=stock_hub.r), "Powered Up steering motor": motor})
            def at_layout(box):
                if not reverse_hub:
                    return box
                def flip_box(box):
                    a = hub.p + hub.r @ (box.minimum - hub.p)
                    b = hub.p + hub.r @ (box.maximum - hub.p)
                    return replace(box, minimum=np.minimum(a, b), maximum=np.maximum(a, b))
                return flip_box(box)
            bare = rear + fixed + steady["short_donor_nose"]
            pu_port = 2
            best = None
            for port in (range(4) if seated_lower else (2,)):
                all_boxes, candidate_access, _ = cables_and_service(service_check, pu_index=port)
                candidate_plugs = [at_layout(b) for b in all_boxes if "plug" in b.name.lower()]
                candidate_hits = envelope_intersections(check, candidate_plugs, bare + posed_figure)
                score = sum(len(parts) for parts in candidate_hits.values())
                if best is None or score < best:
                    best = score
                    pu_port, plugs = port, candidate_plugs
                    access = [at_layout(b) for b in candidate_access]
                    plug_hits = candidate_hits
            plug_access_hits = {**plug_hits, **envelope_intersections(check, access, bare + posed_figure)}
            service_bare_hits = envelope_intersections(check, access, bare)
            counts = Counter()
            solid = set()
            envelope = defaultdict(set)
            radii = []
            lo, hi = validation["command_motor_deg"]
            steering_angles = [lo, 0.0, hi]
            pitch_sensitivity = []
            if wheelbase == 224 and low_controller:
                steering_angles = sorted({*steering_angles, *np.linspace(lo, hi, 23)})
                for pitch in (8, 24):
                    pitch_hits = defaultdict(set)
                    for motor_position in (lo, 0.0, hi):
                        sample = translated(axle.flat(motor_position), front_shift) + [hub]
                        for label, parts in envelope_intersections(check, clearance_zones(datum, pitch),
                                                                   sample).items():
                            pitch_hits[label].update(parts)
                    pitch_sensitivity.append({"assumed_leg_pitch": pitch, "steering_poses": 3,
                                              "hits": {label: sorted(parts) for label,parts in pitch_hits.items()
                                                       if parts}})
            for angle in steering_angles:
                pose = dict(steady)
                posed = translated(axle.flat(angle), front_shift)
                if variant == "horizontal-motor-packaging":
                    posed = [p for p in posed if p.name not in mount] + [fixed[-1]]
                pose["front_axle"] = posed
                intersections = fits(check, pose)
                solid.update(intersections)
                counts.update((a,b) for a,b,_,_ in intersections)
                hit_zones = envelope_intersections(check, zones, pose["front_axle"] + [hub])
                for name, parts in hit_zones.items():
                    envelope[name].update(parts)
                if angle in (lo, hi):
                    radius, separate = fit_turn_centre(posed, axle.link.motion(angle), frozen.rear_z)
                    result = travel_envelope(axle.lib, rear + posed + pose["short_donor_nose"],
                                             frozen.rear_z, radius*.4)
                    result["fitted_rear_axle_turn_centre_mm"] = radius*.4
                    result["independent_left_and_right_turn_centres_mm"] = separate
                    radii.append(result)
            previews[f"{wheelbase}-{variant}"] = sum(steady.values(), [])
            cases.append({"wheelbase_mm": wheelbase, "variant": variant,
                          "controller_origin_ldu": clean(hub.p),
                          "figure_seat_translation_ldu": clean(seat_offset),
                          "modeled_pu_port_index_zero_based": pu_port,
                          "radius_at_30deg_mm": wheelbase/math.tan(math.radians(30)),
                          "swept_hardware_envelopes": radii,
                          "steering_pose_count": len(steering_angles),
                          "sampled_distinct_intersections": sorted(solid),
                          "solid_intersection_counts_by_group": [
                              {"groups": list(key), "occurrences": num} for key,num in sorted(counts.items())],
                          "figure_envelope_overlaps": {name: sorted(p) for name,p in envelope.items() if p},
                          "figure_envelope_pitch_sensitivity": pitch_sensitivity,
                          "neutral_plug_and_service_envelopes": [b.encode() for b in plugs + access],
                          "neutral_plug_and_service_overlaps": {
                              name: sorted(parts) for name,parts in plug_access_hits.items() if parts},
                          "neutral_service_overlaps_with_mario_removed": {
                              name: sorted(parts) for name,parts in service_bare_hits.items() if parts},
                          "mass_properties": screening_mass(axle.lib, steady),
                          "nominal_static_clearance": nominal_clearance(axle.lib, steady),
                          "requires_mounts_and_cable_reroute": True,
                          "status": "packaging screen only"})
    return {
        "scope": "Three wheelbases and six component layouts. No chassis, exact lower-body fit, "
                 "lead routing or complete exterior asserted.",
        "figure_source": "Frozen V3.1 instruction-derived sample plus lateral and seated pose envelopes.",
        "bodywork_source": "Frozen short removable donor nose. Full original hood, pods and exhausts pending.",
            "cases": cases,
    }, previews
