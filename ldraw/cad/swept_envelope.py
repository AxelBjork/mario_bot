"""3D front-wheel swept-envelope computation, clearance auditing, and visualization (Sections 11-12)."""
from dataclasses import replace
import json
import math
from pathlib import Path

import fcl
import numpy as np
from PIL import Image, ImageDraw

from ldraw.cad.geometry import X, Y, Z, Placement
from ldraw.cad.render import Renderer
from ldraw.cad.steering import pose_steering_part

LDU_TO_MM = 0.4
RECOMMENDED_BODY_MARGIN_MM = 2.5
WHEEL_SWEEP_TOKENS = (
    "original tyre",
    "original rim",
    "original yellow hubcap",
    "hubcap adapter",
    "outer thrust collar",
    "spindle",
)
BODY_SWEEP_SECTIONS = (
    "front-bumper-shoulders",
    "front-hood",
    "left-pod",
    "right-pod",
    "cockpit",
    "rear-engine",
    "exhaust-assemblies",
)


def _is_front_wheel_part(p: Placement) -> bool:
    return p.motion in ("left_knuckle", "right_knuckle") and any(
        tok in p.name for tok in WHEEL_SWEEP_TOKENS
    )


def _fcl_obj(lib, p: Placement):
    tris, _ = lib.mesh(p.part)
    pts = (tris @ p.r.T + p.p).reshape(-1, 3)
    idx = np.arange(len(pts), dtype=np.int32).reshape(-1, 3)
    model = fcl.BVHModel()
    model.beginModel(len(idx), len(pts))
    model.addSubModel(pts, idx)
    model.endModel()
    return fcl.CollisionObject(model, fcl.Transform()), pts.min(0), pts.max(0)


def compute_swept_envelopes(kart, *, op_steps: int = 21, cal_steps: int = 25, spin_steps: int = 4) -> dict:
    """Compute exact 3D swept wheel volumes for operating (+-25 deg) and calibration (+-stop) ranges."""
    kin = kart.kin
    lib = kart.lib
    wheel_parts = [p for p in kart.sections["front-steering"] if _is_front_wheel_part(p)]
    spins = [i * (90.0 / spin_steps) for i in range(spin_steps)]

    op_motors = sorted(set(
        list(np.linspace(kin.motor_op_left_deg, kin.motor_op_right_deg, op_steps))
        + [kin.motor_op_left_deg, 0.0, kin.motor_op_right_deg]
    ))
    cal_motors = sorted(set(
        list(np.linspace(-kin.motor_stop_deg, kin.motor_stop_deg, cal_steps))
        + [-kin.motor_stop_deg, kin.motor_op_left_deg, 0.0, kin.motor_op_right_deg, kin.motor_stop_deg]
    ))

    def _sweep(motor_list):
        side_pts = {"left": [], "right": []}
        for m in motor_list:
            st = kin.solve_motor(float(m))
            for spin in spins:
                for wp in wheel_parts:
                    posed = pose_steering_part(wp, st, kin, spin)
                    tris, _ = lib.mesh(posed.part)
                    pts = (tris @ posed.r.T + posed.p).reshape(-1, 3)
                    side_pts["left" if wp.motion == "left_knuckle" else "right"].append(pts)
        summary = {}
        for side in ("left", "right"):
            all_pts = np.concatenate(side_pts[side], axis=0)
            mn = all_pts.min(0)
            mx = all_pts.max(0)
            z_slices = []
            for z0 in range(int(math.floor(mn[2] / 10.0) * 10), int(math.ceil(mx[2] / 10.0) * 10), 10):
                mask = (all_pts[:, 2] >= z0) & (all_pts[:, 2] < z0 + 10.0)
                if np.any(mask):
                    sl = all_pts[mask]
                    z_slices.append({
                        "z_range_ldu": [z0, z0 + 10],
                        "x_min_ldu": round(float(sl[:, 0].min()), 1),
                        "x_max_ldu": round(float(sl[:, 0].max()), 1),
                        "y_min_ldu": round(float(sl[:, 1].min()), 1),
                        "y_max_ldu": round(float(sl[:, 1].max()), 1),
                    })
            summary[side] = {
                "bbox_min_ldu": [round(float(v), 2) for v in mn],
                "bbox_max_ldu": [round(float(v), 2) for v in mx],
                "bbox_min_mm": [round(float(v * LDU_TO_MM), 2) for v in mn],
                "bbox_max_mm": [round(float(v * LDU_TO_MM), 2) for v in mx],
                "z_slices_ldu": z_slices,
            }
        return summary

    op = _sweep(op_motors)
    cal = _sweep(cal_motors)
    margin_ldu = RECOMMENDED_BODY_MARGIN_MM / LDU_TO_MM
    r_cal = cal["right"]
    free_space = {
        "clearance_margin_mm": RECOMMENDED_BODY_MARGIN_MM,
        "clearance_margin_ldu": margin_ldu,
        "ahead_of_wheels_z_min_ldu": round(r_cal["bbox_max_ldu"][2] + margin_ldu, 2),
        "behind_wheels_z_max_ldu": round(r_cal["bbox_min_ldu"][2] - margin_ldu, 2),
        "inboard_of_wheels_abs_x_max_ldu": round(r_cal["bbox_min_ldu"][0] - margin_ldu, 2),
        "above_wheels_y_max_ldu": round(r_cal["bbox_min_ldu"][1] - margin_ldu, 2),
        "note": (
            "CAD swept envelope is a minimum geometric exclusion region including tyre width, rim, "
            "hubcap, kingpin scrub motion, and wheel spin; 2.5 mm margin provides nominal tolerance/play "
            "allowance but does not substitute for physical load/deflection commissioning."
        ),
    }
    return {
        "operating_range_deg": [round(-kart.steer_limit_deg, 2), round(kart.steer_limit_deg, 2)],
        "calibration_range_deg": [
            round(kin.solve_motor(-kin.motor_stop_deg).equivalent_deg, 2),
            round(kin.solve_motor(kin.motor_stop_deg).equivalent_deg, 2),
        ],
        "motor_operating_deg": [round(kin.motor_op_left_deg, 2), round(kin.motor_op_right_deg, 2)],
        "motor_calibration_deg": [round(-kin.motor_stop_deg, 2), round(kin.motor_stop_deg, 2)],
        "operating": op,
        "calibration": cal,
        "free_space_with_margin": free_space,
    }


