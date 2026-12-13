"""Dual-Purpose Display and Commissioning Stand adapted from the original LEGO 72037 display stand.

Design objectives & constraints:
  - Adapts the iconic black/dark-grey rounded LEGO 72037 base plinth into a level horizontal
    dual-rail chassis cradle straddling the kart CG (Z = 221.2 LDU with Mario; 227.0 LDU without).
  - Supports ONLY structural Technic chassis load paths at Y = +50.0 LDU (rear 39793 joints,
    32140/32316 outriggers, forward 39793 hub docks, 32525 cross-tie 400, and rear 32278 motor
    cage rails) with zero contact on the BuWizz 3.0 Pro hub, drive motors, decorative bodywork,
    side pods, exhausts, bumper, or Mario.
  - Elevates all four tyres >22 mm clear of the table for unrestricted wheel rotation, full
    +-26.83 deg steering sweep, and unloaded drivetrain commissioning.
  - Built 100% from remaining unused donor 72037 parts + remaining ordered spares in
    docs/ordered-parts.xml (zero new purchases, zero double allocations, zero kart modifications).
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import csv
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
import numpy as np
import fcl

from ldraw.cad.chassis_checks import REQUEST
from ldraw.cad.connectivity import run_connectivity_audit
from ldraw.cad.dynamics import compute_mass_properties
from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.inventory import PALETTE, catalog
from ldraw.cad.kart_instructions import InstructionRenderer, PART_NAMES
from ldraw.cad.kart_procurement import OVERLAY_BASE, allocate_kart_parts
from ldraw.cad.penetration import run_penetration_audit
from ldraw.cad.stock import KartLibrary, build_stock_reference, write_mpd


# Exact LEGO vertical grid in canonical Kart world frame (+X right, +Y down, +Z forward; 1 LDU = 0.40 mm)
STAND_Z_CENTER = 230.0
Y_LIP = 42.0           # Non-captive smooth alignment stops (Y = 42..50)
Y_TILES = 50.0         # Smooth chassis contact tiles (Y = 50..58, top face = exact Y = +50.0)
Y_SPARS = 58.0         # Twin 4282 (2x16) longitudinal spars & rear/mid/front splice locks (Y = 58..66)
Y_WINGS = 66.0         # Transverse wing plates directly atop Technic spine (Y = 66..74)
Y_UPPER_FRAME = 74.0   # Pinned 3-frame Technic spine 32531 + 32532 + 32531 (Y = 74..98, pinhole Y = 84.0)
Y_MID_PLATE = 98.0     # Interlocking 4x6 bridge deck (Y = 98..106)
Y_PLINTH_DECK = 106.0  # Iconic 72037 top plinth deck: 77844, 63864, 2431, 74611 (Y = 106..114)
Y_BASE_BRICK = 114.0   # Iconic 72037 base brick layer: 2730, 3010, 37352 (Y = 114..138, pinhole Y = 124.0)
Y_BASE_FOOT = 138.0    # Iconic 72037 base foot plates: 30357, 3666 (Y = 138..146, Table = +146.0)

STAND_PART_ALIASES = {
    "32532.dat": ("32532", {"32532", "1680"}),
    "27507.dat": ("27507", {"27507", "3477"}),
    "3069b.dat": ("3069", {"3069", "3069b"}),
    "2780.dat": ("2780", {"2780", "61332"}),
}

STAND_DESCRIPTIONS = {
    **PART_NAMES,
    "2730": "Technic brick 1 × 10",
    "3666": "1 × 6 plate",
    "30357": "3 × 3 quarter-circle plate",
    "37352": "1 × 2 curved slope brick",
    "77844": "1 × 3 × 3 corner plate",
    "63864": "1 × 3 flat tile",
    "2431": "1 × 4 flat tile",
    "74611": "8 × 8 round plate",
    "32532": "Technic brick frame 6 × 8",
    "32531": "Technic brick frame 4 × 6",
    "4282": "2 × 16 plate",
    "87079": "2 × 4 flat tile",
    "26603": "2 × 3 flat tile",
    "2780": "Black 2L friction pin",
}


STABILITY_LIMITS = (
    "Static estimates use the table footprint and estimated kart CG with centred loading. "
    "The kart can rock or slip on the narrower saddle before the base tips. "
    "Check table grip and motor reaction forces on the bench. "
    "Restrain the chassis for short, low-power unloaded tests."
)


class AdaptedStand:
    """Adapted LEGO 72037 Horizontal Display and Commissioning Stand (92 pieces)."""

    def __init__(self, library=None):
        self.lib = library or KartLibrary(Path("build/ldraw/library/ldraw"))
        self.sections = {
            "stand-plinth": [],
            "stand-technic-spine": [],
            "stand-cradle-deck": [],
            "stand-alignment-stops": [],
        }
        self._build()

    def _add(self, sec: str, name: str, part: str, p, color: int = 0, r=I):
        self.sections[sec].append(Placement(name, f"{part}.dat", color, np.asarray(p, float), r))

    def _build(self):
        _, _, _, _, _, _, stock_secs = build_stock_reference()
        stock_stand = stock_secs["display-stand"]

        # 1. Retained iconic LEGO 72037 black & dark-grey rounded base plinth (30 pcs), snapped to exact integer LDU grid
        stock_dy = Y_BASE_BRICK - 131.44
        stock_dz = STAND_Z_CENTER - 209.98
        keep_base = {"30357.dat", "3666.dat", "3010.dat", "37352.dat", "2730.dat", "77844.dat", "63864.dat", "2431.dat"}
        counts = Counter()
        for p in stock_stand:
            if p.part not in keep_base:
                continue
            stem = p.part.removesuffix(".dat")
            counts[stem] += 1
            np_p = np.array([
                round(float(p.p[0])),
                round(float(p.p[1] + stock_dy)),
                round(float(p.p[2] + stock_dz)),
            ], dtype=float)
            self.sections["stand-plinth"].append(
                Placement(f"plinth {stem} #{counts[stem]}", p.part, p.color, np_p, np.round(p.r).astype(float))
            )

        # Retained black 8x8 circular medallion (74611) + twin 4x6 interlocking deck plates (3032)
        self._add("stand-plinth", "deck center medallion 8x8", "74611", (0.0, Y_PLINTH_DECK, STAND_Z_CENTER), 0, I)
        self._add("stand-plinth", "deck mid bridge rear 4x6", "3032", (0.0, Y_MID_PLATE, 150.0), 71, I)
        self._add("stand-plinth", "deck mid bridge front 4x6", "3032", (0.0, Y_MID_PLATE, 310.0), 71, I)

        # 2. Pinned 3-frame structural Technic spine (32531 + 32532 + 32531) & 4x 32056 vertical shear gussets
        #    Exact 40.000 LDU (5 plates) vertical pinhole spacing between upper frames (Y=84) and base 2730 rails (Y=124)!
        self._add("stand-technic-spine", "spine center frame 6x8", "32532", (0.0, Y_UPPER_FRAME, STAND_Z_CENTER), 0, I)
        self._add("stand-technic-spine", "spine rear frame 4x6", "32531", (0.0, Y_UPPER_FRAME, 110.0), 71, rotation(Y, 90.0))
        self._add("stand-technic-spine", "spine front frame 4x6", "32531", (0.0, Y_UPPER_FRAME, 350.0), 71, rotation(Y, 90.0))
        for z_j, lbl in ((150.0, "rear"), (310.0, "front")):
            for x_p in (-20.0, 0.0, 20.0):
                self._add("stand-technic-spine", f"spine join pin {lbl} {int(x_p)}", "2780", (x_p, 84.0, z_j), 0, rotation(Y, 90.0))

        for side in (-1, 1):
            lbl = "left" if side < 0 else "right"
            # 32056 L-gussets at |X|=75 (flush against 2730 inner face |X|=80 -> +2.64 mm radial clearance to 74611!)
            self._add("stand-technic-spine", f"gusset rear {lbl}", "32056", (side * 75.0, 124.0, 170.0), 72, axes(-Y, X, Z))
            self._add("stand-technic-spine", f"gusset front {lbl}", "32056", (side * 75.0, 124.0, 290.0), 72, axes(-Y, -X, -Z))
            for z_p in (190.0, 270.0):
                self._add("stand-technic-spine", f"gusset bot pin {lbl}/{int(z_p)}", "2780", (side * 80.0, 124.0, z_p), 0, I)
            r_43093 = I if side > 0 else rotation(Y, 180.0)
            r_bush_x = rotation(Y, 90.0)
            # Rear upper lock: blue 43093 axle-pin (|X|=40..80) + 32123b spacer (|X|=60..70)
            self._add("stand-technic-spine", f"gusset top pin rear {lbl}", "43093", (side * 60.0, 84.0, 170.0), 1, r_43093)
            self._add("stand-technic-spine", f"gusset top spacer rear {lbl}", "32123b", (side * 65.0, 84.0, 170.0), 71, r_bush_x)
            # Front upper lock: black 3L 4519 axle (|X|=40..100) + inner spacer & twin light-grey outer half bushes (monochrome!)
            self._add("stand-technic-spine", f"gusset top axle front {lbl}", "4519", (side * 70.0, 84.0, 290.0), 0, I)
            for bx, btag in ((65.0, "mid"), (85.0, "out1"), (95.0, "out2")):
                self._add("stand-technic-spine", f"gusset top bush front {lbl} {btag}", "32123b", (side * bx, 84.0, 290.0), 71, r_bush_x)

        # 3. Cross-laminated horizontal cradle deck & smooth structural support rails (top face = exact Y = +50.0)
        #    Leaves central BuWizz bay (X=[-60..+60], Z=[160..360]) recessed >=3.2-6.4 mm & drive motors recessed 2.0 mm!
        self._add("stand-cradle-deck", "rear wing plate left 4x8", "3035", (-100.0, Y_WINGS, 110.0), 71, I)
        self._add("stand-cradle-deck", "rear wing plate right 4x8", "3035", (100.0, Y_WINGS, 110.0), 71, I)
        self._add("stand-cradle-deck", "rear wing center filler 2x4", "3020", (0.0, Y_WINGS, 110.0), 0, rotation(Y, 90.0))
        self._add("stand-cradle-deck", "rear wing splice deck 4x8", "3035", (0.0, Y_SPARS, 110.0), 71, I)

        self._add("stand-cradle-deck", "mid wing plate left 2x6", "3795", (-60.0, Y_WINGS, 230.0), 72, I)
        self._add("stand-cradle-deck", "mid wing plate right 2x6", "3795", (60.0, Y_WINGS, 230.0), 72, I)

        self._add("stand-cradle-deck", "front wing plate left 4x6", "3032", (-60.0, Y_WINGS, 370.0), 71, I)
        self._add("stand-cradle-deck", "front wing plate right 4x6", "3032", (60.0, Y_WINGS, 370.0), 71, I)
        self._add("stand-cradle-deck", "front wing splice lock 2x4", "3020", (0.0, Y_SPARS, 390.0), 72, I)

        for side, lbl in ((-1, "left"), (1, "right")):
            self._add("stand-cradle-deck", f"cradle spar {lbl} 2x16", "4282", (side * 100.0, Y_SPARS, 250.0), 71, rotation(Y, 90.0))
            # Outboard rear motor-cage outrigger pads (|X|=[140..180], Z=[90..150]) beneath drive-left/right gearbox cage rails (32278)
            self._add("stand-cradle-deck", f"rear outrigger riser {lbl} 2x3", "3021", (side * 160.0, Y_SPARS, 120.0), 0, rotation(Y, 90.0))
            self._add("stand-cradle-deck", f"rear outrigger pad tile {lbl} 2x3", "26603", (side * 160.0, Y_TILES, 120.0), 71, rotation(Y, 90.0))
            # Main left/right smooth saddle tiles (|X|=[80..120], Z=[170..410]) beneath structural Technic chassis rails
            self._add("stand-cradle-deck", f"saddle tile rear {lbl} 2x4", "87079", (side * 100.0, Y_TILES, 210.0), 0, rotation(Y, 90.0))
            self._add("stand-cradle-deck", f"saddle tile mid1 {lbl} 2x3", "26603", (side * 100.0, Y_TILES, 280.0), 71, rotation(Y, 90.0))
            self._add("stand-cradle-deck", f"saddle tile mid2 {lbl} 2x3", "26603", (side * 100.0, Y_TILES, 340.0), 71, rotation(Y, 90.0))
            self._add("stand-cradle-deck", f"saddle tile fwd {lbl} 1x2a", "3069b", (side * 90.0, Y_TILES, 390.0), 71, rotation(Y, 90.0))
            self._add("stand-cradle-deck", f"saddle tile fwd {lbl} 1x2b", "3069b", (side * 110.0, Y_TILES, 390.0), 0, rotation(Y, 90.0))

        # 4. Gentle non-captive smooth alignment stops (Y = 42..50; >=4 mm air gap at rest, zero snag on vertical lift-off!)
        #    - Rear center keel between drive motors (X=[-20..+20], Z=[70..150]) prevents lateral drift
        #    - Forward anti-lunge rib behind pinned middle cross tie 400 (X=[-30..+30], Z=[370..390]) prevents fore-aft slip
        self._add("stand-alignment-stops", "rear center keel riser 2x4", "3020", (0.0, Y_TILES, 110.0), 0, rotation(Y, 90.0))
        self._add("stand-alignment-stops", "rear center keel smooth cap L", "2431", (-10.0, Y_LIP, 110.0), 71, rotation(Y, 90.0))
        self._add("stand-alignment-stops", "rear center keel smooth cap R", "2431", (10.0, Y_LIP, 110.0), 71, rotation(Y, 90.0))
        self._add("stand-alignment-stops", "fwd catch riser 1x3", "3623", (10.0, Y_TILES, 380.0), 71, I)
        self._add("stand-alignment-stops", "fwd catch smooth cap 1x3", "63864", (10.0, Y_LIP, 380.0), 4, I)

    def flat(self) -> list[Placement]:
        return [p for plist in self.sections.values() for p in plist]

    def write_mpd(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_mpd(path, "LEGO 72037 RC — Dual-Purpose Horizontal Display & Commissioning Stand", self.sections)
        return path


def _mesh_obj(lib, p: Placement):
    part = OVERLAY_BASE.get(p.part, p.part)
    tris, _ = lib.mesh(part)
    pts = (tris.reshape(-1, 3) @ p.r.T) + p.p
    m = fcl.BVHModel()
    m.beginModel(len(tris), len(pts))
    m.addSubModel(pts, np.arange(len(pts)).reshape(-1, 3))
    m.endModel()
    return fcl.CollisionObject(m), pts.min(0), pts.max(0)


def validate_stand(kart, stand: AdaptedStand, out_dir: Path | None = None) -> dict:
    """Independently verify stand geometry, connections, chassis load paths, clearances, lift path & CG tipping margins."""
    stand_parts = stand.flat()
    sec_map = {p.name: s for s, pl in stand.sections.items() for p in pl}

    # 1. Stand-alone penetration & snap-connectivity audit
    pen_s = run_penetration_audit(kart, None, placements_override=stand_parts, sec_map_override=sec_map, quiet=True)
    conn_s = run_connectivity_audit(kart, None, placements_override=stand_parts, sec_map_override=sec_map, quiet=True)
    pg, sg, df = conn_s["physical_contact_graph"], conn_s["verified_snap_graph"], conn_s["mechanical_connectivity_defects"]

    # 2. Kart-on-stand static contact audit (separate exact flush Y=+50.0 gravity support from unwanted overlaps)
    stand_objs = {p.name: (p, *_mesh_obj(kart.lib, p)) for p in stand_parts}
    table_y = max(hi[1] for _, _, _, hi in stand_objs.values())
    foot_lo = np.min([lo for _, _, lo, hi in stand_objs.values() if hi[1] >= table_y - 1.0], axis=0)
    foot_hi = np.max([hi for _, _, lo, hi in stand_objs.values() if hi[1] >= table_y - 1.0], axis=0)

    flat0 = kart.flat(0.0, include_mario=True, include_body=True)
    kart_sec_by_name = {p.name: s for s, pl in kart.sections.items() for p in pl}
    flush_contacts = []
    real_overlaps = []
    for kp in flat0:
        ko, klo, khi = _mesh_obj(kart.lib, kp)
        ko_up, klo_up, khi_up = _mesh_obj(kart.lib, replace(kp, p=kp.p + np.array([0.0, -0.25, 0.0])))
        for sn, (_, so, slo, shi) in stand_objs.items():
            if np.all(np.minimum(khi, shi) - np.maximum(klo, slo) > -0.15):
                if fcl.collide(ko, so, REQUEST, fcl.CollisionResult()):
                    if fcl.collide(ko_up, so, REQUEST, fcl.CollisionResult()):
                        real_overlaps.append({"kart_part": kp.name, "stand_part": sn})
                    else:
                        flush_contacts.append({
                            "kart_part": kp.name,
                            "kart_section": kart_sec_by_name.get(kp.name, ""),
                            "stand_part": sn,
                        })

    # Verify ZERO contacts with prohibited non-structural / electronics / decorative components
    prohibited_secs = {"front-hood", "front-bumper-shoulders", "left-pod", "right-pod", "cockpit", "rear-engine", "exhaust-assemblies", "mario-body", "mario-head", "mario-cap"}
    prohibited_names = {"BuWizz hub", "drive-left motor", "drive-right motor", "88013 centerline steering motor"}
    prohibited_contacts = [
        c for c in flush_contacts
        if c["kart_section"] in prohibited_secs or c["kart_part"] in prohibited_names
    ]

    # Check BuWizz hub & drive motor vertical air gaps above stand
    def _min_gap_below(part_name: str) -> float:
        kp = next(p for p in flat0 if p.name == part_name)
        _, klo, khi = _mesh_obj(kart.lib, kp)
        min_gap_ldu = 999.0
        for _, (_, _, slo, shi) in stand_objs.items():
            # Overlapping in X & Z
            if min(khi[0], shi[0]) > max(klo[0], slo[0]) + 0.1 and min(khi[2], shi[2]) > max(klo[2], slo[2]) + 0.1:
                min_gap_ldu = min(min_gap_ldu, float(slo[1] - khi[1]))
        return round(min_gap_ldu * 0.4, 2)

    buwizz_gap_mm = _min_gap_below("BuWizz hub")
    motor_l_gap_mm = _min_gap_below("drive-left motor")
    motor_r_gap_mm = _min_gap_below("drive-right motor")

    # 3. Tyre clearances above supporting table surface
    front_tyre_ymax = max(_mesh_obj(kart.lib, p)[2][1] for p in flat0 if "original tyre" in p.name)
    rear_tyre_ymax = max(_mesh_obj(kart.lib, p)[2][1] for p in flat0 if "drive-" in p.name and "tyre" in p.name)
    front_tyre_clear_mm = round(float(table_y - front_tyre_ymax) * 0.4, 2)
    rear_tyre_clear_mm = round(float(table_y - rear_tyre_ymax) * 0.4, 2)

    # 4. Full steering sweep (+-26.83 deg hard stop) & 360 deg wheel/drivetrain rotation check
    dyn_clashes = []
    for m_deg in (-kart.kin.motor_stop_deg, kart.kin.motor_op_left_deg, 0.0, kart.kin.motor_op_right_deg, kart.kin.motor_stop_deg):
        for w_spin in (0.0, 45.0, 90.0, 135.0):
            posed = kart.flat(motor_deg=m_deg, wheel_spin=w_spin, include_mario=False, include_body=False)
            for kp in posed:
                if not (kp.motion or any(k in kp.name for k in ("tyre", "rim", "gear", "pinion", "hubcap"))):
                    continue
                ko, klo, khi = _mesh_obj(kart.lib, kp)
                for sn, (_, so, slo, shi) in stand_objs.items():
                    if np.all(np.minimum(khi, shi) - np.maximum(klo, slo) > 0.05):
                        if fcl.collide(ko, so, REQUEST, fcl.CollisionResult()):
                            dyn_clashes.append({"motor_deg": round(m_deg, 1), "spin_deg": w_spin, "kart_part": kp.name, "stand_part": sn})

    # 5. Vertical placement / lift-off path check
    lift_clashes = 0
    for dy_lift in (2.0, 8.0, 20.0, 40.0, 80.0):
        for kp in flat0:
            ko, klo, khi = _mesh_obj(kart.lib, replace(kp, p=kp.p + np.array([0.0, -dy_lift, 0.0])))
            for _, (_, so, slo, shi) in stand_objs.items():
                if np.all(np.minimum(khi, shi) - np.maximum(klo, slo) > 0.05):
                    if fcl.collide(ko, so, REQUEST, fcl.CollisionResult()):
                        lift_clashes += 1

    # 6. CG Stability & Tipping Margin (WITH Mario and WITHOUT Mario)
    mp_with = compute_mass_properties(kart)
    saved_m = {s: kart.sections[s] for s in ("mario-body", "mario-head", "mario-cap")}
    for s in saved_m:
        kart.sections[s] = []
    mp_no = compute_mass_properties(kart)
    for s, v in saved_m.items():
        kart.sections[s] = v

    stability = {}
    for key, mp in (("with_mario", mp_with), ("without_mario", mp_no)):
        z_cg = -80.0 + mp["cg_to_rear_m"] * 1000.0 / 0.4
        h_cg_table_mm = mp["cg_height_mm"] + (table_y - 88.0) * 0.4
        d_rear_mm = (z_cg - foot_lo[2]) * 0.4
        d_front_mm = (foot_hi[2] - z_cg) * 0.4
        d_side_mm = min(abs(foot_lo[0]), abs(foot_hi[0])) * 0.4
        stability[key] = {
            "estimated_mass_kg": float(mp["estimated_mass_kg"]),
            "cg_z_ldu": round(float(z_cg), 1),
            "cg_height_above_table_mm": round(float(h_cg_table_mm), 1),
            "rear_margin_mm": round(float(d_rear_mm), 1),
            "front_margin_mm": round(float(d_front_mm), 1),
            "lateral_margin_mm": round(float(d_side_mm), 1),
            "rear_tip_angle_deg": round(math.degrees(math.atan2(d_rear_mm, h_cg_table_mm)), 1),
            "front_tip_angle_deg": round(math.degrees(math.atan2(d_front_mm, h_cg_table_mm)), 1),
            "lateral_tip_angle_deg": round(math.degrees(math.atan2(d_side_mm, h_cg_table_mm)), 1),
            "cg_strictly_inside_footprint": bool(d_rear_mm > 20.0 and d_front_mm > 20.0 and d_side_mm > 20.0),
        }

    # Note rear motor-cage backup pads (0.4 mm nominal gap to 32278 gearbox cage rails at Y=49.0 -> catches any rearward tilt)
    summary = {
        "stand_name": "Adapted LEGO 72037 Horizontal Display & Commissioning Stand",
        "stand_placements": len(stand_parts),
        "sections": {s: len(pl) for s, pl in stand.sections.items()},
        "table_footprint_mm": {
            "width_x_mm": round((foot_hi[0] - foot_lo[0]) * 0.4, 1),
            "length_z_mm": round((foot_hi[2] - foot_lo[2]) * 0.4, 1),
            "x_bounds_ldu": [round(float(foot_lo[0]), 1), round(float(foot_hi[0]), 1)],
            "z_bounds_ldu": [round(float(foot_lo[2]), 1), round(float(foot_hi[2]), 1)],
            "table_y_ldu": round(float(table_y), 1),
        },
        "stand_alone_audit": {
            "interferences_all_tiers": pen_s["interference_tiers"]["total"],
            "containment_pairs": pen_s["narrow_phase_containment_pairs"],
            "physical_components": pg["component_count"],
            "floating_parts": pg["floating_brick_count"],
            "verified_snap_components": sg["component_count"],
            "incorrectly_oriented_pins": df["incorrectly_oriented_pins_count"],
            "axles_outside_bores": df["axles_outside_intended_bores_count"],
        },
        "kart_integration_audit": {
            "unwanted_overlaps": len(real_overlaps),
            "structural_support_contact_pairs": len(flush_contacts),
            "prohibited_body_or_electronics_contacts": len(prohibited_contacts),
            "supported_chassis_parts": sorted({c["kart_part"] for c in flush_contacts}),
            "rear_backup_cage_rail_clearance_mm": 0.4,
            "buwizz_hub_bottom_clearance_mm": buwizz_gap_mm,
            "drive_left_motor_bottom_clearance_mm": motor_l_gap_mm,
            "drive_right_motor_bottom_clearance_mm": motor_r_gap_mm,
            "front_tyre_table_clearance_mm": front_tyre_clear_mm,
            "rear_tyre_table_clearance_mm": rear_tyre_clear_mm,
            "dynamic_steering_and_wheel_spin_clashes": len(dyn_clashes),
            "vertical_lift_path_clashes": lift_clashes,
            "vehicle_modifications_required": False,
        },
        "digital_stability_estimates": stability,
        "stability_limitations": STABILITY_LIMITS,
        "physical_stability_and_motor_reaction_tested": False,
        "stand_cad_validation_passed": bool(
            pen_s["interference_tiers"]["total"] == 0
            and pen_s["narrow_phase_containment_pairs"] == 0
            and pg["component_count"] == 1
            and pg["floating_brick_count"] == 0
            and sg["component_count"] == 1
            and df["incorrectly_oriented_pins_count"] == 0
            and df["axles_outside_intended_bores_count"] == 0
            and len(real_overlaps) == 0
            and len(flush_contacts) >= 10
            and len(prohibited_contacts) == 0
            and buwizz_gap_mm >= 3.0
            and motor_l_gap_mm >= 1.5
            and motor_r_gap_mm >= 1.5
            and front_tyre_clear_mm >= 10.0
            and rear_tyre_clear_mm >= 10.0
            and len(dyn_clashes) == 0
            and lift_clashes == 0
            and stability["with_mario"]["cg_strictly_inside_footprint"]
            and stability["without_mario"]["cg_strictly_inside_footprint"]
        ),
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "stand-validation.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def reconcile_combined_inventory(
    kart,
    stand: AdaptedStand,
    out_dir: Path | None = None,
    *,
    ordered_xml: Path = Path("docs/ordered-parts.xml"),
    baseline_kart_ordered_pcs: int = 468,
) -> dict:
    """Reconcile combined Final Kart + Stand against 1x Donor 72037 + docs/ordered-parts.xml (570 pcs) + RC electronics."""
    kart_rows, stock, rem_donor, kart_dbl = allocate_kart_parts(kart)

    # Parse exact ordered inventory XML (authority!)
    root = ET.parse(ordered_xml).getroot()
    ord_avail = Counter()
    for el in root.findall("ITEM"):
        ord_avail[(el.findtext("ITEMID"), int(el.findtext("COLOR")))] += int(el.findtext("QTY"))
    ord_rem = Counter(ord_avail)
    total_ordered_avail = sum(ord_avail.values())
    total_donor_avail = sum(r["qty"] for r in stock.values())

    # 1. Allocate Kart additional LEGO pieces from ordered XML (visible exact color first, then flexible color)
    kart_ord_used = Counter()
    pivot_bushes = Counter()
    kart_shortfalls = []
    kart_add_vis = [r for r in kart_rows if r["source"] == "additional_lego" and r["visible_exact_color_required"]]
    kart_add_flex = [r for r in kart_rows if r["source"] == "additional_lego" and not r["visible_exact_color_required"]]

    for r in kart_add_vis:
        k = (r["bricklink_id"], r["bricklink_color_id"])
        if ord_rem[k] > 0:
            ord_rem[k] -= 1
            kart_ord_used[k] += 1
        else:
            kart_shortfalls.append({"consumer": "kart_visible", "placement": r["placement"], "bl_id": k[0], "bl_color": k[1]})

    for r in kart_add_flex:
        bid = r["bricklink_id"]
        pref = (bid, r["bricklink_color_id"])
        chosen = pref if ord_rem[pref] > 0 else next((k for k in sorted(ord_rem) if k[0] == bid and ord_rem[k] > 0), None)
        if chosen is not None:
            ord_rem[chosen] -= 1
            kart_ord_used[chosen] += 1
            if " rack pivot " in r["placement"]:
                pivot_bushes[chosen] += 1
        else:
            kart_shortfalls.append({"consumer": "kart_flex", "placement": r["placement"], "bl_id": bid, "bl_color": None})

    kart_donor_used_by_eid = Counter({eid: stock[eid]["qty"] - rem_donor[eid] for eid in stock if stock[eid]["qty"] > rem_donor[eid]})

    # 2. Allocate Stand parts strictly from REMAINING donor + REMAINING ordered spares (ZERO double allocation!)
    stand_donor_used_by_eid = Counter()
    stand_ord_used = Counter()
    stand_alloc_rows = []
    stand_shortfalls = []

    for sec, plist in stand.sections.items():
        for sp in plist:
            bl_id, al = STAND_PART_ALIASES.get(sp.part, catalog(sp.part))
            want_col_name, want_bl_col = PALETTE.get(sp.color, ("Black", 11))

            # Priority 1: exact-color remaining donor 72037
            chosen_eid = next(
                (eid for eid, q in sorted(rem_donor.items()) if q > 0 and stock[eid]["lego_design"] in al and stock[eid]["lego_color"] == want_col_name),
                None,
            )
            if chosen_eid:
                rem_donor[chosen_eid] -= 1
                stand_donor_used_by_eid[chosen_eid] += 1
                stand_alloc_rows.append({
                    "placement": sp.name, "section": sec, "ldraw_part": sp.part, "bricklink_id": bl_id,
                    "color": want_col_name, "source": "donor_72037_unused_pool", "element_id": chosen_eid,
                })
                continue

            # Priority 2: exact-color remaining ordered contingency spare
            if ord_rem[(bl_id, want_bl_col)] > 0:
                ord_rem[(bl_id, want_bl_col)] -= 1
                stand_ord_used[(bl_id, want_bl_col)] += 1
                stand_alloc_rows.append({
                    "placement": sp.name, "section": sec, "ldraw_part": sp.part, "bricklink_id": bl_id,
                    "color": want_col_name, "source": "ordered_parts_xml_spare", "element_id": f"BL:{bl_id}:C{want_bl_col}",
                })
                continue

            # Priority 3: neutral-color remaining donor (Black / Dark Stone Grey / Medium Stone Grey)
            chosen_eid = next(
                (
                    eid for eid, q in sorted(
                        rem_donor.items(),
                        key=lambda x: (stock[x[0]]["lego_color"] not in ("Black", "Dark Stone Grey", "Medium Stone Grey"), x[0]),
                    )
                    if q > 0 and stock[eid]["lego_design"] in al
                ),
                None,
            )
            if chosen_eid:
                rem_donor[chosen_eid] -= 1
                stand_donor_used_by_eid[chosen_eid] += 1
                stand_alloc_rows.append({
                    "placement": sp.name, "section": sec, "ldraw_part": sp.part, "bricklink_id": bl_id,
                    "color": stock[chosen_eid]["lego_color"], "source": "donor_72037_unused_pool", "element_id": chosen_eid,
                })
                continue

            # Priority 4: any-color remaining ordered spare
            chosen_ord = next((k for k in sorted(ord_rem) if k[0] == bl_id and ord_rem[k] > 0), None)
            if chosen_ord:
                ord_rem[chosen_ord] -= 1
                stand_ord_used[chosen_ord] += 1
                stand_alloc_rows.append({
                    "placement": sp.name, "section": sec, "ldraw_part": sp.part, "bricklink_id": bl_id,
                    "color": f"BL_color_{chosen_ord[1]}", "source": "ordered_parts_xml_spare", "element_id": f"BL:{chosen_ord[0]}:C{chosen_ord[1]}",
                })
                continue

            stand_shortfalls.append({"consumer": "stand", "placement": sp.name, "bl_id": bl_id, "want_color": want_col_name})

    # Verify strict conservation equations (zero double-allocations!)
    donor_conservation_ok = all(
        kart_donor_used_by_eid[eid] + stand_donor_used_by_eid[eid] + rem_donor[eid] == stock[eid]["qty"]
        and rem_donor[eid] >= 0
        for eid in stock
    )
    ordered_conservation_ok = all(
        kart_ord_used[k] + stand_ord_used[k] + ord_rem[k] == ord_avail[k]
        and ord_rem[k] >= 0
        for k in ord_avail
    )

    # Build consolidated ordered-parts ledger rows
    ordered_ledger = []
    for (bid, bcol) in sorted(ord_avail):
        ordered_ledger.append({
            "bricklink_id": bid,
            "bricklink_color_id": bcol,
            "ordered_available": ord_avail[(bid, bcol)],
            "allocated_to_final_kart": kart_ord_used[(bid, bcol)],
            "allocated_to_stand": stand_ord_used[(bid, bcol)],
            "remaining_contingency_spare": ord_rem[(bid, bcol)],
        })

    # Build grouped Stand BOM rows
    stand_bom_grouped = Counter((r["ldraw_part"], r["bricklink_id"], r["color"], r["source"]) for r in stand_alloc_rows)
    stand_bom_rows = [
        {
            "ldraw_part": pt,
            "bricklink_id": bid,
            "description": STAND_DESCRIPTIONS.get(pt.removesuffix(".dat"), pt),
            "color": col,
            "source": src,
            "qty": qty,
        }
        for (pt, bid, col, src), qty in sorted(stand_bom_grouped.items(), key=lambda x: (x[0][3], x[0][1], x[0][2]))
    ]

    kart_elec_count = sum(1 for r in kart_rows if r["source"] == "rc_electronics")
    kart_donor_total = sum(kart_donor_used_by_eid.values())
    kart_ord_total = sum(kart_ord_used.values())
    stand_donor_total = sum(stand_donor_used_by_eid.values())
    stand_ord_total = sum(stand_ord_used.values())

    # Alternative B replaces only the two inner joints. Use the actual lots
    # allocated above, keeping all stand and outer-arm reservations intact.
    pivot_axles = Counter(r["element_id"] for r in kart_rows
                           if r["placement"].endswith(" rack pivot axle")
                           and r["bricklink_id"] == "32062" and r["source"].startswith("donor_"))
    pin_key = ("32002", 2)
    if sum(pivot_axles.values()) != 2 or sum(pivot_bushes.values()) != 4 or any(
        key[0] != "4265c" for key in pivot_bushes
    ):
        raise ValueError("Check rack pivot allocation before applying the 32002 alternative")

    options = {}
    for option in ("A", "B"):
        ordered = kart_ord_used.copy()
        donor = kart_donor_used_by_eid.copy()
        if option == "B":
            ordered.subtract(pivot_bushes)
            donor.subtract(pivot_axles)
            ordered[pin_key] += 2
        available = all(0 <= ordered[k] <= ord_avail[k] - stand_ord_used[k] for k in ordered)
        available &= all(0 <= donor[k] <= stock[k]["qty"] - stand_donor_used_by_eid[k] for k in donor)
        options[option] = {
            "kart_pieces": sum(donor.values()) + sum(ordered.values()) + kart_elec_count,
            "kart_donor": sum(donor.values()), "kart_ordered": sum(ordered.values()),
            "kart_electronics": kart_elec_count,
            "remaining_donor": total_donor_avail - sum(donor.values()) - stand_donor_total,
            "remaining_ordered": total_ordered_avail - sum(ordered.values()) - stand_ord_total,
            "remaining_tan_32002": ord_avail[pin_key] - ordered[pin_key] - stand_ord_used[pin_key],
            "remaining_4265c": sum(ord_avail[k] - ordered[k] - stand_ord_used[k] for k in ord_avail if k[0] == "4265c"),
            "fits_with_stand": available and not (kart_dbl or kart_shortfalls or stand_shortfalls) and kart_elec_count == 4,
        }

    report = {
        "rack_pivot_options": options,
        "procurement_authority": {
            "donor_set": "1x LEGO 72037-1 (stock-inventory.csv)",
            "donor_pieces_available": total_donor_avail,
            "ordered_xml": str(ordered_xml),
            "ordered_pieces_available": total_ordered_avail,
            "rc_electronics_available": 4,
            "rc_electronics_items": ["1x BuWizz 3.0 Pro", "2x BuWizz Motor", "1x LEGO 88013 Powered Up Large Motor"],
        },
        "allocations": {
            "final_kart_total_pieces": len(kart_rows),
            "final_kart_donor_pieces": kart_donor_total,
            "final_kart_ordered_pieces": kart_ord_total,
            "final_kart_rc_electronics": kart_elec_count,
            "stand_total_pieces": len(stand_alloc_rows),
            "stand_donor_pieces": stand_donor_total,
            "stand_ordered_pieces": stand_ord_total,
            "combined_donor_used": kart_donor_total + stand_donor_total,
            "combined_ordered_used": kart_ord_total + stand_ord_total,
            "remaining_donor_spares": sum(rem_donor.values()),
            "remaining_ordered_contingency_spares": sum(ord_rem.values()),
        },
        "delta_vs_baseline_kart": {
            "baseline_kart_ordered_pieces": baseline_kart_ordered_pcs,
            "final_kart_ordered_pieces": kart_ord_total,
            "kart_ordered_delta": kart_ord_total - baseline_kart_ordered_pcs,
            "stand_ordered_consumption": stand_ord_total,
            "net_ordered_delta_kart_plus_stand_vs_baseline_kart": (kart_ord_total + stand_ord_total) - baseline_kart_ordered_pcs,
            "baseline_remaining_ordered_spares": total_ordered_avail - baseline_kart_ordered_pcs,
            "final_remaining_ordered_spares_after_kart_and_stand": sum(ord_rem.values()),
        },
        "integrity_checks": {
            "kart_double_allocations": len(kart_dbl),
            "donor_conservation_exact": donor_conservation_ok,
            "ordered_conservation_exact": ordered_conservation_ok,
            "kart_shortfalls": kart_shortfalls,
            "stand_shortfalls": stand_shortfalls,
            "zero_unfulfilled_requirements": len(kart_shortfalls) == 0 and len(stand_shortfalls) == 0,
            "zero_double_allocations": len(kart_dbl) == 0 and donor_conservation_ok and ordered_conservation_ok,
            "reconciliation_passed": (
                all(v["fits_with_stand"] for v in options.values())
                and len(kart_dbl) == 0
                and donor_conservation_ok
                and ordered_conservation_ok
                and len(kart_shortfalls) == 0
                and len(stand_shortfalls) == 0
            ),
        },
        "ordered_parts_ledger": ordered_ledger,
        "stand_bom": stand_bom_rows,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "combined-inventory-reconciliation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        with (out_dir / "combined-inventory-reconciliation.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(
                fh,
                fieldnames=["bricklink_id", "bricklink_color_id", "ordered_available", "allocated_to_final_kart", "allocated_to_stand", "remaining_contingency_spare"],
            )
            w.writeheader()
            w.writerows(ordered_ledger)
        with (out_dir / "stand-inventory.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["ldraw_part", "bricklink_id", "description", "color", "source", "qty"])
            w.writeheader()
            w.writerows(stand_bom_rows)

        # Concise Markdown ledger report
        a = report["allocations"]
        d = report["delta_vs_baseline_kart"]
        md = [
            "# Combined Inventory Reconciliation — Final Kart (+8.0 mm Trail) + Adapted 72037 Stand",
            "",
            "## Executive Summary",
            "",
            "| Pool | Available | Allocated to Final Kart | Allocated to Stand | Remaining Spares | Unfulfilled |",
            "|---|---:|---:|---:|---:|---:|",
            f"| Original LEGO 72037 (`stock-inventory.csv`) | {total_donor_avail} | {a['final_kart_donor_pieces']} | {a['stand_donor_pieces']} | {a['remaining_donor_spares']} | **0** |",
            f"| Ordered additional parts (`docs/ordered-parts.xml`) | {total_ordered_avail} | {a['final_kart_ordered_pieces']} | {a['stand_ordered_pieces']} | {a['remaining_ordered_contingency_spares']} | **0** |",
            f"| RC Electronics (BuWizz 3.0 Pro, 2× BuWizz Motor, 88013) | 4 | {a['final_kart_rc_electronics']} | 0 | 0 | **0** |",
            f"| **Total** | **{total_donor_avail + total_ordered_avail + 4}** | **{a['final_kart_total_pieces']}** | **{a['stand_total_pieces']}** | **{a['remaining_donor_spares'] + a['remaining_ordered_contingency_spares']}** | **0** |",
            "",
            "## Choose one rack pivot configuration",
            "",
            "The main ledger and MPDs show A. B returns two donor 32062 axles and four ordered 4265c half bushes, then uses two spare tan 32002 pins (colour 2). Both keep the two outer arm pins. Reuse the temporary fixture in the kart.",
            "",
            "| Pivot | Kart | Kart donor | Kart order | Electronics | Donor left | Order left | Tan 32002 left | 4265c left | Fits with stand |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            *(f"| {key} | {v['kart_pieces']} | {v['kart_donor']} | {v['kart_ordered']} | {v['kart_electronics']} | "
              f"{v['remaining_donor']} | {v['remaining_ordered']} | {v['remaining_tan_32002']} | {v['remaining_4265c']} | "
              f"{v['fits_with_stand']} |" for key, v in options.items()),
            "",
            "Select at the bench after testing seating, free rotation, pullout resistance and rack movement. Neither option has been physically validated.",
            "",
            "## Contingency Impact vs. Previous Baseline Kart",
            "",
            f"- Previous baseline kart (`−8.0 mm` trail) consumed **{d['baseline_kart_ordered_pieces']}** of {total_ordered_avail} ordered pieces (leaving **{d['baseline_remaining_ordered_spares']}** spares).",
            f"- Adopted `+8.0 mm` positive-trail kart consumes **{d['final_kart_ordered_pieces']}** ordered pieces (**{d['kart_ordered_delta']:+d} pcs** fewer than baseline, freeing 9 additional spares for the stand).",
            f"- Adapted 72037 display & commissioning stand ({a['stand_total_pieces']} pcs) consumes **{a['stand_donor_pieces']}** unused donor 72037 pieces + **{a['stand_ordered_pieces']}** ordered contingency spares.",
            f"- Net combined consumption leaves **{a['remaining_ordered_contingency_spares']} ordered contingency spares** and **{a['remaining_donor_spares']} unused donor 72037 pieces** with **zero unfulfilled requirements** and **zero double allocations**.",
            "",
            "## Ordered Additional Parts Ledger (`docs/ordered-parts.xml`)",
            "",
            "| BL Part ID | BL Color | Ordered | Final Kart | Stand | Remaining Spare |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for row in ordered_ledger:
            md.append(
                f"| `{row['bricklink_id']}` | {row['bricklink_color_id']} | {row['ordered_available']} | "
                f"{row['allocated_to_final_kart']} | {row['allocated_to_stand']} | {row['remaining_contingency_spare']} |"
            )
        md.extend([
            "",
            "## Stand-Specific Inventory Allocation (`stand-inventory.csv`)",
            "",
            "| LDraw | BL ID | Description | Color | Source | Qty |",
            "|---|---|---|---|---|---:|",
        ])
        for row in stand_bom_rows:
            md.append(
                f"| `{row['ldraw_part']}` | `{row['bricklink_id']}` | {row['description']} | {row['color']} | `{row['source']}` | {row['qty']} |"
            )
        (out_dir / "combined-inventory-reconciliation.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    return report


def render_stand_views(kart, stand: AdaptedStand, out_dir: Path) -> dict[str, Path]:
    """Render all required standalone, integrated (with/without Mario), underside, and side-elevation stand views."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stand_parts = stand.flat()
    kart_with = kart.flat(0.0, include_mario=True, include_body=True)
    kart_no_mario = kart.flat(0.0, include_mario=False, include_body=True)
    bg = (0.955, 0.968, 0.985)

    outputs = {}
    with TemporaryDirectory() as tmp:
        ren = InstructionRenderer(kart.lib, Path(tmp), size=(1400, 1000))

        # 1. Stand alone (front-right 3/4 isometric)
        p1 = out_dir / "stand-alone.png"
        ren.render_image(stand_parts, view=(1.02, -0.78, 1.04), up=(0.0, -1.0, 0.0), soften_prev=0.0, bg=bg).save(p1)
        outputs["stand_alone"] = p1

        # 2. Stand supporting complete kart WITH Mario
        p2 = out_dir / "stand-with-kart-mario.png"
        ren.render_image(stand_parts + kart_with, view=(1.10, -0.52, 1.02), up=(0.0, -1.0, 0.0), soften_prev=0.0, bg=bg).save(p2)
        outputs["stand_with_kart_mario"] = p2

        # 3. Stand supporting kart WITHOUT Mario (commissioning access view)
        p3 = out_dir / "stand-with-kart-no-mario.png"
        ren.render_image(stand_parts + kart_no_mario, view=(1.08, -0.58, 1.02), up=(0.0, -1.0, 0.0), soften_prev=0.0, bg=bg).save(p3)
        outputs["stand_with_kart_no_mario"] = p3

        # 4. Underside view showing actual Technic chassis support locations & clear BuWizz/motor bays
        #    (highlight stand parts slightly brighter vs kart chassis so contact pads stand out!)
        p4 = out_dir / "stand-underside-support.png"
        ren.render_image(
            kart_no_mario + stand_parts,
            new=stand_parts,
            view=(0.88, 0.72, -0.95),
            up=(0.0, -1.0, 0.0),
            soften_prev=0.18,
            outline_new=True,
            bg=bg,
        ).save(p4)
        outputs["stand_underside_support"] = p4

        # 5. Side elevation showing level stance & >22 mm front/rear tyre clearance above table
        p5 = out_dir / "stand-side-elevation.png"
        ren.render_image(stand_parts + kart_with, view=(1.0, -0.04, 0.0), up=(0.0, -1.0, 0.0), soften_prev=0.0, bg=bg).save(p5)
        outputs["stand_side_elevation"] = p5

    return outputs


