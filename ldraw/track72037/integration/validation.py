"""Complete placement-level checks for the integrated vehicle."""
from collections import Counter, defaultdict, deque
from itertools import combinations

import numpy as np

from geometry import X, Y
from steering_validation import AxleCheck, insertion_checks
from validate import clean, TOLERANCE

from v3_validate import DonorInspection


class VehicleCheck(AxleCheck):
    shaft_parts = AxleCheck.shaft_parts | {"3708.dat"}

    # Same stud and clutch geometry as the V3 inventory-backed chassis.
    clutch_count = DonorInspection.clutch_count

    def connections(self):
        super().connections()
        for side in ("drive-left", "drive-right"):
            label = lambda part: f"{side} {part}"
            self.pair(label("rim"), label("tyre"))
            self.pair(label("rear hubcap adapter"), label("stock rear hubcap (plain CAD geometry)"))
            self.pair(label("pinion"), label("driven gear"))  # independently sampled tooth mesh
        features = [(p, b.in_world(p)) for p in self.parts.values()
                    for b in self.bores(p.part) if b.mode == "round"]
        self.check_mount_faces()
        for p in self.parts.values():
            if p.part == "15100.dat":
                axis = p.r@X
                seats = [q.name for q,b in features if q.name != p.name and
                         np.linalg.norm(b.center-(p.p+20*axis))<TOLERANCE and abs(b.axis@axis)>.999]
                self.verify(len(seats) == 1, f"{p.name}: integrated perpendicular pin has a round seat")
                for name in seats:
                    self.pair(p.name,name)
                self.records.append({"part":p.name,"id":p.part,"axis":clean(axis),
                                     "matches":[{"part":name,"mode":"round","engagement_ldu":20} for name in seats]})
                continue
            if p.part not in ("89678.dat", "4274.dat"):
                continue
            anchor = p.p + 10*Y
            seats = [q.name for q,b in features
                     if np.linalg.norm(b.center-anchor)<TOLERANCE and abs(b.axis@Y)>.999]
            self.verify(len(seats) == 1, f"{p.name}: registered half-pin round bore")
            for item in seats:
                self.pair(p.name, item)
            studs = []
            for part in self.parts.values():
                if part.part in self.shaft_parts or abs(part.p[1]-p.p[1]) > 25:
                    continue
                bottom_points = self.studs(part.part)
                if not bottom_points.size:
                    continue
                plane = part.p[1] + self.lib.bounds(part.part)[1][1]
                if not np.isclose(plane, p.p[1], atol=.02):
                    continue
                socket = (bottom_points@part.r.T+part.p)[:,[0,2]]
                if np.any(np.linalg.norm(socket-p.p[[0,2]],axis=1)<.02):
                    studs.append(part.name)
                    self.pair(part.name,p.name)
            self.verify(len(studs) == 1, f"{p.name}: registered stud and clutch seat")
            self.records.append({"part":p.name,"id":p.part,"axis":clean(Y),
                                 "matches":[{"part":name,"mode":"round","engagement_ldu":20} for name in seats] +
                                           [{"part":name,"mode":"stud","engagement_ldu":4} for name in studs]})
        return self.records

    def stud_mates(self):
        result = []
        eligible = set(self.kart.sections) - {"front-frame", "front-steering", "technic-chassis",
                                             "drive-left", "drive-right"}
        candidates = [p for section in eligible for p in self.kart.sections[section]
                      if np.allclose(p.r@Y,Y)]
        for a,b in combinations(candidates, 2):
            lower, upper = sorted((a,b), key=lambda p:p.p[1], reverse=True)
            count = self.clutch_count(lower,upper)
            if count:
                self.pair(lower.name, upper.name)
                result.append({"lower":lower.name,"upper":upper.name,"studs":count})
        return sorted(result, key=lambda x:(x["lower"],x["upper"]))


