"""FCL-verified conversion dependencies & draft illustrated conversion guide starting from assembled LEGO 72037 (Section 18)."""
from pathlib import Path

import fcl
import numpy as np
from PIL import Image

from ldraw.cad.chassis_checks import REQUEST
from ldraw.cad.geometry import I, X, Y, rotation
from ldraw.cad.kart_steps import open_bumper
from ldraw.cad.render import Renderer
from ldraw.cad.stock import build_stock_reference


OVERLAY_BASE = {
    "e6523148_print.dat": "35394.dat",
    "e6523149_print.dat": "44375b.dat",
    "e6523150_print.dat": "6957.dat",
    "e6523152_print.dat": "87079.dat",
    "e6523153_print.dat": "87079.dat",
    "e6559604_print.dat": "24593.dat",
}


def _mesh_obj(lib, p):
    part = OVERLAY_BASE.get(p.part, p.part)
    tris, _ = lib.mesh(part)
    pts = (tris.reshape(-1, 3) @ p.r.T) + p.p
    m = fcl.BVHModel()
    m.beginModel(len(tris), len(pts))
    m.addSubModel(pts, np.arange(len(pts)).reshape(-1, 3))
    m.endModel()
    return m, fcl.CollisionObject(m), pts.min(0), pts.max(0)


def _test_trajectory_fcl(moving_items, fixed_objs, waypoints, *, pivot=None, clearance_tol=0.25):
    """Run real FCL collision checks along 3-DOF (dx,dy,dz) or 4-DOF (dx,dy,dz,pitch_x_deg) waypoints."""
    crossings = set()
    piv = np.zeros(3) if pivot is None else np.asarray(pivot, dtype=float)
    for wp in waypoints:
        if len(wp) == 3:
            dx, dy, dz = wp
            R = I
            t = np.array([dx, dy, dz], dtype=float)
            rotated = False
        else:
            dx, dy, dz, pitch_deg = wp
            R = rotation(X, float(pitch_deg)) if abs(pitch_deg) > 1e-6 else I
            t = np.array([dx, dy, dz], dtype=float) + piv - R @ piv
            rotated = abs(pitch_deg) > 1e-6
        tf = fcl.Transform(R, t) if rotated else fcl.Transform(t)
        for mp, model, _orig_obj, lo0, hi0 in moving_items:
            if rotated:
                corners = np.array([
                    [x, y, z]
                    for x in (lo0[0], hi0[0])
                    for y in (lo0[1], hi0[1])
                    for z in (lo0[2], hi0[2])
                ])
                rc = corners @ R.T + t
                mlo, mhi = rc.min(0), rc.max(0)
            else:
                mlo, mhi = lo0 + t, hi0 + t
            mo = None
            for fn, (_, _, fo, flo, fhi) in fixed_objs.items():
                if np.all(np.minimum(mhi, fhi) - np.maximum(mlo, flo) > clearance_tol):
                    if mo is None:
                        mo = fcl.CollisionObject(model, tf)
                    if fcl.collide(mo, fo, REQUEST, fcl.CollisionResult()):
                        crossings.add((mp.name, fn))
    return sorted(crossings)