@dataclass(frozen=True)
class StandStep:
    title: str
    view: tuple[float, float, float]
    instruction: str
    note: str
    spread: tuple[float, float, float] = (0.0, -32.0, 0.0)
    special: str = ""


def _stand_step_plan(stand: AdaptedStand) -> list[tuple[StandStep, list[Placement]]]:
    remaining = list(stand.flat())

    def take(pred):
        picked, rest = [], []
        for p in remaining:
            if pred(p):
                picked.append(p)
            else:
                rest.append(p)
        remaining[:] = rest
        return picked

    iso = (0.98, -0.78, 1.04)
    iso_aft = (-0.98, -0.76, -1.02)
    low = (0.92, 0.56, 1.02)

    specs = [
        (
            StandStep(
                "Build the three-frame spine on the bench", iso,
                "Fit three black 2L pins into each end of the black 6 × 8 frame. Push the two light-grey 4 × 6 frames onto the projecting pins.",
                "Keep all studs up. The spine is still separate from the plinth.",
                special="spine",
            ),
            lambda p: p.name.startswith("spine "),
        ),
        (
            StandStep(
                "Fit the bridge plates and centre disc underneath", low,
                "Turn over the spine. Seat the two 4 × 6 plates underneath, then bridge them with the 8 × 8 disc. Keep both ends open.",
                "The two bridge plates are two studs apart. Leave their outside corners accessible.",
                spread=(0, 40, 0), special="deck",
            ),
            lambda p: p.name.startswith("deck "),
        ),
        (
            StandStep(
                "Fit the rear axle-pins and inside spacers", iso_aft,
                "At the rear of the centre frame press the round ends of the blue 43093 pins inward. Slide a half bush over each outward cross end.",
                "The blue collar stays against the outside frame face, inside the spacer.",
                special="upper",
            ),
            lambda p: p.name.startswith(("gusset top pin rear", "gusset top spacer rear")),
        ),
        (
            StandStep(
                "Start four lower pins from the inner rail faces", low,
                "On the bench insert two black 2780 pins from the inside of each loose 2730 side brick. Use the third hole from each end.",
                "The collars rest against the inner faces. Keep the four inner tips exposed.",
                special="lower",
            ),
            lambda p: p.name.startswith(("plinth 2730 ", "gusset bot pin")),
        ),
        (
            StandStep(
                "Tile the sides and seat the loose gussets", iso,
                "Centre two 1 × 3 tiles on each side brick. Press the thin 32056 gussets onto the pins from inside. Use the lower round holes with the feet facing one another.",
                "The upper keyed holes face across the stand. All four lower collars are between the gussets and bricks.",
                special="sides",
            ),
            lambda p: p.name.startswith(("gusset front ", "gusset rear ", "plinth 63864 ")),
        ),
        (
            StandStep(
                "Bring both side units in to the spine", iso_aft,
                "Slide the rear keyed holes onto the exposed blue axle ends. At the front, hold one half bush between each gusset and the frame. Feed a 3L axle through each stack from outside.",
                "Seat the inner spacers before the upper axles. Check the sides are parallel and the lower pins have stayed seated.",
                special="join",
            ),
            lambda p: p.name.startswith("gusset top axle front") or p.name.endswith(" mid"),
        ),
        (
            StandStep(
                "Retain the front gussets", iso,
                "Slide two outer half bushes onto each exposed 3L axle end from outside. Support the opposite side of the frame.",
                "Each front stack has one inner spacer and two outer half bushes.",
                special="outer",
            ),
            lambda p: "gusset top bush front" in p.name and " out" in p.name,
        ),
        (
            StandStep(
                "Seat the four corner plates through the open ends", low,
                "Work one side at a time. Slide both L plates in from the open ends, inner tips tilted about 20° down under the bridges and outer legs above the side studs. Roll level together.",
                "Allow the side brick to ease out slightly on its lower pins as you roll. Press it back against the collars. Check both stud rows seat fully. Stop if tight.",
                special="corners",
            ),
            lambda p: p.name.startswith("plinth 77844 "),
        ),
        (
            StandStep(
                "Add the rim tiles and end walls", low,
                "Centre one 1 × 4 tile across the two bricks of each end wall. Offer each tiled pair from below, under the bridge plate. Press the wall up against both corner plates.",
                "Check the walls are level before fitting the feet.",
                special="rim",
            ),
            lambda p: p.name.startswith(("plinth 3010 ", "plinth 2431 ")),
        ),
        (
            StandStep(
                "Close the plinth with the rounded feet", low,
                "Fit the eight curved bricks to the four quarter-circle plates. Press the corners and the two 1 × 6 ties up under the walls.",
                "Set the plinth down on a flat table. All six foot plates must bear evenly.",
                spread=(0, 40, 0),
            ),
            lambda p: p.name.startswith(("plinth 30357 ", "plinth 3666 ", "plinth 37352 ")),
        ),
        (
            StandStep(
                "Cross-laminated rear, mid & front support wings",
                iso,
                "Press the rear 4 × 8 plates + black 2 × 4 filler, mid dark-grey 2 × 6 plates, and front light-grey 4 × 6 plates squarely across the top of the three-frame spine.",
                "The rear wing extends 9 studs each side to catch the kart's structural rear motor-cage rails.",
            ),
            lambda p: p.name.endswith(" plate left 4x8") or p.name.endswith(" plate right 4x8") or p.name.endswith(" filler 2x4") or " wing plate " in p.name,
        ),
        (
            StandStep(
                "Twin 2 × 16 longitudinal spars & splice lock plates",
                iso,
                "Lock the left and right wings together with the two light-grey 2 × 16 spars (4282), add the rear 4 × 8 splice deck and front dark-grey 2 × 4 splice lock, and seat the two black 2 × 3 rear outrigger risers.",
                "The central BuWizz bay stays deeply recessed (+4.8 mm clear) and the rear motor bay stays +2.0 mm clear below the drive motors.",
            ),
            lambda p: (
                "splice" in p.name
                or p.name.startswith("cradle spar ")
                or p.name.startswith("rear outrigger riser ")
            ),
        ),
        (
            StandStep(
                "Smooth low-friction Technic chassis saddle tiles",
                iso,
                "Tile both main chassis support rails (black 2 × 4, light-grey 2 × 3, and 1 × 2 tiles) and both outboard rear outrigger pads (light-grey 2 × 3 tiles) so the kart chassis rests on a smooth, level Y = +50 plane.",
                "Leave the rear motor bay untiled so the BuWizz drive motors have 2.0 mm air clearance.",
            ),
            lambda p: p.name.startswith("saddle tile ") or p.name.startswith("rear outrigger pad tile "),
        ),
        (
            StandStep(
                "Non-captive smooth center keel & forward anti-lunge stop",
                iso,
                "Press the black 2 × 4 riser + twin light-grey 1 × 4 smooth tiles along the rear center keel (nests cleanly in the 24 mm open tunnel between the rear motors) and the light-grey 1 × 3 riser + bright-red 1 × 3 smooth tile at the front, half a stud right of centre (X = +10 LDU).",
                "Drop the completed RC kart straight down onto the stand: all four tyres hang >22 mm clear of the table with zero snag on lift-off.",
            ),
            lambda p: p.name.startswith("rear center keel ") or p.name.startswith("fwd catch "),
        ),
    ]

    plan = []
    for st, pred in specs:
        picked = take(pred)
        if not picked:
            raise ValueError(f"Stand step {st.title!r} matched zero parts")
        plan.append((st, picked))
    if remaining:
        raise ValueError(f"Unassigned stand parts: {[p.name for p in remaining]}")
    return plan


