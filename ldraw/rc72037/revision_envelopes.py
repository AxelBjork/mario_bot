"""Service clearances and estimated loads. Envelope coordinates are in LDraw units."""
from dataclasses import dataclass
from itertools import combinations

import fcl
import numpy as np

from geometry import I, X, Y, Z, rotation
from revision_validation import REQUEST
from validate import clean


@dataclass(frozen=True)
class Envelope:
    name: str
    minimum: np.ndarray
    maximum: np.ndarray
    basis: str

    def encode(self):
        return {"name": self.name, "min_ldu": clean(self.minimum), "max_ldu": clean(self.maximum),
                "basis": self.basis}


def box(name, center, dimensions, basis):
    dimensions = np.asarray(dimensions)
    return Envelope(name, center - dimensions / 2, center + dimensions / 2, basis)


def figure(kart):
    base = kart.sections["stock-mario-interface"][0].p
    # Coverage selected from the installed pose in steps 419 to 700, the
    # known 6×4 base and the overall model dimensions. Working allowance
    # around these zones is estimated, as the posed figure was not digitized.
    envelopes = [
        ("Mario seated hips and underside", (-76, -116, -74), (76, 0, 75)),
        ("Mario shoulders and torso", (-119, -245, -90), (119, -85, 96)),
        ("Mario head and cap", (-151, -397, -105), (151, -184, 126)),
        ("Mario left foot", (-104, -46, 45), (-11, 63, 161)),
        ("Mario right foot", (11, -46, 45), (104, 63, 161)),
        ("Mario left hand and wrist", (-121, -219, 60), (-14, -91, 178)),
        ("Mario right hand and wrist", (14, -219, 60), (121, -91, 178)),
    ]
    return [Envelope(name, base + low, base + high,
                     "Padded review envelope estimated from LEGO 72037 steps 419–700; stock seated pose.")
            for name, low, high in envelopes]


def source_geometry(check, owner, identifier):
    p, r, path = next(check.lib.references(owner.part, lambda name: name == identifier))
    return owner.p + owner.r @ p, owner.r @ r, path


def transformed_box(check, name, part, position, rotation_matrix, basis, pad=0):
    vertices = check.lib.mesh(part)[0] @ rotation_matrix.T + position
    return Envelope(name, vertices.min((0, 1)) - pad, vertices.max((0, 1)) + pad, basis)


