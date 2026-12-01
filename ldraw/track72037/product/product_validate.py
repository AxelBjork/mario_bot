"""Measure fit of the complete donor figure and body candidates against the live axle."""
from collections import Counter, defaultdict, deque
from dataclasses import replace
from itertools import combinations
import math

import fcl
import numpy as np

from geometry import X, Y, Z
from product_model import MARIO_BASE, MARIO_MODULES
from revision_validation import REQUEST
from validate import Bore
from validation import VehicleCheck
from v3_validate import PoseBox, envelope_intersections

MATING_STOCK = {"e6523150.dat":"6957.dat","e6523152.dat":"87079.dat","e6523153.dat":"87079.dat"}


class ProductCheck(VehicleCheck):
    def bores(self,part):
        if part=="6541.dat":
            faces=[p for p,_,_ in self.lib.references(part,lambda n:n=="peghole.dat")]
            a,b=faces
            axis=b-a
            return [Bore((a+b)/2,axis/np.linalg.norm(axis),np.linalg.norm(axis)/2,
                         "round","6541 paired peghole faces")]
        return super().bores(part)

    def studs(self,part):
        if part in ("4032a.dat","3941.dat"):
            points=self.lib.references(part,lambda n:n=="stud10.dat")
            return np.array([p for p,r,_ in points if np.isclose(p[1],0) and r[1,1]>.5])
        return super().studs(part)


class RollingBody:
    """Expose the mechanically checked chassis, exterior and cockpit."""
    def __init__(self,kart):
        self.kart = kart
        self.sections = {k:v for k,v in kart.sections.items() if k not in MARIO_MODULES}

    def flat(self,angle=0):
        names = {p.name for tag in MARIO_MODULES for p in self.kart.sections[tag]}
        return [p for p in self.kart.flat(angle) if p.name not in names]

    def __getattr__(self,name):
        return getattr(self.kart,name)


def figure_parts(kart):
    return [p for section in MARIO_MODULES for p in kart.sections[section]]


def shape_bounds(library,p):
    points = library.mesh(p.part)[0].reshape(-1,3) @ p.r.T + p.p
    return points.min(0),points.max(0)


def bounding(cad, parts):
    rows = []
    for p in parts:
        if p.part in MATING_STOCK:
            p = replace(p,part=MATING_STOCK[p.part])
        lo,hi = shape_bounds(cad.lib,p)
        rows.append((p,lo,hi,cad.object(p)))
    return rows


def crossings(cad, first, second, intentional=()):
    if not first or not second:
        return []
    lo = np.array([b[1] for b in second])
    hi = np.array([b[2] for b in second])
    result = []
    for part,lower,upper,obj in first:
        for index in np.flatnonzero(np.all(np.minimum(hi,upper)-np.maximum(lo,lower)>.035,axis=1)):
            other,_,_,other_obj = second[index]
            if frozenset((part.name,other.name)) in intentional:
                continue
            if fcl.collide(obj,other_obj,REQUEST,fcl.CollisionResult()):
                result.append((part.name,other.name))
    return sorted(set(result))



def internal_figure_contacts(kart):
    """Report source-mesh contacts requiring joint-specific review."""
    cad = ProductCheck(RollingBody(kart))
    solids=bounding(cad,figure_parts(kart))
    hi=np.array([p[2] for p in solids])
    lo=np.array([p[1] for p in solids])
    counts=Counter()
    unresolved=[]
    groups={p.name:s for s in MARIO_MODULES for p in kart.sections[s]}
    for i,(piece,lower,upper,obj) in enumerate(solids):
        indices=np.flatnonzero(np.all(np.minimum(hi[i+1:],upper)-np.maximum(lo[i+1:],lower)>.08,axis=1))+i+1
        for j in indices:
            other,_,_,shape=solids[j]
            if not fcl.collide(obj,shape,REQUEST,fcl.CollisionResult()):
                continue
            label=" / ".join(sorted((groups[piece.name],groups[other.name])))
            counts[label]+=1
            if len(unresolved)<1200:
                unresolved.append({"parts":[piece.name,other.name],"assembly_pair":label})
    return {"basis":"Raw triangulated surfaces. Measured counts include normal LEGO clutch joints and source placement errors. "
                     "The exact internal mate audit is pending. No crossing pairs were treated as resolved by this screen.",
            "pair_counts":dict(counts),"pairs_recorded":unresolved,
            "reported_all_pairs":sum(counts.values())==len(unresolved)}