def measure_swept_clearances(kart, *, sections=BODY_SWEEP_SECTIONS, margin_mm: float = RECOMMENDED_BODY_MARGIN_MM) -> dict:
    """Measure exact FCL 3D minimum distance from stationary bodywork to swept front wheels across operating & calibration ranges."""
    kin = kart.kin
    lib = kart.lib
    wheel_parts = [p for p in kart.sections["front-steering"] if _is_front_wheel_part(p)]
    op_motors = [
        kin.motor_op_left_deg,
        0.5 * kin.motor_op_left_deg,
        0.0,
        0.5 * kin.motor_op_right_deg,
        kin.motor_op_right_deg,
    ]
    cal_motors = [
        -kin.motor_stop_deg,
        kin.motor_op_left_deg,
        0.5 * kin.motor_op_left_deg,
        0.0,
        0.5 * kin.motor_op_right_deg,
        kin.motor_op_right_deg,
        kin.motor_stop_deg,
    ]
    spins = (0.0, 22.5, 45.0)

    # Prebuild FCL objects for candidate bodywork parts near front wheel zone (z >= 240)
    static_items = []
    for sec in sections:
        for p in kart.sections.get(sec, ()):
            obj, mn, mx = _fcl_obj(lib, p)
            if mx[2] >= 240.0:
                static_items.append((sec, p, obj, mn, mx))

    def _eval_range(motor_list):
        per_sec = {sec: {"min_clearance_mm": 999.0, "closest_body_part": None, "closest_wheel_part": None, "motor_deg": 0.0, "collisions": 0} for sec in sections}
        overall_min = 999.0
        overall_pair = None
        total_collisions = 0
        dist_req = fcl.DistanceRequest(enable_nearest_points=False)
        col_req = fcl.CollisionRequest(num_max_contacts=1)

        for m in motor_list:
            st = kin.solve_motor(float(m))
            for spin in spins:
                for wp in wheel_parts:
                    posed = pose_steering_part(wp, st, kin, spin)
                    w_obj, w_mn, w_mx = _fcl_obj(lib, posed)
                    for sec, bp, b_obj, b_mn, b_mx in static_items:
                        # Fast AABB lower bound skip if already much farther than best found
                        gap = np.maximum(0.0, np.maximum(w_mn - b_mx, b_mn - w_mx))
                        lb_mm = float(np.linalg.norm(gap)) * LDU_TO_MM
                        if lb_mm > max(per_sec[sec]["min_clearance_mm"], 25.0):
                            continue
                        cres = fcl.CollisionResult()
                        if fcl.collide(w_obj, b_obj, col_req, cres) > 0:
                            d_mm = 0.0
                            per_sec[sec]["collisions"] += 1
                            total_collisions += 1
                        else:
                            dres = fcl.DistanceResult()
                            d_mm = float(fcl.distance(w_obj, b_obj, dist_req, dres)) * LDU_TO_MM
                        if d_mm < per_sec[sec]["min_clearance_mm"]:
                            per_sec[sec].update({
                                "min_clearance_mm": round(d_mm, 2),
                                "closest_body_part": bp.name,
                                "closest_wheel_part": wp.name,
                                "motor_deg": round(float(m), 2),
                                "wheel_spin_deg": round(float(spin), 1),
                            })
                        if d_mm < overall_min:
                            overall_min = d_mm
                            overall_pair = {
                                "section": sec,
                                "body_part": bp.name,
                                "wheel_part": wp.name,
                                "motor_deg": round(float(m), 2),
                                "wheel_spin_deg": round(float(spin), 1),
                                "clearance_mm": round(d_mm, 2),
                            }
        return {
            "total_collisions": total_collisions,
            "min_clearance_mm": round(overall_min, 2) if overall_min < 999.0 else None,
            "closest_pair": overall_pair,
            "meets_zero_collision": total_collisions == 0 and overall_min > 0.0,
            "meets_recommended_margin": total_collisions == 0 and overall_min >= margin_mm,
            "per_section": {
                k: v for k, v in per_sec.items() if v["closest_body_part"] is not None
            },
        }

    return {
        "recommended_margin_mm": margin_mm,
        "operating": _eval_range(op_motors),
        "calibration": _eval_range(cal_motors),
    }