def cables_and_service(check, pu_index=2):
    h = check.parts["BuWizz hub"]
    motor = check.parts["Powered Up steering motor"]
    _, r_plug, _ = next(check.lib.references("22169c01.dat", lambda n: n == "23816a.dat"))
    pf_ports = list(check.lib.references(h.part, lambda n: n == "s/t1001s01.dat"))
    usb, _, usb_path = source_geometry(check, h, "t1118.dat")
    button, _, button_path = source_geometry(check, h, "4-4disc.dat")
    # This reference is the engraved button disk on the case top.
    assert np.linalg.norm(button - (h.p - 30 * X - 4 * Y)) < .02
    envelopes = []
    for port, (p, r, path) in enumerate(pf_ports):
        center = h.p + h.r @ p
        envelopes.append(transformed_box(check, f"PF motor plug {port}", "58124c01.dat",
                                         center, h.r @ r, "/".join(path)
                                         + " and official 58124c01 plug outline, +1 LDU", pad=1))
    pu_candidates = list(check.lib.references(h.part, lambda n: n == "t1117.dat"))
    pu_p, pu_r, pu_path = pu_candidates[pu_index]
    source = check.lib.mesh("23816a.dat")[0]
    # In this LDraw plug primitive the contact end is at positive local Z.
    # Orient it nose-down and trim the exact portion seated inside the socket.
    pu_world = h.p + h.r @ pu_p
    plug_r = h.r @ pu_r @ rotation(X, -90) @ r_plug
    plug_faces = source @ plug_r.T
    pu = transformed_box(check, "Powered Up plug shell and strain relief", "23816a.dat",
                         pu_world - plug_faces[:, :, 1].max() * Y, plug_r,
                         "/".join(pu_path) + " and 23816a outline from 22169c01; header nominal")
    envelopes.append(Envelope(pu.name, pu.minimum - [2, 8, 2], pu.maximum + [2, 0, 2], pu.basis))
    service = [
        box("USB-C plug insertion and grip", usb - 45 * Y, (42, 90, 38),
            "LDraw " + "/".join(usb_path) + "; assumed max 16.8×15.2 mm shell, 36 mm approach"),
        box("Power button fingertip", button - 35 * Y, (38, 70, 38),
            "LDraw " + "/".join(button_path) + "; assumed 15.2 mm finger clearance"),
    ]
    routes = {
        "left drive cable": [(-65, -40, 137), (-68, -76, 170), (-55, -51, 214), (10, -51, 220)],
        "right drive cable": [(65, -40, 137), (74, -76, 180), (74, -51, 205), (72, -51, 287), (10, -51, 300)],
        "steering motor cable": [(0, -45, motor.p[2] - 148), (-40, -63, 348),
                                 (-28, -72, 344), tuple(pu_world - 38 * Y)],
    }
    route_data = []
    for name, points in routes.items():
        path_boxes = []
        margin = np.array([12., 6., 12.])
        for a, b in zip(points, points[1:]):
            path_boxes.append(Envelope(f"{name} segment {len(path_boxes) + 1}",
                                       np.minimum(a, b) - margin, np.maximum(a, b) + margin,
                                       "Padded segment AABB for flat cable and routing allowance."))
        route_data.append({"name": name, "waypoints_ldu": [clean(p) for p in points],
                           "polyline_length_mm": .4 * sum(np.linalg.norm(np.subtract(a, b))
                                                          for a, b in zip(points, points[1:])),
                           "assumed_minimum_bend_radius_mm": 8, "physical_length_verified": False})
        envelopes += path_boxes
    return envelopes, service, route_data


def envelope_intersections(check, envelopes, parts):
    # Full-size components are compared to conservative AABBs. Vertex-in-box
    # tests supplement mesh/box surface intersection for enclosed components.
    result = {}
    for zone in envelopes:
        bounds = zone.maximum - zone.minimum
        collider = fcl.CollisionObject(fcl.Box(*bounds), fcl.Transform(I, zone.minimum + bounds / 2))
        hits = set()
        for p in parts:
            faces = check.lib.mesh(p.part)[0] @ p.r.T + p.p
            low, high = faces.min((0, 1)), faces.max((0, 1))
            if np.any(np.minimum(high, zone.maximum) - np.maximum(low, zone.minimum) <= .02):
                continue
            if (np.any(np.all((zone.minimum < faces) & (faces < zone.maximum), axis=-1))
                    or fcl.collide(collider, check.object(p), REQUEST, fcl.CollisionResult())):
                hits.add(p.name)
        result[zone.name] = hits
    return result


