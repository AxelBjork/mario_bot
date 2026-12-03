"""Integrated design explicit PF/PU cable routing, plug envelopes, and service-access validation for Kart."""
from types import SimpleNamespace
import numpy as np
import fcl

from ldraw.cad.geometry import X, Y, Z, rotation
from ldraw.cad.envelopes import Envelope, box, cables_and_service, source_geometry
from ldraw.cad.chassis_checks import REQUEST
from ldraw.cad.prototype_checks import box_object
from ldraw.cad.cable_geometry import cable_boxes, rounded_waypoints
from ldraw.cad.footprint import mesh_points


PU_PORT_INDEX = 3  # Front-right BuWizz PU port at (+30.8, -22, 339) -> straight tunnel to horizontal 88013!


def _aabb(lib, p):
    pts = mesh_points(lib, [p])
    return pts.min(0), pts.max(0)


def _mesh_obj(lib, p):
    tris, _ = lib.mesh(p.part)
    pts = (tris.reshape(-1, 3) @ p.r.T) + p.p
    m = fcl.BVHModel()
    m.beginModel(len(tris), len(pts))
    m.addSubModel(pts, np.arange(len(pts)).reshape(-1, 3))
    m.endModel()
    return fcl.CollisionObject(m)


def compute_wiring(kart, steer_angles=(-25.0, 0.0, 25.0)):
    """Build explicit PF/PU cable routes, plug envelopes, and service access zones and validate via FCL."""
    flat0 = kart.flat(0.0, include_mario=True, include_body=True)
    parts_by_name = {p.name: p for p in flat0}
    hub = parts_by_name["BuWizz hub"]
    motor = parts_by_name["88013 centerline steering motor"]
    service = SimpleNamespace(
        lib=kart.lib,
        parts={**parts_by_name, "Powered Up steering motor": motor},
    )
    envelopes, base_service, _ = cables_and_service(service, pu_index=PU_PORT_INDEX)
    plugs = [e for e in envelopes if "plug" in e.name.lower()]

    # Exact molded cable exit origins on drive motors & 88013
    left_exit = source_geometry(service, parts_by_name["drive-left motor"], "s/58124s03.dat")[0]
    right_exit = source_geometry(service, parts_by_name["drive-right motor"], "s/58124s03.dat")[0]
    pu_local, _, _ = next(kart.lib.references("22169c01.dat", lambda n: n == "u9218c01.dat"))
    pu_exit = motor.p + motor.r @ pu_local
    pu_plug = plugs[2]
    pu_tip = (pu_plug.minimum + pu_plug.maximum) / 2.0
    pu_tip[1] = pu_plug.minimum[1] + 8.0

    # Clean, short, strain-relieved cable corridors with >= 4 mm bend radius (10 LDU):
    # - Left PF lead: drive-left motor exit -> tunnel left clip (-50,-30,180) -> BuWizz PF port 0 (10,-31,220)
    # - Right PF lead: drive-right motor exit -> tunnel right clip (70,-30,200) -> BuWizz PF port 1 (10,-31,300)
    # - Steering PU lead: forward 88013 rear/front exit -> right underside channel (x=+50, y=-10)
    #   past crossbar & front clip (30,-30,400) -> BuWizz front-right PU port 3 (+30.8,-22,339)
    raw_routes = {
        "left PF lead": [
            left_exit,
            (-42.0, -4.0, 158.0),
            (-52.0, -24.0, 174.0),
            (-52.0, -34.0, 214.0),
            (-24.0, -33.0, 220.0),
            (10.0, -31.0, 220.0),
        ],
        "right PF lead": [
            right_exit,
            (52.0, -4.0, 158.0),
            (60.0, -22.0, 174.0),
            (60.0, -34.0, 220.0),
            (60.0, -34.0, 286.0),
            (40.0, -32.0, 300.0),
            (10.0, -31.0, 300.0),
        ],
        "steering PU lead": [
            pu_exit,
            (0.0, -12.0, 565.0),
            (0.0, 0.0, 540.0),
            (22.0, 0.0, 460.0),
            (22.0, 16.0, 430.0),
            (22.0, 16.0, 368.0),
            (66.0, 16.0, 368.0),
            (66.0, -34.0, 355.0),
            (31.0, -36.0, 344.0),
            pu_tip,
        ],
    }

    bend_radius_mm = 4.0
    smoothed = {name: rounded_waypoints(pts, bend_radius_mm) for name, pts in raw_routes.items()}
    route_boxes = {name: cable_boxes(pts, name) for name, pts in smoothed.items()}

    # Service access zones:
    # 1. Power button external actuator thumb-pad approach (left side, Mario stays seated!)
    # 2. USB-C vertical plug insertion & grip (accessible by lifting ONE module: mario-and-seat-deck)
    # 3. BuWizz direct button fingertip (also accessible if seat deck is lifted)
    # 4. Steering 88013 inspection (accessible by lifting ONE module: front-hood)
    usb_pos, _, usb_path = source_geometry(service, hub, "t1118.dat")
    btn_pos, _, btn_path = source_geometry(service, hub, "4-4disc.dat")
    service_zones = [
        box(
            "Power button external fingertip actuator (Mario seated)",
            np.array([-120.0, -96.0, 260.0]),
            (24.0, 72.0, 24.0),
            "Unobstructed vertical fingertip approach (-Y) to yellow 3713 actuator pad at (-120,-60,260) in open left cockpit pocket; zero Mario removal.",
        ),
        box(
            "USB-C charging plug insertion and grip",
            usb_pos - 45.0 * Y,
            (42.0, 90.0, 38.0),
            "LDraw " + "/".join(usb_path) + "; single-module access by lifting mario-and-seat-deck.",
        ),
        box(
            "Power button direct fingertip (service backup)",
            btn_pos - 35.0 * Y,
            (38.0, 70.0, 38.0),
            "LDraw " + "/".join(btn_path) + "; direct backup access when mario-and-seat-deck & push-bridge are lifted.",
        ),
    ]

    # Precompute FCL objects and AABBs for static parts
    static_objs = {}
    for p in flat0:
        if not p.motion:
            lo, hi = _aabb(kart.lib, p)
            static_objs[p.name] = (p, _mesh_obj(kart.lib, p), lo, hi)

    def _box_hits(env, objs_dict, ignore=()):
        hits = []
        bobj = box_object(env)
        for name, (_, obj, lo, hi) in objs_dict.items():
            if name in ignore:
                continue
            if np.all(np.minimum(env.maximum, hi) - np.maximum(env.minimum, lo) > 0.05):
                if fcl.collide(bobj, obj, REQUEST, fcl.CollisionResult()):
                    hits.append(name)
        return sorted(hits)

    # Check route segments & plugs against static parts AND moving parts across steer_angles
    own_motor_map = {
        "left PF lead": "drive-left motor",
        "right PF lead": "drive-right motor",
        "steering PU lead": motor.name,
    }
    clip_names = {"cable clip left PF", "cable clip right PF", "cable clip front PU"}
    route_reports = []
    route_crossings = {}
    for rname, boxes in route_boxes.items():
        pts = np.asarray(smoothed[rname])
        length_mm = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)) * 0.4)
        ignore_base = {hub.name, own_motor_map[rname]} | clip_names
        r_hits = set()
        for seg in boxes:
            r_hits.update(_box_hits(seg, static_objs, ignore=ignore_base))
        # Also check moving steering parts at all steer_angles
        for ang in steer_angles:
            moving = [p for p in kart.flat(ang, include_mario=False, include_body=False) if p.motion]
            mov_objs = {p.name: (p, _mesh_obj(kart.lib, p), *_aabb(kart.lib, p)) for p in moving}
            for seg in boxes:
                r_hits.update(_box_hits(seg, mov_objs, ignore=ignore_base))
        if r_hits:
            route_crossings[rname] = sorted(r_hits)
        route_reports.append({
            "name": rname,
            "length_mm": round(length_mm, 1),
            "min_bend_radius_mm": bend_radius_mm,
            "waypoints_ldu": [[round(float(v), 1) for v in pt] for pt in smoothed[rname]],
            "segment_count": len(boxes),
            "crossings": sorted(r_hits),
        })

    plug_reports = []
    for pl in plugs:
        hits = _box_hits(pl, static_objs, ignore={hub.name})
        plug_reports.append({
            **pl.encode(),
            "crossings": hits,
        })

    # Service access audit (as-assembled vs after removing ONE module)
    seat_module = kart.service_modules["mario-and-seat-deck"]
    actuator_parts = {
        "power button thumb pad",
        "power button thumb axle",
        "power button bridge bar",
        "power button rocker bar",
        "power button plunger cap",
        "power button plunger axle",
        "power button guide shaft",
        "power button guide retainer",
    }
    access_reports = {}
    for zone in service_zones:
        all_hits = set(_box_hits(zone, static_objs, ignore={hub.name} | actuator_parts))
        after_one_mod = sorted(all_hits - seat_module)
        access_reports[zone.name] = {
            **zone.encode(),
            "as_assembled_obstructions": sorted(all_hits),
            "after_removing_single_module_mario_and_seat_deck": after_one_mod,
            "pass": (
                len(all_hits) == 0
                if "Mario seated" in zone.name
                else len(after_one_mod) == 0
            ),
        }

    return {
        "pu_port_index": PU_PORT_INDEX,
        "min_bend_radius_mm": bend_radius_mm,
        "routes": route_reports,
        "plugs": plug_reports,
        "service_access": access_reports,
        "route_crossings_total": sum(len(v) for v in route_crossings.values()),
        "plug_crossings_total": sum(len(p["crossings"]) for p in plug_reports),
        "all_service_access_passed": all(v["pass"] for v in access_reports.values()),
        "physical_bends_length_and_strain_relief_tested": False,
    }


if __name__ == "__main__":
    from ldraw.cad.model import Kart
    kart = Kart()
    w = compute_wiring(kart)
    print(f"Integrated kart Wiring summary: route_crossings={w['route_crossings_total']}, plug_crossings={w['plug_crossings_total']}, service_passed={w['all_service_access_passed']}")
    for r in w["routes"]:
        print(f"  Route {r['name']:20s}: len={r['length_mm']:5.1f} mm, crossings={r['crossings']}")
    for p in w["plugs"]:
        print(f"  Plug  {p['name']:36s}: crossings={p['crossings']}")
    for k, v in w["service_access"].items():
        print(f"  Access {k}: pass={v['pass']} as_asm={len(v['as_assembled_obstructions'])} after_1mod={v['after_removing_single_module_mario_and_seat_deck']}")