def _render_swept_panel(
    renderer: Renderer,
    kart,
    envelope: dict,
    out_path: Path,
    forward,
    up,
    title: str,
    *,
    include_body: bool = True,
    include_mario: bool = False,
):
    """Render solid kart + ghosted translucent operating (cyan) and calibration (amber) wheel sweeps."""
    kin = kart.kin
    base_parts = kart.flat(0.0, include_mario=include_mario, include_body=include_body)
    wheel_parts = [p for p in kart.sections["front-steering"] if _is_front_wheel_part(p)]

    # Build combined scene with ghosted wheel sweep poses placed with distinct highlight colors:
    #   LDraw color 11 (Light Turquoise) for operating extremes (+-25 deg)
    #   LDraw color 25 (Orange) for calibration extremes (+-29.13 deg)
    # Render base scene + separate ghosted sweep pass using IDENTICAL camera normalization!
    op_ghosts = []
    for m in (kin.motor_op_left_deg, 0.5 * kin.motor_op_left_deg, 0.5 * kin.motor_op_right_deg, kin.motor_op_right_deg):
        st = kin.solve_motor(float(m))
        for wp in wheel_parts:
            if "tyre" in wp.name or "hubcap" in wp.name:
                op_ghosts.append(replace(pose_steering_part(wp, st, kin, 0.0), color=11))
    cal_ghosts = []
    for m in (-kin.motor_stop_deg, kin.motor_stop_deg):
        st = kin.solve_motor(float(m))
        for wp in wheel_parts:
            if "tyre" in wp.name or "hubcap" in wp.name:
                cal_ghosts.append(replace(pose_steering_part(wp, st, kin, 0.0), color=25))

    # Focus camera on front half of vehicle (z >= 150) for maximum clarity around front wheels
    focus_parts = [p for p in base_parts if p.p[2] >= 120.0]
    all_parts_for_bounds = focus_parts + op_ghosts + cal_ghosts

    fwd = np.asarray(forward, dtype=float)
    fwd /= np.linalg.norm(fwd)
    right = np.cross(up, fwd)
    right /= np.linalg.norm(right)
    u = np.cross(fwd, right)
    cam = np.stack((right, u, fwd))

    all_faces, _ = renderer.scene(all_parts_for_bounds)
    view_all = all_faces @ cam.T
    low, high = view_all.min(axis=(0, 1)), view_all.max(axis=(0, 1))
    width, height = renderer.size
    aspect = width / height
    scale = 1.12 * max((high[0] - low[0]) / aspect, high[1] - low[1])

    def _render_subset(parts, override_rgb=None):
        faces, colors = renderer.scene(parts)
        if override_rgb is not None:
            colors = np.tile(np.array(override_rgb, dtype=np.float32), (len(colors), 1))
        view = faces @ cam.T - (high + low) / 2
        normalized = view * (2 / (aspect * scale), 2 / scale, -1.8 / max(high[2] - low[2], 1))
        normalized[:, :, 1] -= 0.065
        normals = np.cross(view[:, 1] - view[:, 0], view[:, 2] - view[:, 0])
        values = np.concatenate((
            normalized,
            np.repeat(normals[:, None, :], 3, axis=1),
            np.repeat(colors[:, None, :], 3, axis=1),
        ), axis=2)
        buf = renderer.context.buffer(values.astype("f4").tobytes())
        vao = renderer.context.vertex_array(renderer.program, [(buf, "3f 3f 3f", "coordinates", "surface_normal", "brick_color")])
        renderer.frame.use()
        renderer.frame.clear(0.92, 0.94, 0.96, 1)
        vao.render()
        img = Image.frombytes("RGB", renderer.frame.size, renderer.frame.read(components=3, alignment=1))
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(renderer.size, Image.Resampling.LANCZOS)
        vao.release()
        buf.release()
        return img

    img_base = _render_subset(focus_parts)
    img_op = _render_subset(focus_parts + op_ghosts)
    img_cal = _render_subset(focus_parts + cal_ghosts)

    # Alpha-blend ghosted operating (cyan) and calibration (amber) envelopes over solid kart
    arr_base = np.asarray(img_base, dtype=np.float32)
    arr_op = np.asarray(img_op, dtype=np.float32)
    arr_cal = np.asarray(img_cal, dtype=np.float32)
    mask_op = np.linalg.norm(arr_op - arr_base, axis=2) > 4.0
    mask_cal = np.linalg.norm(arr_cal - arr_base, axis=2) > 4.0
    out = arr_base.copy()
    # Blend calibration amber first, then operating cyan on top
    out[mask_cal] = 0.55 * arr_base[mask_cal] + 0.45 * np.array([255.0, 145.0, 30.0])
    out[mask_op] = 0.58 * out[mask_op] + 0.42 * np.array([25.0, 185.0, 225.0])
    image = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

    def project(pt):
        x, y, _ = np.asarray(pt) @ cam.T - (high + low) / 2
        return width / 2 + x * height / scale, height / 2 + 0.0325 * height - y * height / scale

    draw = ImageDraw.Draw(image)
    # Project calibration+margin exclusion bounding box edges for both wheels
    margin = envelope["free_space_with_margin"]["clearance_margin_ldu"]
    for side_key in ("left", "right"):
        bmin = np.array(envelope["calibration"][side_key]["bbox_min_ldu"]) - margin
        bmax = np.array(envelope["calibration"][side_key]["bbox_max_ldu"]) + margin
        corners = [
            np.array([x, y, z])
            for x in (bmin[0], bmax[0])
            for y in (bmin[1], bmax[1])
            for z in (bmin[2], bmax[2])
        ]
        edges = [
            (0, 1), (2, 3), (4, 5), (6, 7),
            (0, 2), (1, 3), (4, 6), (5, 7),
            (0, 4), (1, 5), (2, 6), (3, 7),
        ]
        for a, b in edges:
            draw.line([project(corners[a]), project(corners[b])], fill=(210, 60, 20), width=2)

    draw.rectangle((0, 0, width, 34), fill=(23, 36, 52))
    draw.text((14, 10), title, fill=(255, 255, 255))
    # Legend strip at bottom
    draw.rectangle((10, height - 30, 560, height - 6), fill=(23, 36, 52))
    draw.rectangle((18, height - 24, 34, height - 12), fill=(25, 185, 225))
    draw.text((40, height - 24), "Operating +-25 deg", fill=(255, 255, 255))
    draw.rectangle((175, height - 24, 191, height - 12), fill=(255, 145, 30))
    draw.text((197, height - 24), "Calibration +-29.1 deg", fill=(255, 255, 255))
    draw.line([(365, height - 18), (385, height - 18)], fill=(210, 60, 20), width=3)
    draw.text((392, height - 24), "+2.5 mm exclusion box", fill=(255, 255, 255))
    image.save(out_path, optimize=True)