def map_classes(vehicle, check):
    graph = defaultdict(set)
    for a,b in map(tuple,check.mates):
        graph[a].add(b)
        graph[b].add(a)
    for name in ("left-pod","right-pod","rear-engine","hood","cockpit","motor-fairing"):
        nodes = {p.name for p in vehicle.sections[name]}
        reached = {p.name for p in vehicle.sections["technic-chassis"]}
        todo = deque(reached)
        while todo:
            for n in graph[todo.popleft()]-reached:
                reached.add(n)
                todo.append(n)
        yield name, sorted(nodes-reached)


def get_check(kart):
    vehicle = RollingBody(kart)
    check = ProductCheck(vehicle)
    check.connections()
    stud_mates = check.stud_mates()
    bracket = check.parts["Fascia downward bracket"]
    plate = check.parts["Steering fascia red panel"]
    studs = [(bracket.p+bracket.r@p) for p,r,_ in check.lib.references(
        bracket.part,lambda n:n in ("stud.dat","stud2.dat")) if abs((bracket.r@r[:,1])@Z)>.999]
    local = [(p-plate.p)@plate.r for p in studs]
    lattice = np.array([(x,z) for x in range(-70,71,20) for z in range(-30,31,20)])
    side_studs = sum(abs(p[1]-8)<.01 and np.min(np.linalg.norm(lattice-p[[0,2]],axis=1))<.01
                    for p in local)
    check.verify(side_studs==4,"fairing side bracket meshes with four panel stud seats")
    if side_studs==4:
        check.pair(bracket.name,plate.name)
        stud_mates.append({"lower":bracket.name,"upper":plate.name,"studs":int(side_studs)})
    cap=check.parts["Open back fairing cap"]
    upper_lattice=bracket.p+check.studs(bracket.part)@bracket.r.T+8*Y
    lower_lattice=cap.p+check.studs(cap.part)@cap.r.T
    contacts=sum(np.min(np.linalg.norm(lower_lattice-p,axis=1))<.02 for p in upper_lattice)
    check.verify(contacts==2,"fairing flange seats on two top studs")
    if contacts==2:
        check.pair(cap.name,bracket.name)
        stud_mates.append({"lower":cap.name,"upper":bracket.name,"studs":int(contacts)})
    # Report every measured stud plane, including removables and their saddles.
    return vehicle,check,stud_mates


def release_sweep(kart, steering, wire, *, samples=29):
    vehicle, check, studs = get_check(kart)
    static = [p for p in vehicle.flat() if not p.motion]
    positions = [0., *steering["operating_motor_deg"],
                 *np.linspace(steering["hard_stop_motor_deg"][0]+.03,
                              steering["hard_stop_motor_deg"][1]-.03,samples)]
    mechanical = Counter()
    moving_vs_figure = Counter()
    figure = bounding(check,figure_parts(kart))
    for angle in sorted(set(positions)):
        mechanical.update(tuple(p) for p in check.collision_pairs(float(angle)))
        moving = bounding(check,[p for p in vehicle.flat(float(angle)) if p.motion])
        moving_vs_figure.update(crossings(check,figure,moving))
    base = next(p for p in figure_parts(kart) if p.name==MARIO_BASE)
    deck = check.parts["removable 6x4 seat deck"]
    clutch = check.clutch_count(deck,base)
    seat_pair = {frozenset((base.name,deck.name))} if clutch else set()
    fixed_vs_figure = crossings(check,figure,bounding(check,static),seat_pair)
    wire_result = wire_checks(check, vehicle, figure_parts(kart), wire, positions)
    removal = extraction_paths(check,vehicle,figure_parts(kart),seat_pair)
    # This gate includes the reinspection of imported stock transforms and
    # every decorated variant. Physical sign-off remains independent.
    from revision_validation import gear_report
    from vehicle_layout import nominal_clearance

    gears=gear_report(check,6.)
    grouped={"rear_drive":vehicle.sections["drive-left"]+vehicle.sections["drive-right"],
             "front_axle":vehicle.sections["front-steering"],"all_other": [p for s,parts in kart.sections.items()
                                                 if s not in ("drive-left","drive-right","front-steering") for p in parts]}
    ground=nominal_clearance(kart.lib,grouped)
    ground["basis"]="Nominal tyre tangent interpolation across the complete modeled product shell and rolling chassis."

    return {
        "build_ready":False,"physical_assembly_validated":False,"physical_driving_validated":False,
        "parts_modeled":len(kart.flat()),"explicit_figure_placements":len(figure),
        "figure_cad_review_complete":False,"stock_internal_pose_audit_complete":False,
        "digital_release_passed":False,"tested_steering_poses":len(set(positions)),
        "ground_clearance":ground,"gear_rotation":gears,
        "mechanical_and_body_intersections":[{"parts":p,"samples":n} for p,n in sorted(mechanical.items())],
        "figure_intersections_fixed":fixed_vs_figure,
        "figure_intersections_in_motion":[{"parts":p,"samples":n} for p,n in sorted(moving_vs_figure.items())],
        "figure_seat": {"registered_studs":clutch,"intentional_pairs":[sorted(p) for p in seat_pair],
                        "retention_strength_measured":False},
        "conventional_stud_mates":studs,"pin_and_axle_connection_checks":check.records,
        "unconnected_body_parts":dict(map_classes(vehicle,check)),
        "connection_findings":check.failures,"wiring":wire_result,"assembly_removal":removal,
        "limits":"Mesh intersections flag surface crossings. Imported internal stock joints and articulation require a separate interface audit. Structural strength and installed cable tolerance require bench verification.",
    }


