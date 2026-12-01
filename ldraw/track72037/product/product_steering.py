"""One bounded front-axle study using alternate holes on the existing keyed arm."""
from dataclasses import replace
import math

import numpy as np

from axle import TrackAxle
from geometry import X, Y, Z, rotation
from steering import DirectLink, equivalent_angle, sweep_row, bisect_angle
from steering_validation import AxleCheck, report
from commands import command_maps


class Attachment(DirectLink):
    def __init__(self, inbound, rear):
        self.arm_inboard_ldu = inbound
        self.arm_rearward_ldu = rear


def alternate(library, inboard, rear, keyed):
    kart = TrackAxle(library)
    kart.link = Attachment(inboard,rear)
    thickness = "32316.dat" if inboard == 0 else "32523.dat"
    centre = 140 if inboard == 0 else 100
    z_offset = (40-rear)*Z
    for side, sign in (("left",-1),("right",1)):
        positions = {
            f"tie extension {side}":(centre,thickness),
            f"tie splice {side} 120":(centre-20,None),
            f"tie splice {side} 140":(centre,None),
        }
        for index,p in enumerate(kart.sections["tie-link"]):
            if p.name in positions:
                x,part = positions[p.name]
                kart.sections["tie-link"][index] = replace(
                    p,p=(p.p-p.p[0]*X)+sign*x*X+z_offset,part=part or p.part)
        for index,p in enumerate(kart.sections["wheel-ends"]):
            if p.name == f"tie pivot {side}":
                kart.sections["wheel-ends"][index] = replace(
                    p,p=np.array([sign*(180-inboard),-90.,-rear]),
                    part="3749.dat" if keyed else p.part,
                    r=rotation(X,180) if keyed else p.r)
    parts = kart.sections["tie-link"]
    kart.sections["tie-link"] = [replace(p,p=p.p+z_offset) if p.name=="tie backbone" else p for p in parts]
    return kart


def probe_envelope(kart, keyed):
    check = AxleCheck(kart)
    check.connections()
    retention = check.wheel_and_pivot_seats()
    engagement = []
    if keyed:
        for side in ("left","right"):
            peg = check.parts[f"tie pivot {side}"]
            seats = []
            for p in check.parts.values():
                if p.name not in (f"tie extension {side}",f"{side} keyed arm -75",f"{side} keyed arm -85"):
                    continue
                suitable = [b.in_world(p) for b in check.bores(p.part) if
                            b.mode==("round" if p.name.startswith("tie") else "keyed")]
                q = next((b for b in suitable if np.linalg.norm((b.center-peg.p)[[0,2]])<.02
                          and abs(b.axis@Y)>.999),None)
                if q is None:
                    check.failures.append(f"{peg.name}: no compatible seat in {p.name}")
                    continue
                lo = peg.p[1]-20 if q.mode=="round" else peg.p[1]
                hi = lo+20
                seat_lo,seat_hi = q.center[1]-q.half_length,q.center[1]+q.half_length
                length = min(hi,seat_hi)-max(lo,seat_lo)
                if length<2*q.half_length-.02:
                    check.failures.append(f"{peg.name}: incomplete seating in {p.name}")
                    continue
                seats.append({"part":p.name,"bore":q.mode,"engagement_ldu":length})
                check.pair(peg.name,p.name)
            engagement.append({"pivot":peg.name,"seats":seats})
    first_conflicts = []
    closure = []
    geometry = []
    for sign in (-1,1):
        previous = 0.
        limit = None
        for magnitude in np.arange(0.,85.01,.5):
            angle = sign*magnitude
            try:
                motion = kart.link.motion(angle)
                equiv = equivalent_angle(motion.left_deg,motion.right_deg)
            except ValueError:
                limit=angle
                break
            if sign*(equiv-previous)<-.001 or max(abs(motion.left_deg),abs(motion.right_deg))>79:
                limit=angle
                break
            previous=equiv
        closure.append({"side":sign,"first_unusable_solver_sample_motor_deg":limit,
                        "last_equivalent_deg":previous})
        for magnitude in np.linspace(0,abs(limit) if limit else 66,134):
            angle=sign*float(magnitude)
            if limit is not None and abs(angle)>=abs(limit):
                break
            collision=check.collision_pairs(angle)
            if collision:
                first_conflicts.append({"side":sign,"motor_deg":angle,"intersections":collision,
                                        "equivalent_deg":equivalent_angle(kart.link.motion(angle).left_deg,
                                                                          kart.link.motion(angle).right_deg)})
                break
        for target in (25,30,35):
            if abs(previous)<target:
                continue
            bound=(-min(75,abs(limit)-.51 if limit else 75),0) if sign<0 else (0,min(75,abs(limit)-.51 if limit else 75))
            actual = bisect_angle(kart.link,sign*target,bound)
            row = sweep_row(kart.link,actual,224.)
            row["target_equivalent_deg"] = sign*target
            row["solver_margin_motor_deg"] = abs(limit-actual) if limit is not None else None
            if first_conflicts and first_conflicts[-1]["side"]==sign:
                row["clearance_margin_motor_deg"] = abs(first_conflicts[-1]["motor_deg"])-abs(actual)
            geometry.append(row)
    return {"standalone_only":True,"physical_backlash_tested":False,
            "retained_kingpin_and_wheel_stack":retention,"connection_failures":check.failures,
            "adapter_seats":engagement,"motion_probes":geometry,"first_solid_crossings":first_conflicts,
            "solver":closure}


def study(library):
    axle = TrackAxle(library)
    data = report(axle)
    transfer = command_maps(axle.link,data["hard_stop_motor_deg"],224.)
    base = {"name":"V4 Milestone C","selection":"retained","analysis":transfer,
            "structure":"Paired 10 LDU arms and one frictionless pin supported by 40 LDU in total."}
    alternatives = []
    for name,inboard,rear,keyed,note in (
        ("Parallel tie using keyed elbow",0,40,True,
         "Axle pin joins two keyed arms and rotates in one 20 LDU beam seat. Reduced Ackermann produces greater tyre scrub in a turn."),
        ("Short parallel tie using intermediate round hole",0,20,False,
         "Two thin arm seats retain the original round pivot. The short crank reduces output moment arm."),
        ("Inboard keyed end",40,40,True,
         "Axle pin joins two keyed arms and rotates in one 20 LDU beam seat. Greater inward offset moves the linkage nearer toggle."),
    ):
        candidate = alternate(library,inboard,rear,keyed)
        alternatives.append((name,candidate,{"name":name,"arm_inboard_ldu":inboard,
                 "arm_rearward_ldu":rear,"tie_seat_span_ldu":candidate.link.tie_length_ldu,
                 "structure":note,"analysis":probe_envelope(candidate,keyed)}))
    return base,alternatives
