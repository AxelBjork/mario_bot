"""Reconciled vehicle inventory and CAD-derived model inputs."""
from collections import Counter
import csv
import xml.etree.ElementTree as ET

import numpy as np

from export import PART_NUMBERS, write_csv
from mass_screen import screening_mass
from v3_inventory import Allocation, PALETTE

PART_NUMBERS.setdefault("4032a.dat",("4032",{"4032","4032a"}))


class VehicleAllocation(Allocation):
    def candidates(self, part, budget, recolor):
        cosmetic = part.name in self.cosmetics
        choices = super().candidates(part,budget,recolor and not cosmetic)
        if part.part == "32056.dat":
            for element, row in self.stock.items():
                color = row["lego_color"]
                if budget.get(element,0) and row["lego_design"] == "59605" and color in self.palette:
                    desired = PALETTE[part.color][0]
                    choices.append((color!=desired,-budget[element],element))
        return sorted(set(choices))

    def allocate(self, recolor):
        self.cosmetics = {p.name for p in self.kart.sections["body-panels"]
                          if p.name.startswith(("blue","red","white","exhaust yellow"))}
        super().allocate(recolor)
        for row in self.rows:
            if row["section"] != "body-panels":
                continue
            element = row["element_id"]
            if element:
                self.used[row["allocation"]][element] -= 1
                self.used["adapted_bodywork"][element] += 1
            row["allocation"] = "adapted_bodywork"
            if row["placement"] in self.cosmetics:
                row["cost_colour_id"] = PALETTE[self.palette[row["colour"]]][1]