def wire_checks(check,vehicle,figure,wire,angles):
    contacts = {}
    from revision_envelopes import Envelope
    from wiring import cable_boxes

    boxes = [b for route in wire["routes"] for b in
             cable_boxes(route["waypoints_ldu"],route["name"])]
    for item in wire["envelopes"]:
        if "plug" in item["name"].lower():
            boxes.append(Envelope(item["name"],np.array(item["min_ldu"]),np.array(item["max_ldu"]),
                                  "Milestone C connector envelope"))
    removable_names = {p.name for p in figure}
    removable_names.update(vehicle.movable_service_parts)
    for row in wire["service_access"]:
        service=Envelope(row["name"],np.array(row["min_ldu"]),np.array(row["max_ldu"]),row["basis"])
        state=envelope_intersections(check,[service],vehicle.flat()+figure)[service.name]-{"BuWizz hub"}
        contacts[row["name"]]={"as_assembled":sorted(state),
                               "after_removable_deck_figure_grille_and_column":sorted(state-removable_names)}
    additional = [p for s in ("hood","left-pod","right-pod","rear-engine","cockpit","motor-fairing") for p in vehicle.sections[s]]
    route_hits = envelope_intersections(check,boxes,additional+figure)
    return {"unchanged_motor_and_hub_mounts":True,"route_lengths":wire["routes"],
            "additional_body_and_figure_crossings":{n:sorted(h) for n,h in route_hits.items() if h},
            "access":contacts,"physical_bends_length_and_strain_relief_tested":False}


def extraction_paths(check,vehicle,figure,seat_pair):
    report=[]
    for group in ("figure","hood","left-pod","right-pod","rear-engine","cockpit","motor-fairing"):
        # Detach the raised decorative column and rear deck before lifting Mario.
        moving = figure if group=="figure" else vehicle.sections[group]
        labels = {p.name for p in moving}
        fixed = [p for p in vehicle.flat() if p.name not in labels]
        if group in ("left-pod","right-pod"):
            # Release the two exhaust supports and the removable seat first.
            fixed=[p for p in fixed if p.name not in vehicle.movable_service_parts and not p.name.startswith("exhaust ")]
        if group=="figure":
            fixed = [p for p in fixed if p.name not in
                     {q.name for sect in ("cockpit","rear-engine") for q in vehicle.sections[sect]}]
        else:
            # Mario and the loosely gripped decorative column are removed first.
            fixed = [p for p in fixed if p.name not in
                     {q.name for q in vehicle.sections["cockpit"] if group!="cockpit"}]
        solids=bounding(check,fixed)
        interferences=Counter()
        coaxial={frozenset((p.name,"88013 motor")) for p in moving if p.name.startswith("Fairing motor pin")
                 and frozenset((p.name,"88013 motor")) in check.mates}
        for dist in (0.,8.,20.,40.,70.,100.,140.,200.):
            relocated=[replace(p,p=p.p-dist*Y) for p in moving]
            interferences.update(crossings(check,bounding(check,relocated),solids,
                                           (seat_pair|check.mates) if dist==0 else coaxial))
        report.append({"module":group,"path":"vertical lift","tested_lift_ldu":[0,8,20,40,70,100,140,200],
                       "crossings":[{"parts":k,"samples":n} for k,n in sorted(interferences.items())]})
    return report
