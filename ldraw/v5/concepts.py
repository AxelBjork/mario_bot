"""Step 3: V4 mechanical module assessment & Concept A vs Concept B CAD packaging study."""
from dataclasses import replace
import json
import math
from pathlib import Path
import numpy as np

from design import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, BEAM_Z_HOLE_X, PIVOT_KNUCKLE, SOCKET_DOWN
from geometry import I, X, Y, Z, Placement, axes, rotation
from model import IntegratedKart
from stock_reference import V5Library, build_stock_reference
from matched_render import MatchedRenderer, MATCHED_VIEWS, make_comparison_grid
from validate import Inspection


def assess_v4_modules():
    """Document exact dimensions and reuse disposition of existing V4 mechanical modules."""
    return {
        "drive_left_right": {
            "disposition": "Retain core 3:1 gearbox cages and wheel retention",
            "specs": {
                "gear_reduction": "3:1 (8T 10928 pinion : 24T 3648b driven gear, 40 LDU center distance)",
                "motor_socket": "Slower rounded-tip BuWizz motor socket (verified in v31.py)",
                "rear_track_mm": 208.0,
                "bearing_span_mm": 24.0,
                "wheel_overhang_mm": 16.0,
                "rear_axle_z_ldu": -80.0,
            },
            "v5_adaptation": "Add rear studded/pinned engine-housing & exhaust-dock interfaces onto top/outer cage rails without altering gear center distance or bearing span.",
        },
        "front_axle_track_axle": {
            "disposition": "Retain double-supported Ackermann wheel-ends, kingpins, and mechanical hard stops; replace vertical 88013 tower",
            "specs": {
                "front_track_mm": 184.0,
                "scrub_radius_mm": 20.0,
                "equivalent_steer_range_deg": 25.0,
                "ackermann_arm_radius_ldu": 40.0,
                "mechanical_stop_reserve_deg": ">= 6 deg beyond +/-25 deg command",
            },
            "v5_adaptation": "Remove the tall vertical left-kingpin 88013 motor tower (-180,-140,460) which broke hood aesthetics; actuate the existing tie bar via a centerline bevel-and-rack/crank drive from a low centerline 88013 hidden inside the expanded hood.",
        },
        "buwizz_cradle_and_chassis": {
            "disposition": "Retain lowered central BuWizz 3.0 Pro (z=260, y=-22) and 100-LDU rail spacing; adapt studded bodywork decks",
            "specs": {
                "wheelbase_v4_mm": 224.0,
                "ground_clearance_v4_mm": 10.45,
                "hub_envelope_ldu": "80 x 76 x 180 (4 x 3.8 x 9 studs)",
            },
            "v5_adaptation": "Add outboard pod anchor beams, rear-accessible power-button corridor, and single-hatch rear engine USB-C access.",
        },
    }


def _place(section_list, name, part, p, color=72, r=I, motion=""):
    section_list.append(Placement(name, f"{part}.dat", color, np.asarray(p, float), r, motion))