def csv_rows(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def procurement(kart, out, baseline):
    allocation = VehicleAllocation(kart)
    metrics = allocation.export(out)
    extra = csv_rows(out/"additional-parts.csv")
    old = Counter()
    for r in csv_rows(baseline):
        old[r["bricklink_part"],r["colour_requirement"]] += int(r["quantity"])
    incremental = []
    for r in sorted(extra,key=lambda row:row["colour_requirement"]=="any"):
        requested = int(r["quantity"])
        p, color = r["bricklink_part"],r["colour_requirement"]
        keys = [(p,color)] if color!="any" else sorted(k for k in old if k[0]==p)
        reused = 0
        for key in keys:
            take = min(requested-reused,old[key])
            old[key] -= take
            reused += take
        if requested>reused:
            incremental.append({**r,"quantity":requested-reused,
                                "covered_by_v31_additional_parts":reused})
    if incremental:
        write_csv(out/"v31-upgrade-parts.csv",incremental)
    else:
        (out/"v31-upgrade-parts.csv").write_text(
            ",".join([*extra[0],"covered_by_v31_additional_parts"])+"\n",encoding="utf-8")

    wanted = [(r.findtext("ITEMID"),r.findtext("COLOR","any"),int(r.findtext("MINQTY")))
              for r in ET.parse(out/"bricklink-wanted.xml").getroot()]
    if sorted(wanted)!=sorted((r["bricklink_part"],r["colour_requirement"],int(r["quantity"])) for r in extra):
        raise ValueError("Procurement CSV diverges from BrickLink export")
    placed = Counter((r["ldraw_part"],r["colour"]) for r in allocation.rows)
    if placed!=Counter((p.part,PALETTE[p.color][0]) for p in kart.flat()):
        raise ValueError("Inventory diverges from the emitted vehicle placements")
    full = csv_rows(out/"model-bom.csv")
    if sum(int(r["quantity"]) for r in full if r["assembly"]=="mario")!=795:
        raise ValueError("Missing stock Mario components")
    if len(wanted)!=len({(p,c) for p,c,_ in wanted}) or sum(n for _,_,n in wanted)!=metrics["mechanical_lego_pieces"]:
        raise ValueError("Duplicate or unaccounted purchasing quantity")
    if metrics["electronics_units"]!=4 or any(p=="22169" for p,_,_ in wanted):
        raise ValueError("Unexpected electronics allocation")
    return {**metrics,"reconciled":True,"variant_review_complete":False,
            "incremental_mechanical_quantity":sum(row["quantity"] for row in incremental),
            "baseline_note":"V3.1 flexible-colour orders do not count toward V4 colour-locked requirements."}


def mass_and_physics(kart, validation, transfer):
    front = kart.sections["front-steering"]
    rear = kart.sections["drive-left"]+kart.sections["drive-right"]
    figure_sections = ("stock-mario-interface","mario-lower-body")
    excluded = {"front-steering","drive-left","drive-right",*figure_sections}
    groups = {name:[p for p in parts if p.name!="BuWizz hub"]
              for name,parts in kart.sections.items() if name not in excluded}
    groups.update(front_axle=front,rear_drive=rear,
                  figure_sample=[p for name in figure_sections for p in kart.sections[name]],
                  controller=[next(p for p in kart.flat() if p.name=="BuWizz hub")])
    result = screening_mass(kart.lib,groups)
    result["scope"] = ("All modeled panels, mounts, chassis, running gear and electronics. "
                       "Complete Mario and wiring use mass proxies. No scale measurements.")
    inv = transfer["inverse"]
    a = np.linspace(-30.,30.,21)
    m = np.interp(a,inv["input_equivalent_deg"],inv["output_motor_deg"])
    m[10] = 0.
    cg_rear = result["estimated_cg_mm"][2]*.001-kart.rear_z*.0004
    radius = lambda parts,name: kart.lib.bounds(next(p.part for p in parts if p.name==name))[1][1]*.0004
    cfg = {
        "vehicle":{"mass_kg":result["estimated_mass_kg"],"wheelbase_m":.224,
                   "front_track_m":.184,"rear_track_m":.208,
                   "front_wheel_radius_m":radius(front,"right original tyre"),
                   "rear_wheel_radius_m":radius(rear,"drive-right tyre"),
                   "cg_height_m":result["estimated_cg_height_mm"]*.001,
                   "cg_to_rear_m":cg_rear,"cg_to_front_m":.224-cg_rear,
                   "ground_clearance_m":validation["ground_clearance"]["minimum_mm"]*.001},
        "drive":{"gear_ratio":3,"gear_efficiency":.8},
        "steering":{"max_angle_rad":np.deg2rad(transfer["operating_equivalent_deg"][1]),
                    "mechanical_stop_rad":np.deg2rad(33.),"time_constant_s":.12,
                    "max_rate_rad_s":np.pi},
        "steering_transfer":{"motor_rad":np.deg2rad(m).tolist(),"equivalent_rad":np.deg2rad(a).tolist(),
                             "hard_stops_motor_rad":np.deg2rad(transfer["hard_stop_motor_deg"]).tolist()},
    }
    return result,cfg


def projected_hull(points):
    """Convex outline in chassis or world coordinates."""
    points = sorted(set(map(tuple,np.round(points,5))))
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def half(order):
        chain = []
        for point in order:
            while len(chain)>1 and cross(chain[-2],chain[-1],point)<=0:
                chain.pop()
            chain.append(point)
        return chain[:-1]
    return np.array(half(points)+half(reversed(points)))


def driving_envelopes(kart, sim, endpoints, mass):
    from vehicle_layout import mesh_points
    from v3_validate import clearance_zones

    def outline(model, poses):
        points = np.concatenate([mesh_points(kart.lib,pose)[:,[2,0]] for pose in poses])
        figure = []
        for zone in clearance_zones(model):
            lo,hi = zone.minimum,zone.maximum
            figure.extend((z,x) for z in (lo[2],hi[2]) for x in (lo[0],hi[0]))
        points = np.concatenate((points,np.array(figure)))
        return projected_hull((points-[model.rear_z,0.])*.0004)

    baseline = kart.baseline
    old = outline(baseline,[baseline.flat(angle) for angle in (-22.,0.,22.)])
    new = outline(kart,[kart.flat(angle) for angle in np.linspace(*endpoints,11)])
    report = {"scope":"Conservative convex plan-view hull from sampled CAD poses and Mario clearance zones. "
              "World envelope bounds cover samples, with gaps between sample times.",
              "local_outline_rear_midpoint_forward_and_right_m":{"v3_1":old.tolist(),"v4":new.tolist()},
              "runs":[]}
    def swept(hull,trace):
        locations = []
        for point in trace:
            t = point["yaw_rad"]
            cos,sin=np.cos(t),np.sin(t)
            locations.append(hull@np.array(((cos,sin),(-sin,cos)))+[point["x"],point["y"]])
        points = np.concatenate(locations)
        return {"bounds_min_m":points.min(0).tolist(),"bounds_max_m":points.max(0).tolist(),
                "convex_swept_boundary_m":projected_hull(points).tolist()}
    for run in sim["runs"]:
        is_baseline=run["name"]=="v3_1_shared"
        base = run["physics"]["vehicle"]
        forward_fraction = base["cg_to_rear_m"]/base["wheelbase_m"]
        effective_half_track = (base["front_track_m"]*forward_fraction +
                                base["rear_track_m"]*(1-forward_fraction))/2
        limit = (effective_half_track/base["cg_height_m"] if is_baseline
                 else mass["estimated_lateral_tip_threshold_g"])
        hull = old if is_baseline else new
        scenarios = [{"name":m["name"],**swept(hull,m["trace"]),
                      "estimated_static_rollover_margin_g":limit-m["peak_lateral_g"]} for m in run["maneuvers"]]
        scenarios.append({"name":"track_following",**swept(hull,run["track_following"]["trace"]),
                          "estimated_static_rollover_margin_g":limit-max(abs(p["lateral_g"]) for p in run["track_following"]["trace"])})
        report["runs"].append({"name":run["name"],"scenarios":scenarios})
    return report