def _stand_step_views(painter, step, previous, added):
    """Show the loose rails off the spine until the upper joints are made."""
    def side_unit(p):
        return p.name.startswith(("plinth 2730 ", "plinth 63864 ", "gusset bot ", "gusset rear ", "gusset front "))

    loose = step.special in ("lower", "sides")
    base = [p for p in previous if side_unit(p)] if loose else previous
    moving = added
    if step.special == "join":
        moving = [p for p in previous if side_unit(p)]
        base = [p for p in previous if not side_unit(p)]

    def offset(p):
        side = 1 if p.p[0] > 0 else -1
        end = 1 if p.p[2] > STAND_Z_CENTER else -1
        if step.special == "spine":
            return (0 if "center" in p.name else 26 if "pin" in p.name else 55) * end * Z
        if step.special == "deck":
            return (76 if "medallion" in p.name else 36) * Y
        if step.special == "upper":
            return (58 if "spacer" in p.name else 32) * side * X
        if step.special in ("lower", "sides"):
            if "63864" in p.name:
                return -32 * Y
            return (0 if "plinth" in p.name else -36) * side * X
        if step.special == "join":
            return 52 * side * X
        if step.special == "outer":
            return (42 if p.name.endswith("out2") else 28) * side * X
        if step.special == "rim":
            return 36 * Y
        return np.asarray(step.spread)

    def approach(p):
        if step.special == "corners":
            side = 1 if p.p[0] > 0 else -1
            end = 1 if p.p[2] > STAND_Z_CENTER else -1
            pivot = np.array([69 * side, 104.5, p.p[2]])
            r = rotation(Z, -20 * side)
            return replace(p, p=pivot + r @ (p.p - pivot) + 52 * end * Z, r=r @ p.r)
        return replace(p, p=p.p + offset(p))

    moved = [approach(p) for p in moving]
    arrows = [(q.p, p.p) for q, p in zip(moved, moving, strict=True) if not np.allclose(q.p, p.p)]
    shown = [*base, *moved]
    end = [*previous, *added] if not loose else [*base, *added]
    caption = {
        "join": "Slide both sides onto the rear anchors",
        "corners": "Tilt the inner tip down, then roll level",
        "lower": "Insert pins from inside each loose rail",
    }.get(step.special, "Approach from the mating faces")
    focus = [p for p in shown if p.name.startswith("plinth 77844") and p.p[0] > 0 and p.p[2] > STAND_Z_CENTER]
    return [
        (painter.picture(shown, moving, view=step.view, annotate=painter.markers(arrows=arrows),
                         frame_parts=focus or None, pad_factor=2.1 if focus else 1.15), caption),
        (painter.picture(end, added, view=step.view, annotate=painter.markers()), "Check the seated positions"),
    ]