def clearances(check):
    mario = figure(check.kart)
    cables, access, paths = cables_and_service(check)
    seat_removal = {"Mario bottom plate (stock step 419)", "removable 6x4 seat deck",
                    "seat transverse studded plate"}
    static = list(check.parts.values())
    zones = mario + cables + access
    intersections = envelope_intersections(check, zones, static)
    # Test each moving physical part against the character and wire zones
    # across the nominal command range. Access is static in service mode.
    for travel in np.linspace(-check.kart.rack_travel, check.kart.rack_travel, 35):
        moving = [part for part in check.kart.at_travel(travel) if part.motion]
        for name, hits in envelope_intersections(check, mario + cables, moving).items():
            intersections[name].update(hits)
    # The envelope starts at the top of Mario's actual supporting plate.
    intersections["Mario seated hips and underside"].discard("Mario bottom plate (stock step 419)")
    # Retain margin around routed cables. Exclude insertion sockets and
    # their own cable exit housing from the reported shell clashes.
    for zone in cables + access:
        intersections[zone.name].discard("BuWizz hub")
        if zone.name.startswith("steering motor cable"):
            intersections[zone.name].discard("Powered Up steering motor")
    overlaps = []
    figure_names = {z.name for z in mario}
    for a, b in combinations(mario + cables, 2):
        if a.name in figure_names and b.name in figure_names:
            continue
        da = a.name.split(" segment ")[0]
        db = b.name.split(" segment ")[0]
        if da != db and np.all(np.minimum(a.maximum, b.maximum) - np.maximum(a.minimum, b.minimum) > 0):
            overlaps.append([a.name, b.name])
    return {"source": "LDraw outlines with estimated routing, grips and character margins",
            "mario_envelopes": [{**z.encode(), "part_intersections": sorted(intersections[z.name])}
                               for z in mario],
            "cable_and_plug_envelopes": [{**z.encode(), "part_intersections": sorted(intersections[z.name])}
                                        for z in cables],
            "electrical_routes": paths, "pairwise_envelope_overlaps": overlaps,
            "service_access": [{**z.encode(), "installed_hits": sorted(intersections[z.name]),
                                "with_seat_removed_hits": sorted(intersections[z.name] - seat_removal),
                                "seat_and_figure_removal": sorted(seat_removal)}
                               for z in access],
            "attachment_note": "Stock base has validated stud engagement. Figure edge zones and cable "
                               "exits require measurements on the assembled model.",
            "physical_access_verified": False}


def mass_properties(check, dimensions, excluded_names=()):
    weights = {"t1190c01.dat": (92, 75, 105), "t1116c01.dat": (90, 75, 110),
               "22169.dat": (56, 45, 68), "44771.dat": (29, 22, 38),
               "41897.dat": (15, 10, 23), "15038.dat": (21, 17, 28),
               "56908.dat": (13, 9, 18)}
    contributions = []
    for p in check.parts.values():
        if p.name in excluded_names:
            continue
        low, high = check.lib.bounds(p.part)
        center = p.p + p.r @ ((high + low) / 2)
        if p.part in weights:
            estimate, minimum, maximum = weights[p.part]
        else:
            # Envelope fill fraction is only a proxy for hollow LEGO pieces.
            volume_cm3 = np.prod(high - low) * .000064
            estimate = max(.16, volume_cm3 * 1.04 * .26)
            minimum, maximum = .55 * estimate, 1.6 * estimate
        contributions.append((center, estimate, minimum, maximum))
    base = check.kart.sections["stock-mario-interface"][0].p
    contributions.append((base + [0, -144, 24], 620, 440, 800))
    contributions.append((check.parts["BuWizz hub"].p + [0, -35, 0], 18, 11, 30))
    total, minimum, maximum = [sum(row[i] for row in contributions) for i in (1, 2, 3)]
    center = sum(row[0] * row[1] for row in contributions) / total
    pitch = np.radians(dimensions["static_pitch_deg"])
    normal = np.array([0, np.cos(pitch), -np.sin(pitch)])
    rear_tyre = check.parts["drive-right tyre"]
    ground = rear_tyre.p @ normal + check.lib.bounds(rear_tyre.part)[1][0]
    rear_fraction = (check.kart.front_wheel_z - center[2]) / (check.kart.front_wheel_z - check.kart.rear_z)
    return {"status": "proxy estimate, no physical scale measurements",
            "total_mass_g": round(total), "loose_sensitivity_mass_g": [round(minimum), round(maximum)],
            "centre_of_gravity_ldu": clean(center),
            "height_above_static_ground_mm": round(.4 * (ground - center @ normal), 1),
            "rear_axle_static_load_percent": round(100 * rear_fraction, 1),
            "front_axle_static_load_percent": round(100 * (1 - rear_fraction), 1),
            "estimated_part_masses_g": weights, "mario_excluding_base_g": [620, 440, 800],
            "mario_cg_offset_from_base_ldu": [0, -144, 24],
            "basis": "Nominal assumed electronic and wheel masses; 26% ABS fill of other bounding "
                     "boxes; estimated seated Mario and leads. Bounds are sensitivity inputs."}
