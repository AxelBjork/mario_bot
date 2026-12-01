"""Steering maps, reserves and bounded genuine-part spindle trials."""
from dataclasses import replace
import math

import numpy as np

from axle import TrackAxle
from geometry import X
from steering import bisect_angle, equivalent_angle, sweep_row
from steering_validation import AxleCheck


def command_maps(link, stops, wheelbase_mm):
    boundary = [bisect_angle(link, sign*30, stops) for sign in (-1,1)]
    guarded = [stops[0]+6, stops[1]-6]
    limits = []
    for angle in guarded:
        m = link.motion(angle)
        limits.append(equivalent_angle(m.left_deg,m.right_deg))
    command = min(30, math.floor(min(abs(v) for v in limits)))
    if command <= 0:
        raise ValueError("No centered steering range with the required stop reserve")
    operating = [bisect_angle(link, sign*command, stops) for sign in (-1,1)]
    commissioning = [bisect_angle(link, sign*15, stops) for sign in (-1,1)]
    rows = [sweep_row(link,a,wheelbase_mm) for a in sorted(set(np.linspace(*boundary, 257)) |
                                                          {*boundary,*operating,*commissioning,0.0})]
    for row in rows:
        if row["motor_deg"] == 0:
            row["equivalent_deg"] = row["left_deg"] = row["right_deg"] = 0.0
    motor, angle = ([r[key] for r in rows] for key in ("motor_deg","equivalent_deg"))
    if not np.all(np.diff(motor)>0) or not np.all(np.diff(angle)>0):
        raise ValueError("Steering transfer is not invertible")
    low, high = 28,35
    for _ in range(45):
        middle = (low+high)/2
        try:
            link.motion(middle)
            low = middle
        except ValueError:
            high = middle
    return {
        "interpolation": "piecewise linear, clamp at table limits; no direction reversal",
        "forward": {"input_motor_deg":motor,"output_equivalent_deg":angle},
        "inverse": {"input_equivalent_deg":angle,"output_motor_deg":motor},
        "hard_stop_motor_deg":list(stops),
        "nominal_30deg_motor_endpoints":boundary,
        "nominal_30deg_motor_reserve":[abs(s-a) for s,a in zip(stops,boundary)],
        "operating_equivalent_deg":[-command,command],
        "operating_motor_deg":operating,
        "operating_motor_reserve":[abs(s-a) for s,a in zip(stops,operating)],
        "commissioning_equivalent_deg":[-15,15],
        "commissioning_motor_deg":commissioning,
        "straight_ahead_motor_deg":0.0,
        "mechanical_stop_midpoint_motor_deg":sum(stops)/2,
        "positive_linkage_closure_limit_motor_deg":low,
        "points":rows,
        "calibration": {
            "documentation":"https://buwizz.com/USERGUIDE.pdf",
            "method":"Center Steer and position-input Power Curve. Use Light preset, low centering power, "
                     "and approximately six degrees of stop offset. Find true wheel neutral and actual "
                     "left and right endpoints with an angle gauge, then trim the curve centre and "
                     "endpoints independently. Begin at +/-15 equivalent.",
            "app_support_documented":True,
            "actual_version_and_bench_behavior_confirmed":False,
        }
    }


def lower_scrub_study(library, endpoints):
    shifted = {"original rim", "original tyre", "outer thrust collar",
               "hubcap adapter", "original yellow hubcap"}
    results = []
    for amount in (10,20):
        axle = TrackAxle(library)
        pieces = []
        for p in axle.sections["wheel-ends"]:
            side,label = p.name.split(" ",1)
            outward = (-1 if side=="left" else 1)*X
            if label in shifted:
                p = replace(p,p=p.p-amount*outward)
            elif label == "spindle":
                p = replace(p,part="3706.dat" if amount==20 else p.part,p=p.p-10*outward)
            elif label == "spindle inner spacer":
                if amount==20:
                    continue
                p = replace(p,part="32123b.dat",p=p.p-5*outward)
            pieces.append(p)
        axle.sections["wheel-ends"] = pieces
        check = AxleCheck(axle)
        check.connections()
        check.wheel_and_pivot_seats()
        cases = [{"motor_deg":float(a),"crossings":check.collision_pairs(float(a))}
                 for a in (endpoints[0],0,endpoints[1])]
        results.append({"inboard_shift_ldu":amount,"scrub_mm":(50-amount)*.4,
                        "inner_spacer":"32123b.dat" if amount==10 else None,
                        "spindle":"44294.dat" if amount==10 else "3706.dat",
                        "poses":cases,"connection_findings":check.failures,
                        "accepted":not check.failures and not any(i["crossings"] for i in cases)})
    return results
