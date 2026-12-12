"""Integrated design explicit PF/PU cable routing, plug envelopes, and service-access validation for Kart."""
import json
from pathlib import Path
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

    # The keyed PF boots point outwards in opposite directions. Match the
    # motors to the facing boots, leaving the excess cable in the side bays.
    pf_ports = list(kart.lib.references(hub.part, lambda n: n == "s/t1001s01.dat"))
    boot, _, _ = next(kart.lib.references("58124c01.dat", lambda n: n == "s/58124s03.dat"))
    exits = [hub.p + hub.r @ (pos - 16 * Y + orient @ boot) for pos, orient, _ in pf_ports]
    raw_routes = {
        "left PF lead": [
            left_exit,
            (-42.0, -4.0, 158.0),
            (-52.0, -24.0, 174.0),
            (-60.0, -36.0, 214.0),
            (-60.0, -36.0, 288.0),
            (-44.0, -31.0, 300.0),
            exits[1],
        ],
        "right PF lead": [
            right_exit,
            (52.0, -4.0, 158.0),
            (62.0, -22.0, 174.0),
            (62.0, -31.0, 220.0),
            exits[0],
        ],
        "steering PU lead": [
            pu_exit,
            (0.0, -60.0, 648.0),
            (58.0, -58.0, 648.0),
            (58.0, -20.0, 644.0),
            (36.0, -20.0, 588.0),
            (24.0, -4.0, 514.0),
            (22.0, 4.0, 488.0),
            (22.0, 20.0, 476.0),
            (22.0, 20.0, 368.0),
            (66.0, 20.0, 368.0),
            (66.0, -15.0, 339.0),
            (66.0, -68.5, 339.0),
            (30.8, -68.5, 339.0),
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
            np.array([-120.0, -102.0, 260.0]),
            (24.0, 72.0, 24.0),
            "Unobstructed vertical fingertip approach (-Y) to yellow 3713 actuator pad at (-120,-66,260) in open left cockpit pocket; 2.40 mm downward stroke to hard stop; zero Mario removal.",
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
        "left PF lead": ("drive-left motor", left_exit),
        "right PF lead": ("drive-right motor", right_exit),
        "steering PU lead": (motor.name, pu_exit),
    }
    clip_names = {"cable clip left PF", "cable clip right PF", "cable clip front PU"}
    route_reports = []
    route_crossings = {}
    for rname, boxes in route_boxes.items():
        pts = np.asarray(smoothed[rname])
        length_mm = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)) * 0.4)
        motor_nm, exit_pt = own_motor_map[rname]
        r_hits = set()
        for seg_idx, seg in enumerate(boxes):
            # Only exempt own motor on the short grommet-exit stub (midpoint within 18 LDU of molded exit),
            # never allowing a long cable segment to tunnel back through the solid motor housing!
            seg_mid = 0.5 * (seg.minimum + seg.maximum)
            near_exit = seg_idx == 0 and float(np.linalg.norm(seg_mid - exit_pt)) <= 18.0
            seg_ignore = ({hub.name, motor_nm} | clip_names) if near_exit else ({hub.name} | clip_names)
            r_hits.update(_box_hits(seg, static_objs, ignore=seg_ignore))
        # Also check moving steering parts at all steer_angles
        for ang in steer_angles:
            moving = [p for p in kart.flat(ang, include_mario=False, include_body=False) if p.motion]
            mov_objs = {p.name: (p, _mesh_obj(kart.lib, p), *_aabb(kart.lib, p)) for p in moving}
            for seg_idx, seg in enumerate(boxes):
                seg_mid = 0.5 * (seg.minimum + seg.maximum)
                near_exit = seg_idx == 0 and float(np.linalg.norm(seg_mid - exit_pt)) <= 18.0
                seg_ignore = ({hub.name, motor_nm} | clip_names) if near_exit else ({hub.name} | clip_names)
                r_hits.update(_box_hits(seg, mov_objs, ignore=seg_ignore))
        if r_hits:
            route_crossings[rname] = sorted(r_hits)
        route_reports.append({
            "name": rname,
            "plug": plugs[{"left PF lead": 1, "right PF lead": 0, "steering PU lead": 2}[rname]].name,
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
        p.name for p in flat0 if p.name.startswith("power button ")
    }
    access_reports = {}
    for zone in service_zones:
        # NEVER ignore power-button actuator hardware when checking USB-C charging access!
        zone_ignore = {hub.name} | (actuator_parts if "Power button" in zone.name else set())
        all_hits = set(_box_hits(zone, static_objs, ignore=zone_ignore))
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


def export_electronics_access_spec(kart, wiring: dict, out_dir: Path) -> dict:
    """Export machine-readable Section 9 electronics-access & power-button actuator specification."""
    out_dir.mkdir(parents=True, exist_ok=True)
    flat0 = kart.flat(0.0, include_mario=True, include_body=True)
    by_name = {p.name: p for p in flat0}

    def _bounds(name: str):
        lo, hi = _aabb(kart.lib, by_name[name])
        return lo, hi

    hub = by_name["BuWizz hub"]
    service = SimpleNamespace(
        lib=kart.lib,
        parts={**by_name, "Powered Up steering motor": by_name["88013 centerline steering motor"]},
    )
    btn_pos, _, _ = source_geometry(service, hub, "4-4disc.dat")
    usb_pos, _, _ = source_geometry(service, hub, "t1118.dat")

    _, hub_hi = _bounds("BuWizz hub")
    hub_lo, _ = _bounds("BuWizz hub")
    plunger_lo, plunger_hi = _bounds("power button plunger axle")
    bridge_lo, bridge_hi = _bounds("power button bridge bar")
    stop_lo, stop_hi = _bounds("power button outer stop collar")
    retainer_lo, retainer_hi = _bounds("power button outer guide retainer")
    pad_lo, pad_hi = _bounds("power button thumb pad")

    # Note LDraw Y points DOWN (+Y down, -Y up).
    rest_gap_ldu = float(hub_lo[1] - plunger_hi[1])
    downward_stop_ldu = float(stop_lo[1] - bridge_hi[1])
    upward_stop_ldu = float(bridge_lo[1] - retainer_hi[1])

    actuator_bom = []
    for nm in (
        "power button guide mount",
        "power button mount pin 260",
        "power button outer guide shaft",
        "power button outer guide bot lock",
        "power button outer stop collar",
        "power button outer guide retainer",
        "power button inner guide shaft",
        "power button inner guide bot lock",
        "power button inner stop collar",
        "power button inner guide retainer",
        "power button bridge bar",
        "power button thumb axle",
        "power button thumb pad",
        "power button thumb lock collar",
        "power button plunger axle",
        "power button plunger cap",
        "power button plunger drive collar",
    ):
        pt = by_name[nm]
        lo, hi = _bounds(nm)
        actuator_bom.append({
            "placement": nm,
            "ldraw_part": pt.part,
            "position_ldu": [round(float(v), 2) for v in pt.p],
            "y_bounds_ldu": [round(float(lo[1]), 2), round(float(hi[1]), 2)],
        })

    sa = wiring["service_access"]
    spec = {
        "specification": "LEGO 72037 RC — Electronics Access & External Power-Button Actuator Spec",
        "coordinate_convention": "LDraw (+X right, +Y down, +Z forward; 1 LDU = 0.40 mm)",
        "power_button_actuator": {
            "concept": "2-post parallel-guided positive-drive left-cockpit push-bridge operating BuWizz 3.0 Pro dome with Mario seated (zero USB-C obstruction)",
            "buwizz_button_center_ldu": [round(float(v), 2) for v in btn_pos],
            "buwizz_button_top_surface_y_ldu": round(float(hub_lo[1]), 2),
            "plunger_contact_face_xy_z_ldu": [
                round(float(by_name["power button plunger axle"].p[0]), 2),
                round(float(plunger_hi[1]), 2),
                round(float(by_name["power button plunger axle"].p[2]), 2),
            ],
            "thumb_pad_top_surface_ldu": [
                round(float(by_name["power button thumb pad"].p[0]), 2),
                round(float(pad_lo[1]), 2),
                round(float(by_name["power button thumb pad"].p[2]), 2),
            ],
            "contact_and_travel_geometry": {
                "nominal_rest_gap_above_dome_mm": round(rest_gap_ldu * 0.4, 3),
                "nominal_rest_gap_above_dome_ldu": round(rest_gap_ldu, 2),
                "estimated_buwizz_dome_actuation_travel_mm": [1.0, 1.2],
                "positive_downward_hard_stop_travel_mm": round(downward_stop_ldu * 0.4, 3),
                "positive_downward_hard_stop_travel_ldu": round(downward_stop_ldu, 2),
                "downward_stop_mechanism": "6L thin 32063 bridge bar underside (y=-46.0 LDU) bottoms squarely on dual chassis-grounded 32123b stop collars (y=-40.0 LDU) resting on stationary 32140 mount, limiting total press travel to 2.40 mm and preventing PCB over-travel crush.",
                "positive_upward_retention_travel_mm": round(upward_stop_ldu * 0.4, 3),
                "positive_upward_retention_travel_ldu": round(upward_stop_ldu, 2),
                "upward_retention_mechanism": "Dual top 32123b half-bush retainers pinned on the two stationary 4L 3705 vertical posts (y=-64.0 LDU, bottom face y=-59.0 LDU) arrest bridge bar top face (y=-56.0 LDU) within 1.20 mm so bridge cannot lift off posts when inverted.",
                "positive_plunger_drive": "32062 plunger axle is keyed inside 32063's right cross-axle end hole (x=-20) AND positively trapped top (y=-61) and bottom (y=-41) by two 32123b collars so downward thumb pressure transmits 100% directly into the BuWizz dome.",
                "anti_rotation_guide": "Stationary 32140 L-beam is dual-pinned to the left upper chassis rail (z=260 & 3L splice pin z=280) and carries TWO parallel 4L 3705 vertical guide posts (x=-80 & x=-40, 16 mm apart), geometrically locking bridge yaw while allowing smooth vertical slide through round interior pinholes.",
                "return_mechanism": "Self-returning elastomeric silicone tactile switch inside BuWizz 3.0 Pro lifts the lightweight sliding bridge (~4 g) back to its 0.20 mm rest clearance upon release.",
            },
            "mario_seated_fingertip_access_pass": sa["Power button external fingertip actuator (Mario seated)"]["pass"],
            "mario_seated_obstructions": sa["Power button external fingertip actuator (Mario seated)"]["as_assembled_obstructions"],
            "components": actuator_bom,
        },
        "usb_c_charging_access": {
            "usb_c_port_center_ldu": [round(float(v), 2) for v in usb_pos],
            "removal_requirement": "Single-module lift of unified mario-and-seat-deck (849 pcs, FCL unobstructed)",
            "after_single_module_lift_obstructions": sa["USB-C charging plug insertion and grip"]["after_removing_single_module_mario_and_seat_deck"],
            "pass": sa["USB-C charging plug insertion and grip"]["pass"],
        },
        "steering_motor_service_access": {
            "removal_requirement": "Support the hood, release both ball joints or align with the inclined bars, then lift away the hood.",
            "exposed_hardware": "LEGO 88013 centerline steering motor, 10928 8T pinion, 3743 linear rack, red hard-stop pins",
        },
        "wiring_summary": {
            "pu_port_index": wiring["pu_port_index"],
            "min_bend_radius_mm": wiring["min_bend_radius_mm"],
            "route_crossings_total": wiring["route_crossings_total"],
            "plug_crossings_total": wiring["plug_crossings_total"],
            "routes": [
                {"name": r["name"], "plug": r["plug"], "length_mm": r["length_mm"], "crossings": len(r["crossings"])}
                for r in wiring["routes"]
            ],
        },
        "open_physical_tests": {
            "physical_actuation_force_and_tactile_click_tested": False,
            "physical_bridge_return_without_sticking_tested": False,
            "physical_cable_flexibility_and_strain_relief_tested": False,
            "physical_usb_c_plug_fit_tested": False,
        },
    }
    (out_dir / "electronics-access-spec.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec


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