def render_swept_envelope_views(kart, out_dir: Path, envelope: dict | None = None, *, include_body: bool = True) -> dict:
    """Render top, side, and front three-quarter 3D swept-envelope clearance visualizations + combined sheet."""
    out_dir.mkdir(parents=True, exist_ok=True)
    env = envelope or compute_swept_envelopes(kart)
    ren = Renderer(kart.lib, size=(900, 640))
    panels = [
        ("swept-envelope-top.png", -Y, Z, "3D Front-Wheel Swept Envelope  |  Top Orthographic"),
        ("swept-envelope-side.png", X, -Y, "3D Front-Wheel Swept Envelope  |  Side Orthographic"),
        ("swept-envelope-3q.png", (0.95, -0.75, 1.0), -Y, "3D Front-Wheel Swept Envelope  |  Front Three-Quarter"),
    ]
    paths = {}
    imgs = []
    for fname, fwd, up, title in panels:
        p = out_dir / fname
        _render_swept_panel(ren, kart, env, p, fwd, up, title, include_body=include_body, include_mario=False)
        paths[fname] = str(p)
        imgs.append(Image.open(p))

    # Build 3-panel combined sheet (2 top + 1 wide bottom or 3 across)
    w, h = imgs[0].size
    sheet = Image.new("RGB", (w * 3, h), (235, 240, 245))
    for i, im in enumerate(imgs):
        sheet.paste(im, (i * w, 0))
    sheet_path = out_dir / "kart-swept-envelope-sheet.png"
    sheet.save(sheet_path, optimize=True)
    paths["sheet"] = str(sheet_path)
    return paths
