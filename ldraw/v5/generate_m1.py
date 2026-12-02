"""Reproducible generator for LEGO 72037 RC V5 Milestone 1 (Architecture & Appearance Review)."""
from pathlib import Path
import shutil

import numpy as np

from geometry import X, Y, Z
from matched_render import MATCHED_VIEWS, MatchedRenderer, make_comparison_grid, tyre_ground_anchor
from stock_reference import export_stock_reference
from concepts import run_concept_study
from v5_model import V5Kart
from validate_m1 import validate_v5_m1
from product_model import ProductKart
from reference_model import read_stock, seated_pose


OUT_DIR = Path("models/72037-rc-v5-m1")


def render_v4_product_front3q(lib, stock_sections, out_path: Path, anchor):
    """Render V4 product candidate at the exact matched camera, scale, and ground plane."""
    raw, _, mario = read_stock(lib)
    posed, cap = seated_pose(raw, mario)
    hat_ids = {i for i in cap}
    v4 = ProductKart(lib, posed, mario, hat_ids, variant="style")
    v4_parts = v4.flat(0.0)
    # Center V4 onto canonical rear-axle=0,0,0 frame (V4 rear_z=-80 -> shift +80 Z)
    from dataclasses import replace
    v4_shifted = [replace(p, p=p.p + np.array([0.0, 0.0, 80.0])) for p in v4_parts]
    ren = MatchedRenderer(lib, (1260, 900))
    fwd, up, lbl = MATCHED_VIEWS["front-3q"]
    ren.render_matched(
        v4_shifted,
        out_path,
        fwd,
        up,
        f"V4 Product Candidate | {lbl}",
        scale_ldu=860.0,
        anchor_world=anchor + np.array([0.0, 0.0, 80.0]),
    )


def generate_all(out_dir: Path = OUT_DIR):
    renders = out_dir / "renders"
    renders.mkdir(parents=True, exist_ok=True)

    # 1. Corrected Stock Reference + 15-subassembly decomposition
    lib, _, _, _, stock_sections, _ = export_stock_reference(out_dir)
    stock_with_m = [p for k, pl in stock_sections.items() if k not in ("display-stand", "brick-separator") for p in pl]
    stock_no_m = [p for k, pl in stock_sections.items() if k not in ("display-stand", "brick-separator", "mario-body", "mario-head", "mario-cap") for p in pl]

    # 2. Concept A vs Concept B study
    run_concept_study(out_dir)

    # 3. Leading V5 concept + preliminary FCL validation
    kart = V5Kart(lib)
    kart.export(out_dir)
    val_report = validate_v5_m1(kart, out_dir / "validation-m1.json")

    v5_with_m = kart.flat(0.0, include_mario=True, include_body=True)
    v5_no_m = kart.flat(0.0, include_mario=False, include_body=True)
    v5_mech = kart.flat(0.0, include_mario=False, include_body=False)

    # Matched scale & ground-plane anchor per model (aligned by wheel bottom tangent & wheelbase midpoint)
    stock_anchor = tyre_ground_anchor(stock_with_m, lib)
    v5_anchor = tyre_ground_anchor(v5_with_m, lib)
    scale = 860.0

    ren = MatchedRenderer(lib, (1260, 900))

    # Stock reference renders
    for vn in ("front-3q", "rear-3q", "left-profile", "right-profile", "front", "rear", "top"):
        fwd, up, lbl = MATCHED_VIEWS[vn]
        ren.render_matched(stock_with_m, renders / f"stock-{vn}.png", fwd, up, f"Original LEGO 72037 (corrected) | {lbl}", scale_ldu=scale, anchor_world=stock_anchor)
    for vn in ("front-3q", "rear-3q", "left-profile", "top"):
        fwd, up, lbl = MATCHED_VIEWS[vn]
        ren.render_matched(stock_no_m, renders / f"stock-nomario-{vn}.png", fwd, up, f"Original LEGO 72037 (no Mario) | {lbl}", scale_ldu=scale, anchor_world=stock_anchor)

    # V5 WITH Mario renders (full 8-view Section 16 suite)
    for vn in ("front-3q", "rear-3q", "left-profile", "right-profile", "front", "rear", "top", "underside"):
        fwd, up, lbl = MATCHED_VIEWS[vn]
        ren.render_matched(v5_with_m, renders / f"v5-{vn}.png", fwd, up, f"LEGO 72037 RC V5 | {lbl}", scale_ldu=scale, anchor_world=v5_anchor)

    # V5 WITHOUT Mario renders
    for vn in ("front-3q", "rear-3q", "left-profile", "top"):
        fwd, up, lbl = MATCHED_VIEWS[vn]
        ren.render_matched(v5_no_m, renders / f"v5-nomario-{vn}.png", fwd, up, f"LEGO 72037 RC V5 (no Mario) | {lbl}", scale_ldu=scale, anchor_world=v5_anchor)

    # Mechanical packaging renders (bodywork removed)
    for vn in ("front-3q", "rear-3q", "left-profile", "top"):
        fwd, up, lbl = MATCHED_VIEWS[vn]
        ren.render_matched(v5_mech, renders / f"v5-mech-{vn}.png", fwd, up, f"LEGO 72037 RC V5 Mechanical Structure | {lbl}", scale_ldu=scale, anchor_world=v5_anchor)

    # Close-up of centerline 88013 + bevel + rack + U-joint + functional steering wheel
    linkage_focus = [
        p for sec in ("front-frame", "front-steering", "steering-wheel-linkage", "hub-and-electronics")
        for p in kart.sections[sec]
    ]
    ren.render_matched(
        linkage_focus,
        renders / "v5-steering-linkage-closeup.png",
        (-0.85, -0.45, 0.70),
        -Y,
        "V5 Functional Steering Wheel & Centerline 88013 Drive",
        scale_ldu=440.0,
        anchor_world=np.array([0.0, -110.0, 440.0]),
    )

    # Matched-camera comparison grids
    make_comparison_grid(
        [
            renders / "stock-front-3q.png", renders / "v5-front-3q.png",
            renders / "stock-rear-3q.png", renders / "v5-rear-3q.png",
            renders / "stock-left-profile.png", renders / "v5-left-profile.png",
        ],
        renders / "comparison-with-mario.png",
        cols=2,
    )
    make_comparison_grid(
        [
            renders / "stock-nomario-front-3q.png", renders / "v5-nomario-front-3q.png",
            renders / "stock-nomario-left-profile.png", renders / "v5-nomario-left-profile.png",
            renders / "stock-nomario-top.png", renders / "v5-nomario-top.png",
        ],
        renders / "comparison-without-mario.png",
        cols=2,
    )
    render_v4_product_front3q(lib, stock_sections, renders / "v4-product-front-3q.png", v5_anchor)
    make_comparison_grid(
        [
            renders / "stock-front-3q.png",
            renders / "v4-product-front-3q.png",
            renders / "v5-front-3q.png",
        ],
        renders / "comparison-v4-vs-v5.png",
        cols=3,
    )
    return val_report


if __name__ == "__main__":
    rep = generate_all()
    print("Milestone 1 generation complete. Build ready:", rep["build_ready"])
