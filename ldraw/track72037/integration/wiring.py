"""Geometry-based plug, routing and service-access checks."""
from itertools import combinations
from types import SimpleNamespace
import math

import fcl
import numpy as np

from geometry import Y, Z
from revision_envelopes import cables_and_service, source_geometry
from revision_validation import REQUEST
from v3_validate import PoseBox, box_object, clearance_zones, envelope_intersections
from validate import clean

PU_PORT = 0


def cable_boxes(points, label):
    width, thickness = 16.0, 7.0
    boxes = []
    for i, (a,b) in enumerate(zip(points,points[1:]),1):
        a,b = np.asarray(a),np.asarray(b)
        spine = b-a
        length = np.linalg.norm(spine)
        direction = spine/length
        width_axis = np.cross(Y,direction)
        if np.linalg.norm(width_axis) < .20:
            width_axis = np.cross(Z,direction)
        width_axis /= np.linalg.norm(width_axis)
        frame = np.column_stack((width_axis,np.cross(direction,width_axis),direction))
        size = np.array([width,thickness,length+2])
        center = (a+b)/2
        half = np.abs(frame)@size/2
        boxes.append(PoseBox(f"{label} segment {i}",center-half,center+half,
                             "Oriented flat-lead envelope. Includes section allowance.",
                             center,frame,size))
    return boxes


def rounded_waypoints(points, radius_mm):
    """Fillet the centreline at waypoints while retaining connector tangents."""
    radius = radius_mm/.4
    line = np.asarray(points,dtype=float)
    directions = np.diff(line,axis=0)
    lengths = np.linalg.norm(directions,axis=1)
    directions /= lengths[:,None]
    trims = np.zeros(len(line))
    arcs = []
    for i,(incoming,outgoing) in enumerate(zip(directions,directions[1:]),1):
        turn = math.acos(np.clip(incoming@outgoing,-1,1))
        if turn<1e-6:
            continue
        trims[i] = radius * math.tan(turn/2)
        start = line[i] - trims[i]*incoming
        end = line[i] + trims[i]*outgoing
        inward = (outgoing-incoming)/np.linalg.norm(outgoing-incoming)
        center = line[i] + inward*radius/math.cos(turn/2)
        a,b = start-center,end-center
        cross = (b-a*math.cos(turn))/math.sin(turn)
        arcs.extend(center+a*math.cos(theta)+cross*math.sin(theta)
                    for theta in np.linspace(0,turn,5))
    if np.any(trims[:-1]+trims[1:]>=lengths):
        raise ValueError(f"{radius_mm:g} mm lead fillets overlap on this route")
    return [line[0],*arcs,line[-1]]