def paths(check, fixed_only=False):
    graph = defaultdict(set)
    for a,b in map(tuple, check.mates):
        if fixed_only and (check.parts[a].motion or check.parts[b].motion):
            continue
        graph[a].add(b)
        graph[b].add(a)
    links = []
    for side, sign in (("left",-1),("right",1)):
        start = f"drive-{side} bearing rail 160"
        frontier = deque([start])
        via = {start:None}
        while frontier:
            current = frontier.popleft()
            for node in sorted(graph[current]-via.keys()):
                via[node] = current
                frontier.append(node)
        for end in (f"{side} end bearing 20", "BuWizz hub",
                    "removable 6x4 seat deck", "Mario bottom plate (stock step 419)"):
            chain = []
            if end in via:
                node = end
                while node is not None:
                    chain.append(node)
                    node = via[node]
            links.append({"from":start,"to":end,"connection_path":chain[::-1]})
    return links


def full_report(kart, axle_report, commands):
    from revision_validation import axial_insertions, gear_report
    from v3_mario import CORE_STEPS
    from v3_validate import clearance_zones, envelope_intersections
    from vehicle_layout import fit_turn_centre, nominal_clearance, travel_envelope
    from wiring import routing

    check = VehicleCheck(kart)
    check.connections()
    stud_seats = check.stud_mates()
    front = check.wheel_and_pivot_seats()
    paths_to_load = paths(check, fixed_only=True)
    gears = gear_report(check, 6)
    aft_paths = []
    for side, sign in (("left", -1), ("right", 1)):
        prefix = f"drive-{side}"
        wheel_end = [f"{prefix} {t}" for t in
                     ("wheel cap thrust collar","rim","tyre","stock rear hubcap (plain CAD geometry)",
                      "rear hubcap adapter","input outer collar")]
        for shaft, reach in (("input axle",130),("wheel axle",210)):
            aft_paths.extend(axial_insertions(check,f"{prefix} {shaft}",sign*X,reach,
                                              wheel_end,("preload shafts before wheels and caps",),[]))
    front_paths = insertion_checks(check)
    assembly_paths = []
    for side, sign in (("left",-1),("right",1)):
        prefix = f"drive-{side}"
        last_parts = ("bearing rail 200","input outer collar","outer bearing T","outer bearing round pin",
                      "outer bearing brace lower pin","outer bearing vertical spacer","rear hubcap adapter",
                      "rim","wheel cap thrust collar","wheel outer collar")
        closed_after_gear = [f"{prefix} {name}" for name in last_parts]
        gear_axis_components = [f"{prefix} {name}" for name in ("pinion","driven gear","input axle","wheel axle")]
        for gear in ("pinion","driven gear"):
            assembly_paths.extend(axial_insertions(check,f"{prefix} {gear}",sign*X,120,
                                                  closed_after_gear,
                                                  ("fit gear before shafts, outboard bearing closure and wheels",),
                                                  gear_axis_components))
        for z in (400,440):
            assembly_paths.extend(axial_insertions(check,f"forward cross tie pin {sign}/{z}",Y,70,[],
                                                  ("pin the forward crossmember before the exterior modules",),[]))
    poses = sorted({0., *commands["nominal_30deg_motor_endpoints"], *commands["operating_motor_deg"],
                    *np.linspace(axle_report["hard_stop_motor_deg"][0]+.02,
                                 axle_report["hard_stop_motor_deg"][1]-.02,79)})
    collisions = Counter()
    for a in poses:
        collisions.update(tuple(pair) for pair in check.collision_pairs(float(a)))
    orientations = all(np.allclose(p.r.T@p.r,np.eye(3)) and np.isclose(np.linalg.det(p.r),1)
                       for p in kart.flat())
    cables = routing(check,commands["nominal_30deg_motor_endpoints"])
    stationary = [p for section,parts in kart.sections.items()
                  if section not in ("stock-mario-interface","mario-lower-body") for p in parts]
    # The conservative figure boxes end above the seat, so the reserved
    # bottom-plate clutch stays in the direct solid check.
    figure = []
    for pitch in (8,14,24):
        zones = clearance_zones(kart,pitch)
        hits = envelope_intersections(check,zones,stationary)
        for a in commands["nominal_30deg_motor_endpoints"]:
            for name,parts in envelope_intersections(check,zones,[p for p in kart.flat(a) if p.motion]).items():
                hits[name].update(parts)
        figure.append({"pitch_deg":pitch,"model_crossings":{n:sorted(h) for n,h in hits.items() if h}})
    radii = []
    for angle in commands["operating_motor_deg"]:
        pose = kart.flat(angle)
        centre, centres = fit_turn_centre(pose,kart.link.motion(angle),kart.rear_z)
        swept = travel_envelope(kart.lib,pose,kart.rear_z,.4*centre)
        radii.append({**swept,"motor_deg":angle,"fitted_radius_mm":abs(.4*centre),
                      "front_contact_radii_mm":centres,
                      "bodywork_included":True,"stock_mario_partial":True})
    groups = {"rear_drive":kart.sections["drive-left"]+kart.sections["drive-right"],
              "front_axle":kart.sections["front-steering"],"other":[p for name,parts in kart.sections.items()
                  if name not in ("drive-left","drive-right","front-steering") for p in parts]}
    ground = nominal_clearance(kart.lib,groups)
    ground["basis"] = "Nominal tyre tangent, all modeled chassis, mount and exterior geometry included."
    body_fixed = paths_to_all_body(check)
    statuses = {
        "part_rotations_valid":orientations,
        "full_modeled_solid_sweep_clear":not collisions,
        "numeric_connections_passed":not check.failures,
        "front_axle_coupon_passed":axle_report["steering_coupon_cad_acceptance"],
        "both_drivetrains_passed":all(not g["sweep_intersections"] and not g["tooth_intersection_samples"] for g in gears),
        "nominal_static_clearance_at_least_10_mm":ground["minimum_mm"]>=10,
        "fixed_load_paths_to_front_axle_seat_and_controller":all(p["connection_path"] for p in paths_to_load),
        "all_exterior_placements_connected":not body_fixed,
        "sampled_shaft_insertion_paths_passed":not any(row["preview_path_interferences"] for row in front_paths+aft_paths),
        "modeled_figure_envelopes_clear":not any(r["model_crossings"] for r in figure),
        "exact_original_lower_body_verified":False,
        "wire_envelopes_clear":not cables["solid_overlaps"] and not cables["unexpected_envelope_overlaps"],
        "connector_service_access_clear":not any(r["after_lifting_mario_seat_and_exhaust_deck"] for r in cables["service_access"]),
        "checked_gear_and_crossmember_insertion_paths_passed":not any(
            row["preview_path_interferences"] for row in assembly_paths),
    }
    return {"build_ready":False,"vehicle_cad_acceptance":all(statuses.values()),
            "procurement_finalized":False,"physical_assembly_validated":False,"physical_driving_validated":False,
            "checks":statuses,"ground_clearance":ground,"steering_pose_count":len(poses),
            "intersections":[{"parts":list(pair),"poses":n} for pair,n in sorted(collisions.items())],
            "connection_failures":check.failures,"load_paths":paths_to_load,"unconnected_exterior":body_fixed,
            "stud_connections":stud_seats,"pin_and_axle_connections":check.records,"front_wheels":front,
            "gearbox_checks":gears,"axle_insertion_paths":front_paths+aft_paths,
            "gear_and_crossmember_insertion_paths":assembly_paths,"swept_envelopes":radii,
            "physical_checks":{"lead_length_and_retention_confirmed":False},
            "mario":{"exact":False,"reserved_full_stock":795,"verified_context_steps":CORE_STEPS,
                     "figural_pose_assumed":True,"sampled_envelopes":figure},
            "wiring":cables}


def paths_to_all_body(check):
    graph = defaultdict(set)
    for a,b in map(tuple,check.mates):
        graph[a].add(b)
        graph[b].add(a)
    exterior = {p.name for name in ("retained-bodywork","body-panels") for p in check.kart.sections[name]}
    visited = {"longitudinal rail -1"}
    stack = list(visited)
    while stack:
        node = stack.pop()
        neighbors = graph[node]-visited
        visited.update(neighbors)
        stack.extend(neighbors)
    return sorted(exterior-visited)