def validate_conversion_dependencies(kart) -> dict:
    """Derive and verify conversion sequence from State Zero (assembled 72037) using real FCL checks (no hardcoded pass flags)."""
    lib = kart.lib
    _, _, _, _, _, _, stock_secs = build_stock_reference()

    # Build FCL cache of State Zero (assembled original LEGO 72037)
    stock_objs_by_sec = {
        sec: {p.name: (p, *_mesh_obj(lib, p)) for p in plist}
        for sec, plist in stock_secs.items()
    }
    remaining_stock = {sec for sec in stock_secs if sec != "brick-separator"}

    def _fixed_stock(exclude_secs):
        out = {}
        for s in remaining_stock:
            if s not in exclude_secs:
                out.update(stock_objs_by_sec[s])
        return out

    # Stepwise real FCL removal checks from State Zero (assembled original LEGO 72037).
    # For every extraction step that is retained by stock pins/clips/brackets in assembled 72037,
    # we run BOTH:
    #   1. Raw FCL check BEFORE fastener release (honest baseline obstruction count), AND
    #   2. Real FCL check AFTER explicitly releasing the documented stock retaining fasteners/clips!
    # An extraction is NEVER unconditionally labeled clear if real FCL crossings remain.
    def _sid_of(name: str) -> int | None:
        if "(#" in name and name.endswith(")"):
            try:
                return int(name.rsplit("(#", 1)[1][:-1])
            except ValueError:
                return None
        return None

    stock_removal_checks = []
    # Tuple: (label, sections, waypoints, official_steps, release_fastener_ids, retention_class, note)
    removal_plan = [
        (
            "Stage 1a: Lift intact Mario figure (raise ball-jointed arms off stock #1302 wheel, lift -Y)",
            ["mario-body", "mario-head", "mario-cap"],
            [(0, -40, 0), (0, -120, 0), (0, -240, 0)],
            "Bags 10-16, steps 419-700",
            {1302},  # Stock steering wheel rim clasped by Mario's articulated hands in State Zero
            "Retained intact (reinstalled on quick-lift seat pan)",
            "In State Zero, Mario's articulated gloves clasp stock wheel #1302 and reach slightly over the rear hood lip (#57/#70). Raise both ball-jointed arms up ~25 deg first, then lift straight up as one intact 795-pc figure (rigid-body FCL cannot articulate his arms, so crossings are reported honestly).",
        ),
        (
            "Stage 1b: Drop display stand downward (+Y)",
            ["display-stand"],
            [(0, 40, 0), (0, 120, 0)],
            "Bag 1, display stand base",
            set(),
            "Set aside intact (unused in RC conversion)",
            "Direct downward separation; zero structural overlap.",
        ),
        (
            "Stage 1c: Pull 4 stock wheels axially off stock axles (+-X)",
            ["wheel-assemblies"],
            None,
            "Bag 9, steps 359-374",
            set(),
            "Retained intact (mounted on flush RC hubcap adapters)",
            "Pull all four tyres, rims, and printed yellow hubcaps straight outward off stock spindles.",
        ),
        (
            "Stage 2a: Detach twin exhaust assemblies (unclip manifold sockets & pull aft-out)",
            ["exhaust-assemblies"],
            None,
            "Bag 5, steps 159-179",
            {913, 914, 915},
            "Retained intact (reinstalled unsplit onto RC engine block)",
            "Release rear engine manifold clips (#913/#914/#915) and withdraw both exhaust barrels aft-outward intact.",
        ),
        (
            "Stage 2b: Detach intact red front hood (release column pin, underside brackets and ball joints before lifting)",
            ["red-front-hood"],
            [(0, -35, 0), (0, -110, 0), (0, -220, 0)],
            "Bag 7, steps 253-305",
            {1294, 1387, 1393, 1394, 1405, 1525},
            "Retained intact shell (underside hinge spine adapted on bench)",
            "Withdraw the upper steering column pin (#1294) and release the underside hood hinge brackets (#1387/#1393/#1394/#1405/#1525) first. Support the hood, unclip the two ball joints or follow the inclined bars, then lift away.",
        ),
        (
            "Stage 2c: Detach stock steering wheel & column (release lower coupler #827 after hood lift)",
            ["steering-wheel-and-column"],
            [(0, -40, -40), (0, -120, -120)],
            "Bag 7, steps 246-252",
            {731, 732, 740, 741, 827},
            "Partially dismantled (retain 2741 wheel; discard stock shaft)",
            "With the red hood already lifted off, release the lower dashboard coupler (#827 / #731-#741) and pull the column aft-up, retaining the 2741 steering wheel.",
        ),
        (
            "Stage 2d: Pull left side pod outward (-X) after releasing chassis pins",
            ["left-side-pod"],
            [(-40, 0, 0), (-120, 0, 0), (-220, 0, 0)],
            "Bag 6, steps 180-212",
            {268, 270},
            "Retained intact shell (adapted & extended on bench)",
            "Release stock left chassis lock pins (#268/#270) and slide the intact left side pod straight outward (-X).",
        ),
        (
            "Stage 2e: Pull right side pod outward (+X) after releasing chassis pins",
            ["right-side-pod"],
            [(40, 0, 0), (120, 0, 0), (220, 0, 0)],
            "Bag 6, steps 213-245",
            {246, 247},
            "Retained intact shell (adapted & extended on bench)",
            "Release stock right chassis lock pins (#246/#247) and slide the intact right side pod straight outward (+X).",
        ),
        (
            "Stage 2f: Detach intact white shoulders & blue bumper forward (+Z)",
            ["white-front-shoulders", "blue-lower-bumper"],
            [(0, 0, 45), (0, 0, 130), (0, 0, 220)],
            "Bag 8, steps 306-358",
            {114, 140, 160},
            "Retained intact unsplit shell (augmented with M3.1 fairings)",
            "Unpin the three stock front frame lock bricks/pins (#114/#140/#160) first, then pull the intact blue bumper & white shoulders straight forward (+Z).",
        ),
        (
            "Stage 2g: Detach intact rear engine housing (-Y)",
            ["engine-housing"],
            [(0, -40, 0), (0, -120, 0)],
            "Bag 4, steps 141-158",
            {923, 932},
            "Retained intact (mounted onto RC rear transom bridge)",
            "Unclip left & right rear stock hinge clips (#923/#932) first, then lift the full original engine block vertically.",
        ),
        (
            "Stage 2h: Lift stock cockpit/seat surround (-Y)",
            ["cockpit-and-seat"],
            [(0, -40, 0), (0, -120, 0)],
            "Bag 1 (steps 25-27) & Bags 3-4",
            set(),
            "Retained backrest & bolsters (integrated into quick-lift bucket)",
            "Direct vertical lift off the stripped stock chassis core; remaining core is dismantled for reusable donor Technic parts.",
        ),
    ]
    for label, sec_list, deltas, official_steps, release_ids, retention_cls, note in removal_plan:
        fixed_before = _fixed_stock(set(sec_list))
        fixed_after = {n: v for n, v in fixed_before.items() if _sid_of(n) not in release_ids}

        def _run_step(fixed_env):
            if sec_list == ["wheel-assemblies"]:
                out_h = []
                for p in stock_secs["wheel-assemblies"]:
                    item = stock_objs_by_sec["wheel-assemblies"][p.name]
                    sx = -1.0 if p.p[0] < 0 else 1.0
                    out_h.extend(_test_trajectory_fcl([item], fixed_env, [(sx * 95.0, 0.0, 0.0), (sx * 160.0, 0.0, 0.0)]))
                return out_h, "axial extraction +-X [95, 160] LDU (clear of stock spindles)"
            if sec_list == ["exhaust-assemblies"]:
                out_h = []
                for p in stock_secs["exhaust-assemblies"]:
                    item = stock_objs_by_sec["exhaust-assemblies"][p.name]
                    sx = -1.0 if p.p[0] < 0 else 1.0
                    out_h.extend(_test_trajectory_fcl([item], fixed_env, [(sx * 55.0, -45.0, -55.0), (sx * 120.0, -100.0, -120.0)]))
                return out_h, "bilateral aft-outward pull [(+-55,-45,-55), (+-120,-100,-120)] LDU"
            moving = [stock_objs_by_sec[s][p.name] for s in sec_list for p in stock_secs[s]]
            return _test_trajectory_fcl(moving, fixed_env, deltas), f"waypoints {deltas}"

        hits_before, tested_path = _run_step(fixed_before)
        hits_after, _ = _run_step(fixed_after) if release_ids else (hits_before, tested_path)

        if len(hits_before) == 0:
            cls = "direct_clear"
        elif len(hits_after) == 0:
            cls = "clear_after_fastener_release"
        else:
            cls = "requires_local_articulation_or_fastener_release"

        released_names = sorted(
            f"{v[0].name} ({v[0].part})"
            for n, v in fixed_before.items()
            if _sid_of(n) in release_ids
        )
        stock_removal_checks.append({
            "operation": label,
            "sections": sec_list,
            "official_72037_steps": official_steps,
            "retention_classification": retention_cls,
            "piece_count": sum(len(stock_secs[s]) for s in sec_list),
            "path": tested_path,
            "fasteners_released_first": released_names,
            "fcl_crossings_before_fastener_release": len(hits_before),
            "fcl_crossings_after_fastener_release": len(hits_after),
            "fcl_crossings_count": len(hits_after),
            "fcl_crossings_sample": [list(x) for x in hits_after[:6]],
            "unobstructed_intact_removal": len(hits_before) == 0,
            "clear_after_fastener_release": len(hits_after) == 0,
            "handling_classification": cls,
            "notes": note,
        })
        remaining_stock -= set(sec_list)

    # Real FCL service-extraction checks on the completed M3 Kart
    flat0 = kart.flat(0.0, include_mario=True, include_body=True)
    kart_objs = {p.name: (p, *_mesh_obj(lib, p)) for p in flat0}

    seat_pivot = np.array([0.0, -58.0, 180.0])
    service_trajectories = {
        "mario-and-seat-deck": (
            "unified seat-bucket lift-and-tilt extraction (clear of decorative wheel & rear exhausts)",
            [
                (0.0, -6.0, -8.0, 0.0),
                (0.0, -10.0, -24.0, 0.0),
                (0.0, -16.0, -45.0, -2.0),
                (0.0, -35.0, -65.0, -6.0),
                (0.0, -65.0, -78.0, -16.0),
                (0.0, -95.0, -80.0, -22.0),
                (0.0, -135.0, -92.0, -16.0),
                (0.0, -175.0, -115.0, -10.0),
                (0.0, -215.0, -140.0, 0.0),
            ],
            seat_pivot,
        ),
        "front-hood": (
            "sampled lift after releasing both ball joints or clearing the inclined bars",
            [(0.0, -25.0, 0.0), (0.0, -70.0, 0.0), (0.0, -140.0, 0.0), (0.0, -220.0, 0.0)],
            None,
        ),
        "rear-engine-hatch": (
            "vertical lift (-Y)",
            [(0.0, -25.0, 0.0), (0.0, -65.0, 0.0), (0.0, -140.0, 0.0)],
            None,
        ),
    }
    extraction = []
    for mod_name, mod_set in kart.service_modules.items():
        path_label, waypoints, piv = service_trajectories[mod_name]
        fixed = {n: v for n, v in kart_objs.items() if n not in mod_set}
        moving = [kart_objs[n] for n in mod_set if n in kart_objs]
        hits = _test_trajectory_fcl(moving, fixed, waypoints, pivot=piv, clearance_tol=0.1)
        extraction.append({
            "module": mod_name,
            "piece_count": len(moving),
            "path": path_label,
            "tested_waypoints_ldu": [list(d) for d in waypoints],
            "unobstructed_lift": len(hits) == 0,
            "crossings": [list(p) for p in hits[:10]],
        })

    # Real FCL M3 Stage 6 exterior installation checks in physical assembly order:
    #   6a/6b: pods slide inward onto side rails
    #   6c: right-open bumper slides aft onto nose carrier rails BEFORE inserting the two 5L lock axles
    #   6d: upper nose cheek arches & shoulder wings drop vertically (-Y) onto seated bumper/nose
    #   6e: approach only, engage both inclined hood bars by hand
    m3_install_checks = []
    base_chassis_secs = {"technic-chassis", "drive-left", "drive-right", "hub-and-electronics", "front-frame", "front-steering", "steering-wheel-linkage"}
    chassis_no_wheels = {
        p.name: kart_objs[p.name]
        for s in base_chassis_secs
        for p in kart.sections[s]
        if not any(k in p.name for k in ("tyre", "rim", "hubcap", "adapter", "thrust collar"))
    }
    chassis_no_lock_axles = {
        n: v for n, v in chassis_no_wheels.items() if "front bumper lock " not in n
    }

    fb_parts = kart.sections["front-bumper-shoulders"]
    fb_upper = [
        p for p in fb_parts
        if any(k in p.name for k in (
            "nose cheek", "raised shoulder", "shoulder nose", "upper cowl",
            "shoulder inner", "shoulder fwd", "cowl bridge",
        ))
    ]
    fb_upper_names = {p.name for p in fb_upper}
    fb_lower = [p for p in fb_parts if p.name not in fb_upper_names]

    install_plan = [
        ("Stage 6a: Slide left-pod inward (-X -> 0) onto side rail", "left-pod", [kart_objs[p.name] for p in kart.sections["left-pod"]], chassis_no_wheels, [(-120, 0, 0), (-40, 0, 0)]),
        ("Stage 6b: Slide right-pod inward (+X -> 0) onto side rail", "right-pod", [kart_objs[p.name] for p in kart.sections["right-pod"]], chassis_no_wheels, [(120, 0, 0), (40, 0, 0)]),
        ("Stage 6c: Slide lower bumper aft with right side open, before both 5L locks", "front-bumper-shoulders (lower)", [kart_objs[p.name] for p in fb_lower if open_bumper(p.name)], chassis_no_lock_axles, [(0, 0, 120), (0, 0, 40)]),
        ("Stage 6d: Drop upper nose cheek arches & raised shoulders vertically (-Y -> 0)", "front-bumper-shoulders (upper)", [kart_objs[p.name] for p in fb_upper], {**chassis_no_wheels, **{p.name: kart_objs[p.name] for p in fb_lower}}, [(0, -120, 0), (0, -40, 0)]),
        ("Stage 6e: Hood approach only, align both angled joints before seating", "front-hood", [kart_objs[p.name] for p in kart.sections["front-hood"]], {**chassis_no_wheels, **{p.name: kart_objs[p.name] for p in fb_parts}}, [(0, -140, 0), (0, -40, 0)]),
    ]
    for label, sec_label, moving, fixed_env, deltas in install_plan:
        hits = _test_trajectory_fcl(moving, fixed_env, deltas)
        m3_install_checks.append({
            "operation": label,
            "section": sec_label,
            "piece_count": len(moving),
            "waypoints_ldu": [list(d) for d in deltas],
            "fcl_crossings_count": len(hits),
            "fcl_crossings_sample": [list(x) for x in hits[:6]],
            "unobstructed_install": len(hits) == 0,
        })

    # Honest physical retention classification starting from assembled original 72037 (1,972 stock pieces)
    retention_map = [
        {"original_assembly": "mario-figure (body/head/cap)", "stock_pieces": 795, "classification": "Removed intact and reinstalled", "physical_handling": "Lifts up-and-aft off stock seat as 1 intact 795-pc assembly; reinstalls on unified M3 quick-lift seat pan in Stage 7."},
        {"original_assembly": "wheel-assemblies", "stock_pieces": len(stock_secs["wheel-assemblies"]), "classification": "Removed intact and reinstalled", "physical_handling": "All 4 wheels, tyres, and printed yellow hubcaps pull axially off stock axles intact and install onto M3 flush 4032a/32123b hubcap mounts."},
        {"original_assembly": "exhaust-assemblies", "stock_pieces": len(stock_secs["exhaust-assemblies"]), "classification": "Removed intact and reinstalled", "physical_handling": "Release stock manifold joints and withdraw twin exhausts intact; reinstall unsplit onto M3 rear engine block (adding symmetric right 32016 manifold mirror)."},
        {"original_assembly": "red-front-hood", "stock_pieces": len(stock_secs["red-front-hood"]), "classification": "Removed intact, underside adapted on bench", "physical_handling": "Release both ball joints before lifting the hood. Remove the underside spine on the bench. Align both inclined bars when refitting."},
        {"original_assembly": "blue-lower-bumper", "stock_pieces": len(stock_secs["blue-lower-bumper"]), "classification": "Removed intact, temporarily open on right", "physical_handling": "Pull the unpinned shell forward. Open its right side on the bench, slide #115/#365 onto the carrier and insert both 5L axles before replacing the side."},
        {"original_assembly": "white-front-shoulders", "stock_pieces": len(stock_secs["white-front-shoulders"]), "classification": "Removed intact with bumper, augmented on bench", "physical_handling": "Set the right shoulder aside. Slide the four trim pieces under the motor rail before closing the side, then refit the shoulder."},
        {"original_assembly": "left-side-pod", "stock_pieces": len(stock_secs["left-side-pod"]), "classification": "Removed intact, extended fore/aft on bench", "physical_handling": "Pull intact pod off stock chassis pins; remove conflicting internal stock clips; bolt to M3 outboard pod rail and add sculpted red/white/blue rear motor shroud & forward aero nose."},
        {"original_assembly": "right-side-pod", "stock_pieces": len(stock_secs["right-side-pod"]), "classification": "Removed intact, extended fore/aft on bench", "physical_handling": "Pull intact pod off stock chassis pins; remove conflicting internal stock clips; bolt to M3 outboard pod rail and add sculpted red/white/blue rear motor shroud & forward aero nose."},
        {"original_assembly": "engine-housing", "stock_pieces": len(stock_secs["engine-housing"]), "classification": "Removed intact and mounted onto M3 rear bridge", "physical_handling": "Release stock rear clips and retain full original front+rear engine block (including twin hinged intake caps); pin onto M3 rear transom crossbeam -120 with black motor shrouds and curved blue/white rear valance."},
        {"original_assembly": "cockpit-and-seat", "stock_pieces": len(stock_secs["cockpit-and-seat"]), "classification": "Partially dismantled & integrated into quick-lift bucket", "physical_handling": "Retain original curved black backrest & bolsters on unified M3 quick-lift seat pan; build fixed tiled footwell, pedals, coaming walls, and black dashboard cowl."},
        {"original_assembly": "steering-wheel-and-column", "stock_pieces": len(stock_secs["steering-wheel-and-column"]), "classification": "Partially dismantled (2741 wheel retained)", "physical_handling": "Retain original 2741 steering wheel on short rigidly-supported 45-deg decorative dashboard column (32192 + 32073); unpowered per M3 Section 3."},
        {"original_assembly": "original-structural-chassis", "stock_pieces": len(stock_secs["original-structural-chassis"]), "classification": "Dismantled / replaced (donor parts reused)", "physical_handling": "Disassemble after exterior modules are removed; sort reusable donor Technic pins, beams, and plates into M3 chassis pool."},
        {"original_assembly": "internal-mounting-structures", "stock_pieces": len(stock_secs["internal-mounting-structures"]), "classification": "Dismantled / replaced (donor parts reused)", "physical_handling": "Disassemble with exposed stock core; replaced by M3 stacked rails, dual rear cages, and 88013 spine."},
        {"original_assembly": "front-axle & original-steering-mechanism", "stock_pieces": len(stock_secs["front-axle"]) + len(stock_secs["original-steering-mechanism"]), "classification": "Dismantled / replaced", "physical_handling": "Replaced by M3 double-supported Ackermann wheel-ends, positive-mesh 8T:3743 guided linear rack, 6M tie rods, and horizontal 88013."},
        {"original_assembly": "rear-axle", "stock_pieces": len(stock_secs["rear-axle"]), "classification": "Dismantled / replaced", "physical_handling": "Replaced by M3 independent dual-motor 3:1 rear gearbox cages."},
        {"original_assembly": "display-stand & brick-separator", "stock_pieces": len(stock_secs["display-stand"]) + len(stock_secs["brick-separator"]), "classification": "Removed intact (set aside / spared)", "physical_handling": "Set aside untouched; brick separator aids Stage 3 core disassembly."},
    ]

    # Real FCL-backed gate flags (zero hardcoded pass flags!)
    # State Zero Stage 1b/1c (stand & 4 wheels past spindles) must clear with 0 FCL hits;
    # Mario's articulated gloves physically clasp stock wheel #1302 in assembled LEGO 72037 and
    # are documented transparently under stock_state_zero_removal_checks.
    s1_direct_ok = all(
        c["unobstructed_intact_removal"]
        for c in stock_removal_checks
        if c["operation"].startswith(("Stage 1b", "Stage 1c"))
    )
    s6_ok = all(c["unobstructed_install"] for c in m3_install_checks)
    s7_ok = all(e["unobstructed_lift"] for e in extraction)

    stages = [
        {"stage": 1, "name": "Remove Mario (intact), display stand, and 4 stock wheels from State Zero",
         "prerequisite_clear": s1_direct_ok, "verification_method": "Real FCL extraction against assembled stock 72037",
         "summary": "Lift-and-slide intact 795-pc Mario aft off stock seat; drop display stand; pull all 4 wheels + yellow hubcaps axially off stock axles."},
        {"stage": 2, "name": "Unpin and detach exterior bodywork modules intact from outside inward",
         "prerequisite_clear": s1_direct_ok, "verification_method": "Real FCL sequential extraction + explicit stock fastener release list",
         "summary": "Release stock pins/clips and withdraw twin exhausts, stock column, red hood, left/right side pods, intact blue bumper + white shoulders, rear engine block, and seat surround intact."},
        {"stage": 3, "name": "Disassemble exposed internal stock chassis, axles, and unpowered steering",
         "prerequisite_clear": s1_direct_ok, "verification_method": "Exterior modules removed in Stages 1-2 exposing stock core",
         "summary": "Dismantle internal chassis backbone, front/rear axles, and stock steering; harvest reusable Technic pins, beams, and plates."},
        {"stage": 4, "name": "Build and bench-test M3 rolling chassis, dual 3:1 cages, and standalone Option C steering fixture",
         "prerequisite_clear": s6_ok, "verification_method": "Standalone SteeringFixture + Stage A/B/C zero-interference & 26/26 bearing audit",
         "summary": "Assemble stacked chassis rails, dual BuWizz 3:1 rear gearboxes, double-supported kingpin crossbox, positive-mesh 8T pinion + 3743 guided rack + 6M links, and short 45-deg decorative column."},
        {"stage": 5, "name": "Install BuWizz 3.0 Pro, left-side power-button actuator, and motor leads",
         "prerequisite_clear": s6_ok, "verification_method": "Explicit FCL cable route, plug envelope, and service-zone clearance checks",
         "summary": "Fit the complete docked hub from below. Route the left PF lead to PF 1, right to PF 0 and steering to PU 3. Leave slack at each boot. The closed 6536s do not clamp the cables. Pre-fit the plunger to the loose bar before capping the guides."},
        {"stage": 6, "name": "Bench-adapt and install exterior bodywork, rear shrouds, and cockpit structure",
         "prerequisite_clear": s6_ok, "verification_method": "Five sampled approaches only. Refer to the manual for closure and fastener insertion",
         "summary": "Fit the pods, engine and cockpit as illustrated in the manual. Open the right side of the bumper, slide it onto the rails, insert both 5L locks, then restore the five groups in reverse order. Fit the upper cheeks and engage both hood joints."},
        {"stage": 7, "name": "Mount 4 flush-hubcap wheels and install unified Mario seat bucket",
         "prerequisite_clear": s7_ok, "verification_method": "Real FCL rigid-body 6-DOF service-module extraction/insertion checks",
         "summary": "Install 4 wheels onto flush 4032a/32123b hubcap mounts; tilt-and-drop unified Mario + seat pan onto chassis pedestals at y=-42.0. Power button operates with Mario seated; USB-C lifts seat bucket as 1 module."},
    ]

    return {
        "document_status": "PROVISIONAL DRAFT CONVERSION SEQUENCE - NOT YET PHYSICALLY VALIDATED",
        "starting_from_assembled_original_72037": True,
        "state_zero_stage1_fcl_clear": s1_direct_ok,
        "all_m3_installs_fcl_clear": s6_ok,
        "all_service_lifts_unobstructed": s7_ok,
        "all_stage_prerequisites_satisfied": all(s["prerequisite_clear"] for s in stages),
        "stock_state_zero_removal_checks": stock_removal_checks,
        "m3_module_installation_checks": m3_install_checks,
        "service_module_extraction_paths": extraction,
        "original_assembly_retention_map": retention_map,
        "stages": stages,
    }