def routing(check, command_motor):
    kart = check.kart
    hub = check.parts["BuWizz hub"]
    motor = check.parts["88013 motor"]
    service = SimpleNamespace(lib=kart.lib,parts={**check.parts,"Powered Up steering motor":motor})
    envelope, access, _ = cables_and_service(service, pu_index=PU_PORT)
    plugs = [e for e in envelope if "plug" in e.name.lower()]
    # The published file references the molded terminations. Distances from
    # their origins to the flexible jacket remain a physical check.
    left = source_geometry(service, check.parts["drive-left motor"], "s/58124s03.dat")[0]
    right = source_geometry(service, check.parts["drive-right motor"], "s/58124s03.dat")[0]
    local,_,trace = next(kart.lib.references("22169c01.dat",lambda name:name=="u9218c01.dat"))
    pu = motor.p+motor.r@local
    pu_tip = (plugs[2].minimum+plugs[2].maximum)/2
    pu_tip[1] = plugs[2].minimum[1]+8
    routes = {
        "left PF lead": [left,(-35,0,158),(-48,-24,172),(-55,-35,211),
                         (-31,-32,220),(10,-31,220)],
        "right PF lead": [right,(45,0,157),(60,-4,158),(73,-22,169),(77,-36,208),(65,-36,260),
                          (45,-34,292),(10,-31,300)],
        "steering PU lead": [pu,(-180,-320,460),(-176,-240,385),(-82,-44,303),
                             (-16,-46,172),pu_tip],
    }
    bend_radius_mm = 4.
    smoothed = {name:rounded_waypoints(points,bend_radius_mm) for name,points in routes.items()}
    by_route = {name:cable_boxes(points,name) for name,points in smoothed.items()}
    solids = list(check.parts.values())
    wiring = plugs + sum(by_route.values(),[])
    contacts = envelope_intersections(check,wiring,solids)
    for position in np.linspace(*command_motor,13):
        for name,hits in envelope_intersections(check,wiring,[p for p in kart.flat(position) if p.motion]).items():
            contacts[name].update(hits)
    for p in plugs:
        contacts[p.name].discard(hub.name)
    own_motors = ("drive-left motor","drive-right motor",motor.name)
    for group, owner in zip(by_route.values(),own_motors):
        contacts[group[0].name].discard(owner)
    pairs = []
    intended = []
    # Lead/jacket overlap is safe only when it represents its own continuous
    # cable or molded connector. Preserve contacts against other connectors.
    owner = {section.name:name for name,boxes in by_route.items() for section in boxes}
    allowed = {p.name:set(b.name for b in boxes[-2:]) for p,boxes in zip(plugs,by_route.values())}
    figure = clearance_zones(kart)
    figure_names = {p.name for p in figure}
    for a,b in combinations(wiring+figure,2):
        if a.name in figure_names and b.name in figure_names:
            continue
        if not np.all(np.minimum(a.maximum,b.maximum)-np.maximum(a.minimum,b.minimum)>.02):
            continue
        if not fcl.collide(box_object(a),box_object(b),REQUEST,fcl.CollisionResult()):
            continue
        pair = [a.name,b.name]
        if (a.name in owner and owner.get(a.name)==owner.get(b.name)) or b.name in allowed.get(a.name,()):
            intended.append(pair)
        else:
            pairs.append(pair)
    repair = {p.name for name in ("stock-mario-interface","mario-lower-body") for p in kart.sections[name]}
    repair.update(kart.movable_service_parts)
    repair.update(p.name for p in kart.sections["body-panels"] if p.name.startswith("exhaust "))
    service_hits = envelope_intersections(check,access,solids)
    access_rows = [{**b.encode(),"installed_obstructions":sorted(service_hits[b.name]-{hub.name}),
                    "after_lifting_mario_seat_and_exhaust_deck": sorted(service_hits[b.name]-repair-{hub.name})}
                   for b in access]
    route_rows = []
    for name,points in smoothed.items():
        lengths = [np.linalg.norm(np.subtract(b,a)) for a,b in zip(points,points[1:])]
        length_mm = float(sum(lengths))*.4
        nominal = 250. if name=="steering PU lead" else None
        route_rows.append({"name":name,"waypoints_ldu":[clean(p) for p in points],
                           "nominal_centerline_length_mm":length_mm,
                           "minimum_nominal_centerline_bend_mm":bend_radius_mm,
                           "nominal_lead_length_from_library_mm":nominal,
                           "nominal_lead_length_reference":"u9218c01.dat" if nominal else None,
                           "length_margin_before_physical_fit_mm":nominal-length_mm if nominal else None,
                           "usable_physical_length_mm":None,"installed_bend_radius_mm":None})
    return {"selected_pu_socket_zero_based":PU_PORT,"servo_exit_feature":list(trace),
            "routes":route_rows,"envelopes":[e.encode() for e in wiring],
            "solid_overlaps":{name:sorted(items) for name,items in contacts.items() if items},
            "unexpected_envelope_overlaps":pairs,"intentional_envelope_overlaps":intended,
            "service_access":access_rows,"physical_routing_and_retention_validated":False}