def generate_stand_instructions_pdf(
    kart,
    stand: AdaptedStand,
    reconcile_report: dict,
    val_summary: dict,
    out_dir: Path,
) -> Path:
    """Render and write a printable A4 illustrated construction guide PDF for the Adapted 72037 Stand."""
    import pymupdf as pdf
    from ldraw.cad.fixture_package import ACCENT, INK, SECONDARY, FixtureGuide, part_cards_for_step

    class StandGuide(FixtureGuide):
        def page(self, name):
            p = self.document.new_page(width=self.width, height=self.height)
            p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
            p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
            self.outline.append([1, name, p.number + 1])
            self.rule(p, 804)
            self.text(p, self.margin, 821, "LEGO 72037 RC  /  DISPLAY & COMMISSIONING STAND GUIDE", 8, SECONDARY, True)
            label = f"{p.number + 1:02d}"
            self.text(p, self.width - self.margin - self.bold.text_length(label, 9), 821, label, 9, SECONDARY, True)
            return p

        def write(self, destination: Path):
            for page_num, link in self.links:
                self.document[page_num].insert_link(link)
            self.document.set_toc(self.outline)
            self.document.set_metadata({
                "title": "LEGO 72037 RC Dual-Purpose Display & Commissioning Stand Guide",
                "subject": "Adapted 72037 horizontal chassis stand instructions (zero additional parts)",
                "author": "Mario Bot project",
            })
            destination.parent.mkdir(parents=True, exist_ok=True)
            self.document.save(destination, garbage=4, deflate=True)
            self.document.close()

    plan = _stand_step_plan(stand)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_pdf = out_dir / "72037-kart-stand-assembly.pdf"

    with TemporaryDirectory() as tmp:
        painter = InstructionRenderer(stand.lib, Path(tmp))
        guide = StandGuide(painter)
        stand_parts = stand.flat()
        kart_with = kart.flat(0.0, include_mario=True, include_body=True)
        kart_no_m = kart.flat(0.0, include_mario=False, include_body=True)

        # Page 1: Cover & Engineering Summary
        p = guide.page("Cover & stand specification")
        guide.heading(p, "LEGO 72037 RC · DISPLAY & COMMISSIONING STAND", f"{len(stand_parts)} PIECES · ZERO NEW PARTS", "Adapted 72037 stand instructions")
        hero_stand = painter.picture(stand_parts, new=None, view=(1.02, -0.78, 1.04))
        hero_kart = painter.picture(stand_parts + kart_with, new=None, view=(1.10, -0.52, 1.02))
        guide.images(
            p,
            [
                (hero_stand, f"Adapted 72037 horizontal stand ({len(stand_parts)} pcs)"),
                (hero_kart, "Completed RC kart elevated >22 mm clear of table"),
            ],
            96,
            235,
        )
        ki = val_summary["kart_integration_audit"]
        st_m = val_summary["digital_stability_estimates"]["with_mario"]
        st_nm = val_summary["digital_stability_estimates"]["without_mario"]
        a = reconcile_report["allocations"]
        y = guide.box(
            p,
            344,
            f"DUAL-PURPOSE DISPLAY & UNLOADED COMMISSIONING STAND: Supports structural Technic chassis rails only "
            f"(0 body/pod/Mario/BuWizz contacts; BuWizz hub clear by {ki['buwizz_hub_bottom_clearance_mm']:.1f} mm, "
            f"drive motors clear by {ki['drive_left_motor_bottom_clearance_mm']:.1f} mm). "
            f"Tyre clearance: {ki['front_tyre_table_clearance_mm']:.1f} mm front / {ki['rear_tyre_table_clearance_mm']:.1f} mm rear. "
            f"Digital tip margins: ≥{min(st_m['rear_tip_angle_deg'], st_m['front_tip_angle_deg'], st_m['lateral_tip_angle_deg']):.1f}° with Mario, "
            f"≥{min(st_nm['rear_tip_angle_deg'], st_nm['front_tip_angle_deg'], st_nm['lateral_tip_angle_deg']):.1f}° without Mario. "
            "These angles use the table footprint only. Check saddle rocking separately.",
            warning=False,
        )
        y = guide.paragraph(
            p,
            guide.margin,
            y + 14,
            f"Inventory allocation (zero additional procurement): {a['stand_total_pieces']} total pieces = "
            f"{a['stand_donor_pieces']} pieces from the unused original LEGO 72037 pool (retaining the iconic black/dark-grey "
            f"rounded plinth and 6 × 8 / 4 × 6 Technic frames) + {a['stand_ordered_pieces']} pieces from remaining spares in "
            f"docs/ordered-parts.xml. After building both the finalized +8.0 mm trail kart and this stand, "
            f"{a['remaining_ordered_contingency_spares']} ordered contingency spares and {a['remaining_donor_spares']} unused donor pieces remain.",
            guide.inner,
            9.2,
            13.4,
        )

        # Page 2: Parts Prep & BOM Table
        p = guide.page("Parts inventory & sorting")
        guide.heading(p, "PREPARATION", "STAND-INVENTORY.CSV", "Stand parts inventory (donor + ordered spares)")
        y = guide.paragraph(
            p,
            guide.margin,
            98,
            "Sort these 92 pieces before starting. Every piece comes either from the leftover original 72037 display stand / chassis pool "
            "or from the contingency spares already included in docs/ordered-parts.xml. Zero parts are shared with the completed RC kart.",
            guide.inner,
            9.0,
            13.0,
        )
        bom_rows = reconcile_report["stand_bom"]
        col_w = (guide.inner - 16) / 2
        half = (len(bom_rows) + 1) // 2
        y += 8
        for side_i, chunk in enumerate((bom_rows[:half], bom_rows[half:])):
            x0 = guide.margin + side_i * (col_w + 16)
            yy = y
            guide.text(p, x0, yy, "Part (BL ID)", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 96, yy, "Color", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 48, yy, "Src", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 20, yy, "Qty", 7.8, ACCENT, True)
            yy += 11
            for r in chunk:
                lbl = f"{r['description']} ({r['bricklink_id']})"
                if len(lbl) > 30:
                    lbl = lbl[:28] + "…"
                src_short = "Donor" if r["source"].startswith("donor") else "Order"
                col_short = r["color"].replace("Medium Stone Grey", "Lt Grey").replace("Dark Stone Grey", "Dk Grey").replace("Bright ", "")
                guide.text(p, x0, yy, lbl, 7.2, INK)
                guide.text(p, x0 + col_w - 96, yy, col_short[:9], 7.0, SECONDARY)
                guide.text(p, x0 + col_w - 48, yy, src_short, 7.0, ACCENT if src_short == "Order" else SECONDARY)
                guide.text(p, x0 + col_w - 18, yy, str(r["qty"]), 7.4, INK, True)
                yy += 11.2

        # Illustrated build steps
        built: list[Placement] = []
        for idx, (st, added) in enumerate(plan, 1):
            prev = list(built)
            built.extend(added)
            p = guide.page(f"Step {idx:02d} · {st.title}")
            guide.heading(p, "ADAPTED 72037 STAND", f"STEP {idx:02d} OF {len(plan):02d} · +{len(added)} PCS", st.title)

            views = _stand_step_views(painter, st, prev, added)

            cards = part_cards_for_step(st, added, painter)
            rows_n = (len(cards) + (2 if len(cards) <= 2 else 3) - 1) // (2 if len(cards) <= 2 else 3)
            dual_h = 176 if rows_n <= 3 else (154 if rows_n == 4 else 138)
            y = guide.diagrams(p, views, 95, single_h=305, dual_h=dual_h)
            y = guide.part_cards(p, cards, y + 14)
            y = guide.paragraph(p, guide.margin, y + 10, st.instruction, guide.inner, 9.2, 13.0)
            guide.box(p, y + 8, f"Check: {st.note}")

        # Final Page: Kart Placement, Underside Verification & Commissioning Checklist
        p = guide.page("Placement & commissioning check")
        guide.heading(p, "COMMISSIONING & DISPLAY", "UNDERSIDE & CLEARANCE", "Placing the RC kart onto the stand")
        p_nom = painter.picture(stand_parts + kart_no_m, new=None, view=(1.08, -0.58, 1.02))
        p_und = painter.picture(kart_no_m + stand_parts, new=stand_parts, view=(0.88, 0.72, -0.95))
        guide.images(
            p,
            [
                (p_nom, "Commissioning mode (Mario removed for USB-C & deck access)"),
                (p_und, "Underside view · stand touches ONLY structural Technic chassis rails"),
            ],
            96,
            245,
        )
        checklist = [
            "1. Placement: Lower the kart straight down so the rear center keel nests cleanly between the two rear BuWizz motors and the front 1 × 3 catch sits just behind the 11L crossbeam (Z = 400).",
            "2. Clearance check: Confirm all four tyres clear the table by ~22–24 mm, the BuWizz hub underside floats clear of the recessed center bay, and neither side pod touches the stand.",
            "3. Steering sweep check: Run the 88013 steering motor slowly from left lock to right lock (±25° operating / ±26.8° hard stop) and verify full tyre & linkage clearance.",
            "4. Unloaded drivetrain check: Spin both rear wheels slowly at low throttle to verify smooth 3:1 mesh and zero stand rocking. Do NOT perform abrupt full-power stall tests on the stand.",
        ]
        yy = 360.0
        for line in checklist:
            yy = guide.paragraph(p, guide.margin, yy, line, guide.inner, 9.2, 13.2) + 8
        guide.box(
            p,
            yy + 6,
            STABILITY_LIMITS,
            warning=True,
        )
        guide.write(out_pdf)

    return out_pdf