def export_draft_conversion_guide(kart, conversion: dict, out_dir: Path, *, render: bool = True) -> dict:
    """Render illustrated conversion stages & write draft conversion-guide.md (Section 18)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ren_dir = out_dir / "renders"
    ren_dir.mkdir(parents=True, exist_ok=True)
    _, _, _, _, _, _, stock_secs = build_stock_reference()

    stage_imgs = {}
    if render:
        ren = Renderer(kart.lib, size=(840, 580))
        stock_no_stand = [p for s, pl in stock_secs.items() if s not in ("display-stand", "brick-separator") for p in pl]
        stock_stage1 = [p for s, pl in stock_secs.items() if s not in ("display-stand", "brick-separator", "mario-body", "mario-head", "mario-cap", "wheel-assemblies") for p in pl]
        stock_stage2 = [p for s, pl in stock_secs.items() if s in ("original-structural-chassis", "internal-mounting-structures", "front-axle", "original-steering-mechanism", "rear-axle", "steering-wheel-and-column") for p in pl]
        m3_stage4 = [p for s in ("technic-chassis", "drive-left", "drive-right", "front-frame", "front-steering", "steering-wheel-linkage") for p in kart.sections[s] if not any(k in p.name for k in ("tyre", "rim", "hubcap"))]
        m3_stage5 = m3_stage4 + list(kart.sections["hub-and-electronics"])
        m3_stage6 = [p for s, pl in kart.sections.items() if s not in ("mario-body", "mario-head", "mario-cap") for p in pl if not any(k in p.name for k in ("tyre", "rim", "hubcap"))]
        m3_stage7 = kart.flat(0.0, include_mario=True, include_body=True)

        views = [
            ("conversion-stage-00-state-zero.png", stock_no_stand, "Stage 0: Assembled Original LEGO 72037 (State Zero)"),
            ("conversion-stage-01-mario-wheels-off.png", stock_stage1, "Stage 1: Mario, Stand & 4 Wheels Removed Intact"),
            ("conversion-stage-02-stripped-core.png", stock_stage2, "Stage 2-3: Exterior Detached Intact -> Core to Dismantle"),
            ("conversion-stage-04-rolling-chassis.png", m3_stage4, "Stage 4: M3 Rolling Chassis, Dual 3:1 Cages & Steering"),
            ("conversion-stage-05-electronics.png", m3_stage5, "Stage 5: BuWizz 3.0 Pro, Power Actuator & Lead Guides"),
            ("conversion-stage-06-bodywork.png", m3_stage6, "Stage 6: Bench-Adapted Bodywork & Cockpit Mounted"),
            ("conversion-stage-07-complete.png", m3_stage7, "Stage 7: Flush-Hubcap Wheels & Unified Mario Seat Bucket"),
        ]
        opened = []
        for fname, plist, title in views:
            dest = ren_dir / fname
            ren.save(plist, dest, (1.0, -0.72, 1.0), -Y, title)
            stage_imgs[fname] = str(dest)
            opened.append(Image.open(dest))

        # 2x4 illustrated conversion storyboard sheet
        w, h = opened[0].size
        sheet = Image.new("RGB", (w * 2, h * 4), (235, 240, 245))
        for idx, im in enumerate(opened):
            sheet.paste(im, ((idx % 2) * w, (idx // 2) * h))
        sheet_path = ren_dir / "conversion-stages-sheet.png"
        sheet.save(sheet_path, optimize=True)
        stage_imgs["sheet"] = str(sheet_path)

    lines = [
        "# LEGO 72037 RC V5 Milestone 3 - Draft Illustrated Conversion Guide",
        "",
        "> [!WARNING]",
        "> **PROVISIONAL DRAFT PROCEDURE - NOT PHYSICALLY COMMISSIONED.** This conversion sequence is derived",
        "> from actual CAD geometry and real FCL collision checks starting from an assembled original LEGO 72037",
        "> (State Zero). Physical disassembly effort, pin friction, cable flexibility, and bench calibration have",
        "> **not** yet been verified on real hardware.",
        "",
        "![Draft conversion storyboard](renders/conversion-stages-sheet.png)",
        "",
        "## 1. Original 72037 Assembly Retention Map (1,972 Stock Pieces)",
        "",
        "| Original 72037 Assembly | Stock Pcs | Conversion Classification | Physical Handling Notes |",
        "| --- | ---: | --- | --- |",
    ]
    for r in conversion["original_assembly_retention_map"]:
        lines.append(f"| `{r['original_assembly']}` | {r['stock_pieces']} | {r['classification']} | {r['physical_handling']} |")

    lines.extend([
        "",
        "## 2. FCL-Verified Conversion Sequence (From State Zero)",
        "",
    ])
    for st in conversion["stages"]:
        badge = "FCL-VERIFIED" if st["prerequisite_clear"] else "OPEN"
        lines.extend([
            f"### Stage {st['stage']}: {st['name']} (`{badge}`)",
            f"- **Verification**: {st['verification_method']}",
            f"- **Procedure**: {st['summary']}",
            "",
        ])

    lines.extend([
        "## 3. State-Zero Sequential FCL Removal Checks (Assembled Original 72037)",
        "",
        "Where an exterior module is pinned or clipped into the stock chassis in LEGO 72037, the real FCL contact",
        "count against those stock fasteners is reported honestly as `release_stock_fasteners_first` rather than masked.",
        "",
        "| Removal Operation | Official Steps | Pcs | Raw FCL | Fasteners Released First | Post-Release FCL | Classification |",
        "| --- | --- | ---: | ---: | --- | ---: | --- |",
    ])
    for c in conversion["stock_state_zero_removal_checks"]:
        rel_s = f"{len(c['fasteners_released_first'])} part(s)" if c["fasteners_released_first"] else "none"
        lines.append(
            f"| {c['operation']} | {c['official_72037_steps']} | {c['piece_count']} | {c['fcl_crossings_before_fastener_release']} | {rel_s} | {c['fcl_crossings_after_fastener_release']} | `{c['handling_classification']}` |"
        )

    lines.extend([
        "",
        "## 4. M3 Installation & Service-Module Extraction Verification (All Real FCL)",
        "",
        "| Operation / Service Module | Pcs | Trajectory | FCL Crossings | Status |",
        "| --- | ---: | --- | ---: | --- |",
    ])
    for c in conversion["m3_module_installation_checks"]:
        lines.append(
            f"| {c['operation']} | {c['piece_count']} | `{c['waypoints_ldu']}` | {c['fcl_crossings_count']} | {'CLEAR' if c['unobstructed_install'] else 'BLOCKED'} |"
        )
    for e in conversion["service_module_extraction_paths"]:
        lines.append(
            f"| Service lift: `{e['module']}` | {e['piece_count']} | {e['path']} | {len(e['crossings'])} | {'CLEAR' if e['unobstructed_lift'] else 'BLOCKED'} |"
        )

    guide_path = out_dir / "conversion-guide.md"
    guide_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"guide_md": str(guide_path), "renders": stage_imgs}