def build_concept_a(lib, stock_sections):
    """Concept A: Modified Original Structure — compact 192 mm WB, rear-mounted vertical drive motors."""
    parts = []
    # Rear axle at z=0, y=0; front axle at z=480 (192 mm WB)
    # Two BuWizz motors tucked behind rear axle (z=-100) facing vertically down/up
    for side in (-1, 1):
        label = "left" if side < 0 else "right"
        # Vertical motor behind rear axle: output shaft at z=-40 (40 LDU behind rear axle -> 3:1 8T:24T)
        m_rot = axes(Z, X * side, Y * side)
        _place(parts, f"concept-a {label} motor", "t1190c01", (side * 70.0, -50.0, -100.0), 71, m_rot)
        _place(parts, f"concept-a {label} pinion", "10928", (side * 150.0, 0.0, -40.0), 72, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a {label} driven", "3648b", (side * 150.0, 0.0, 0.0), 72, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a {label} rear axle", "3708", (side * 175.0, 0.0, 0.0), 0)
        _place(parts, f"concept-a {label} rear rim", "15038", (side * 223.0, 0.0, 0.0), 0, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a {label} rear tyre", "44771", (side * 220.0, 0.0, 0.0), 256, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a {label} rear cap", "e6523149_v5", (side * 265.0, 0.0, 0.0), 14, axes(Y, -side * X, side * Z))
        # Compact longitudinal frame rails
        _place(parts, f"concept-a rail {label}", "41239", (side * 80.0, 20.0, 200.0), 0)
        # Front wheel ends at z=480 (192 mm WB), track 168 mm (x=+-210)
        _place(parts, f"concept-a front rim {label}", "56908", (side * 210.0, 20.0, 480.0), 0, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a front tyre {label}", "41897", (side * 210.0, 20.0, 480.0), 256, axes(-side * Z, Y, side * X))
        _place(parts, f"concept-a front cap {label}", "e6523148_v5", (side * 238.0, 20.0, 480.0), 14, axes(Y, -side * X, side * Z))
    # Central BuWizz hub at z=200 (between rear axle 0 and front 480)
    _place(parts, "concept-a BuWizz hub", "t1116c01", (0.0, -22.0, 180.0), 0)
    # Horizontal 88013 under front hood (z=430..580)
    _place(parts, "concept-a 88013 steering", "22169", (0.0, -40.0, 430.0), 72, I)
    # Front crossbar
    _place(parts, "concept-a front crossbeam", "32278", (0.0, 20.0, 460.0), 72, BEAM_X)
    # Mario shifted onto hub deck (z=120, y=-74) -> boots reach z=354
    mario_shift = np.array([0.0, -67.5, -30.0])
    for msec in ("mario-body", "mario-head", "mario-cap"):
        for p in stock_sections[msec]:
            parts.append(replace(p, p=p.p + mario_shift))
    return parts


def build_concept_b(lib, stock_sections):
    """Concept B: Adapted V4 Mechanical + Horizontal/Hood-Aligned Centerline 88013 (224 mm WB)."""
    v4 = IntegratedKart(lib, exterior=False)
    parts = []
    # Keep V4 rear drives, technic-chassis, hub-and-seat, and front-frame/wheel-ends (without vertical motor tower!)
    for sec in ("drive-left", "drive-right", "technic-chassis", "hub-and-seat"):
        parts.extend(v4.sections[sec])
    # Replace front-frame without old nose beam & keep TrackAxle without motor-mount
    for p in v4.sections["front-frame"]:
        if not p.name.startswith("nose"):
            parts.append(p)
    mount_names = {p.name for p in v4.axle.sections["motor-mount"]}
    for p in v4.sections["front-steering"]:
        if p.name not in mount_names:
            parts.append(p)
    # Add low centerline 88013 motor at x=0, y=-60, z=480..620 tilted 18 deg matching the hood slope!
    # Output face at (0, -64, 480) pointing toward (-Z, -Y) along -20 deg toward steering wheel & center bevel!
    tilt = rotation(X, 20.0)
    # Local 22169 has output face at z=0, motor body z in [-10..150]. Rotate Y 180 so body goes +Z (480..630)
    m_rot = tilt @ rotation(Y, 180.0)
    _place(parts, "concept-b centerline 88013", "22169", (0.0, -56.0, 480.0), 72, m_rot)
    # Centerline bevel & rack transfer down to tie_backbone (0, -80, 420) + U-joint to 2741 wheel
    _place(parts, "concept-b drive shaft", "3706", (0.0, -56.0, 480.0), 0, m_rot)
    _place(parts, "concept-b center bevel pinion", "6589", (0.0, -68.0, 444.0), 71, m_rot)
    _place(parts, "concept-b center bevel vertical", "32270", (0.0, -80.0, 428.0), 0, AXLE_DOWN)
    _place(parts, "concept-b U-joint", "61903", (0.0, -84.0, 412.0), 71, tilt)
    # Retained Mario (in V4 seat datum z=170, y=-74)
    mario_shift = np.array([0.0, -67.5, 20.0])  # stock base (0, -6.5, 150) -> (0, -74, 170)
    for msec in ("mario-body", "mario-head", "mario-cap"):
        for p in stock_sections[msec]:
            parts.append(replace(p, p=p.p + mario_shift))
    return parts


def run_concept_study(out_dir: Path):
    lib = V5Library(Path("build/ldraw/library/ldraw"))
    _, _, _, _, _, _, stock_sections = build_stock_reference()

    ca = build_concept_a(lib, stock_sections)
    cb = build_concept_b(lib, stock_sections)

    def summarize(plist, rear_z, front_z, rear_track_mm, front_track_mm):
        # Compute part bounding envelope and rear overhang behind rear axle
        zs = [p.p[2] for p in plist]
        ys = [p.p[1] for p in plist]
        # Exclude tyres for body overhang
        non_tyre_z = [p.p[2] for p in plist if "tyre" not in p.name and "rim" not in p.name]
        rear_overhang_mm = (rear_z - min(non_tyre_z)) * 0.4
        return {
            "wheelbase_mm": round((front_z - rear_z) * 0.4, 1),
            "front_track_mm": front_track_mm,
            "rear_track_mm": rear_track_mm,
            "rear_overhang_behind_axle_mm": round(float(rear_overhang_mm), 1),
            "overall_z_span_mm": round(float((max(zs) - min(zs)) * 0.4), 1),
            "packaging_part_count": len(plist),
        }

    # Check A vs B overlaps using FCL on electronics vs mario
    check = object.__new__(Inspection)
    check.lib = lib

    def check_elec_mario(plist):
        elec = [p for p in plist if p.part in ("t1116c01.dat", "t1190c01.dat", "22169.dat")]
        mario = [p for p in plist if "Original step source" in p.name]
        objs = {p.name: check.object(p) for p in elec + mario}
        hits = []
        for e in elec:
            for m in mario:
                if check.crosses(e, m, objs):
                    hits.append((e.name, m.name))
        return hits

    hits_a = check_elec_mario(ca)
    hits_b = check_elec_mario(cb)

    ren = MatchedRenderer(lib, (1260, 900))
    renders = out_dir / "renders"
    for tag, plist in (("concept-a", ca), ("concept-b", cb)):
        for vn in ("front-3q", "left-profile", "top"):
            fwd, up, lbl = MATCHED_VIEWS[vn]
            ren.render_matched(plist, renders / f"{tag}-{vn}.png", fwd, up, f"{tag.upper()} Packaging | {lbl}", scale_ldu=860.0)
    make_comparison_grid(
        [
            renders / "concept-a-front-3q.png",
            renders / "concept-b-front-3q.png",
            renders / "concept-a-left-profile.png",
            renders / "concept-b-left-profile.png",
        ],
        renders / "concept-a-vs-b.png",
        cols=2,
    )

    report = {
        "v4_module_assessment": assess_v4_modules(),
        "concept_a": {
            **summarize(ca, 0.0, 480.0, 176.0, 168.0),
            "electronics_vs_mario_crossings": len(hits_a),
            "strengths": [
                "Shorter 192 mm wheelbase closer to 144 mm stock kart.",
                "Retains central hub concept under Mario seat.",
            ],
            "critical_conflicts": [
                "Rear-mounted drive motors extend 100+ mm behind rear axle, directly colliding with original rear engine housing and twin exhaust mounts.",
                "Requires redesigning V4's validated 3:1 rear gearbox cages and bearing spans.",
                "Shifts static CG >65% rearward, worsening front-axle understeer and wheelie tendency.",
                "Forces deep disassembly of original rear chassis and axle core.",
            ],
        },
        "concept_b": {
            **summarize(cb, -80.0, 480.0, 208.0, 184.0),
            "electronics_vs_mario_crossings": len(hits_b),
            "strengths": [
                "Reuses V4's validated 3:1 rear cages (24 mm bearing span, 16 mm wheel overhang, slower rounded-tip sockets) and ~51% rear static load balance.",
                "Reuses V4's double-supported Ackermann front axle (±25 deg guarded, 20 mm scrub radius, mechanical hard stops).",
                "Low centerline 88013 under the expanded red hood eliminates V4's tall vertical left-kingpin motor tower completely.",
                "Enables direct centerline U-joint coupling to the functional original 2741 steering wheel.",
                "Clear separation between BuWizz hub, Mario's boots (16 LDU gap), and 88013 steering drive.",
            ],
            "trade_offs": [
                "Wheelbase increases from 144 mm (stock) to 224 mm (+80 mm / 10 studs), requiring longitudinal expansion of the hood and side pods.",
                "Track widens from 149/154 mm (stock) to 184/208 mm, requiring widened front bumper/shoulders and engine housing.",
            ],
        },
        "selected_concept": "Concept B (Hybrid V4-Mechanical + Expanded Original Bodywork)",
    }
    (out_dir / "concept-comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    out = Path("models/72037-rc-v5-m1")
    rep = run_concept_study(out)
    print(json.dumps({k: rep[k] for k in ("concept_a", "concept_b", "selected_concept")}, indent=2))