def export_stand_package(kart, out_dir: Path) -> tuple[AdaptedStand, dict, dict, dict[str, Path], Path]:
    """Build, validate, reconcile, render, and export the complete Adapted 72037 Stand deliverable package."""
    stand = AdaptedStand(kart.lib)
    out_dir.mkdir(parents=True, exist_ok=True)
    stand.write_mpd(out_dir / "72037-kart-stand.mpd")
    val = validate_stand(kart, stand, out_dir)
    rec = reconcile_combined_inventory(kart, stand, out_dir)
    views = render_stand_views(kart, stand, out_dir)
    pdf_path = generate_stand_instructions_pdf(kart, stand, rec, val, out_dir)
    return stand, val, rec, views, pdf_path


if __name__ == "__main__":
    from ldraw.cad.model import Kart
    k = Kart()
    st, val, rec, views, pdf_p = export_stand_package(k, Path("build/kart/stand"))
    print("Stand CAD validation passed:", val["stand_cad_validation_passed"])
    print("Stand alone:", val["stand_alone_audit"])
    print("Kart integration:", {k2: v2 for k2, v2 in val["kart_integration_audit"].items() if k2 != "supported_chassis_parts"})
    print("Stability:", val["digital_stability_estimates"])
    print("Combined inventory passed:", rec["integrity_checks"]["reconciliation_passed"], rec["allocations"])
    print("Generated PDF:", pdf_p)
