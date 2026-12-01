"""Provisional mass properties for the components present in a packaging layout."""

import numpy as np

from validate import clean

# Same prior assumptions used by the frozen V3.1 mass screen.
PRIOR_MASSES_G = {
    "t1190c01.dat": (92, 75, 105), "t1116c01.dat": (90, 75, 110),
    "22169.dat": (56, 45, 68), "44771.dat": (29, 22, 38),
    "41897.dat": (15, 10, 23), "15038.dat": (21, 17, 28), "56908.dat": (13, 9, 18),
}


def screening_mass(lib, groups):
    entries = []
    for group, parts in groups.items():
        for p in parts:
            if group == "figure_sample" and p.part != "3032.dat":
                continue
            low, high = lib.bounds(p.part)
            dimensions = (high - low)*.0004
            center = p.p + p.r @ ((low+high)/2)
            proxy_g = max(.16, np.prod(dimensions) * 1e6 * 1.04 * .26)
            weights = PRIOR_MASSES_G.get(p.part, (proxy_g, .55*proxy_g, 1.6*proxy_g))
            entries.append((group, center*.0004, weights, dimensions, p.r))
    base = groups["figure_sample"][0].p
    entries.append(("figure_sample", (base + [0,-144,24])*.0004,
                    (620,440,800), np.array([.15,.18,.12]), np.eye(3)))
    hub = groups["controller"][0].p
    entries.append(("controller", (hub + [0,-35,0])*.0004,
                    (18,11,30), np.array([.08,.02,.08]), np.eye(3)))

    def aggregate(set_mass):
        positions = np.array([p for _,p,_,_,_ in entries])
        masses = np.array([m[set_mass] for _,_,m,_,_ in entries]) * .001
        return float(sum(masses)), np.average(positions, weights=masses, axis=0)

    kg, cg = aggregate(0)
    front = next(p for p in groups["front_axle"] if p.name == "right original tyre")
    rear = next(p for p in groups["rear_drive"] if p.name == "drive-right tyre")
    front_z, rear_z = front.p[2]*.0004, rear.p[2]*.0004
    front_half, rear_half = front.p[0]*.0004, rear.p[0]*.0004
    f = (cg[2]-rear_z)/(front_z-rear_z)
    half = front_half*f + rear_half*(1-f)
    # This is a static reference using equal normalized lateral deflection
    # at both axles. Four actual wheel loads need a compliance model or scales.
    right = (1 + cg[0]/half)/2
    g = 9.81
    wheel_loads = np.outer([f, 1-f], [1-right,right]) * kg * g
    fr = lib.bounds(front.part)[1][1]*.0004
    rr = lib.bounds(rear.part)[1][1]*.0004
    support_y = (front.p[1]*.0004 + fr)*f + (rear.p[1]*.0004 + rr)*(1-f)
    height = support_y - cg[1]
    inertia = np.zeros((3,3))
    for _,center,masses,dimensions,r in entries:
        d = center-cg
        diag = np.sum(dimensions**2)-dimensions**2
        inertia += masses[0]*.001*(r @ np.diag(diag/12) @ r.T +
                                   (d@d)*np.eye(3)-np.outer(d,d))
    low_mass, low_center = aggregate(1)
    high_mass, high_center = aggregate(2)
    return {
        "scope": "Partial hardware layout. Main chassis, unmodeled mounting hardware and exterior excluded.",
        "model": "V3.1 prior mass bounds, 26% ABS envelope fill, partial figure replaced by estimated full Mario mass.",
        "estimated_mass_kg": kg,
        "estimated_assembly_masses_kg": {section: sum(m[0]*.001 for label,_,m,_,_ in entries if label == section)
                                         for section in groups},
        "estimated_cg_mm": clean(cg*1000), "estimated_cg_height_mm": float(height*1000),
        "estimated_rear_static_fraction": float(1-f),
        "static_axle_loads_n_front_rear": clean(wheel_loads.sum(axis=1)),
        "static_side_loads_n_left_right": clean(wheel_loads.sum(axis=0)),
        "four_load_model_n": {"front_left": wheel_loads[0,0], "front_right": wheel_loads[0,1],
                              "rear_left": wheel_loads[1,0], "rear_right": wheel_loads[1,1]},
        "estimated_inertia_kg_m2": {"yaw": inertia[1,1], "pitch": inertia[0,0], "roll": inertia[2,2]},
        "estimated_lateral_tip_threshold_g": float((half-abs(cg[0]))/height),
        "mass_bound_scenarios": [
            {"scenario": "all assumed low", "mass_kg": low_mass, "cg_mm": clean(low_center*1000)},
            {"scenario": "all assumed high", "mass_kg": high_mass, "cg_mm": clean(high_center*1000)},
        ],
        "measured": False,
    }
