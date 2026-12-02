#!/usr/bin/env python3
"""Full all-pairs (N x N) BVH penetration-depth audit for the LEGO 72037 Integrated Kart.

Read-only diagnostic: does NOT modify any model or exported artifact.
Evaluates all part pairs using:
  1. 3D R-tree broad-phase over stud-free core-body world AABBs.
  2. Exact python-fcl BVH mutual triangle-straddle narrow-phase (eliminates coplanar flush contact).
  3. Monotone-clear directional penetration depth (mm) across world + local separating axes
     (avoids hollow-brick cavity false minima).
  4. Coaxial pin/axle/bore + LDCad snap shadow classification + unmodified stock-relative separation.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
import time

import fcl
import numpy as np
from rtree import index as rtree_index

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ldraw.cad.geometry import I, X, Y, Z, Reference
from ldraw.cad.model import Kart
from ldraw.cad.stock import build_stock_reference

SHADOW_ROOT = ROOT / "build/ldraw/shadow"
OUT_JSON = ROOT / "build/kart/penetration-audit.json"
OUT_MD = ROOT / "build/kart/penetration-audit.md"

LDU_TO_MM = 0.4
STRADDLE_TOL_LDU = 0.25  # 0.10 mm strict mutual triangle piercing threshold
REQ_CONTACTS = fcl.CollisionRequest(enable_contact=True, num_max_contacts=800)

# Standard LEGO Technic pin/axle/tyre/rim/U-joint families for mate classification
PIN_PARTS = {
    "2780.dat", "61332.dat", "3673.dat", "4274.dat", "43093.dat", "6558.dat",
    "6558a.dat", "6558b.dat", "32054.dat", "32002.dat", "32556.dat", "89678.dat",
    "42924.dat", "11214.dat", "18651.dat", "62462.dat", "22961.dat", "6628.dat",
}
AXLE_PARTS = {
    "32062.dat", "4519.dat", "3705.dat", "3705b.dat", "32073.dat", "3706.dat",
    "44294.dat", "3707.dat", "3737.dat", "6587.dat", "32209.dat", "60485.dat",
    "3708.dat", "55013.dat", "6536.dat", "32123b.dat", "3713.dat", "4265c.dat",
    "18654.dat", "62519.dat", "62520.dat",
}
TYRE_PARTS = {"44771.dat", "41897.dat"}
RIM_PARTS = {"44772.dat", "56908.dat"}
BALL_CLIP_PARTS = {
    "14417.dat", "14418.dat", "14419.dat", "22890.dat", "92690.dat",
    "60470b.dat", "60470.dat", "61252.dat", "48729b.dat", "48729.dat",
    "2555.dat", "4085d.dat", "15712.dat", "63868.dat", "30237b.dat",
}

SNAP_CYL_RE = re.compile(r"0\s+!LDCAD\s+SNAP_CYL\b(.*)$", re.IGNORECASE)
SNAP_INCL_RE = re.compile(r"0\s+!LDCAD\s+SNAP_INCL\b(.*)$", re.IGNORECASE)
PROP_RE = re.compile(r"\[(\w+)=([^\]]+)\]")


def expand_ldcad_grid(grid_str: str | None) -> list[np.ndarray]:
    """Expand LDCad [grid=...] specification into local (dx, 0, dz) offsets."""
    if not grid_str:
        return [np.zeros(3)]
    toks = grid_str.split()
    i = 0
    cx = False
    if i < len(toks) and toks[i].upper() == "C":
        cx = True
        i += 1
    nx = int(toks[i]); i += 1
    cz = False
    if i < len(toks) and toks[i].upper() == "C":
        cz = True
        i += 1
    nz = int(toks[i]); i += 1
    dx = float(toks[i]) if i < len(toks) else 0.0; i += 1
    dz = float(toks[i]) if i < len(toks) else 0.0
    xs = [(k - (nx - 1) * 0.5) * dx if cx else k * dx for k in range(nx)]
    zs = [(k - (nz - 1) * 0.5) * dz if cz else k * dz for k in range(nz)]
    return [np.array([x, 0.0, z]) for x in xs for z in zs]


def parse_shadow_snaps(lib, part: str):
    """Extract all LDCad SNAP_CYL + SNAP_INCL (+ grid=) features + LDraw borehole primitives in local part coordinates."""
    feats = []

    def walk(name: str, r: np.ndarray, p: np.ndarray, depth: int = 0):
        if depth > 10:
            return
        pl = name.lower().replace("\\", "/")
        base = pl.split("/")[-1]
        # Recognize LDraw standard pinhole/axlehole primitives even on unofficial parts (e.g., 22169/t1116/t1190)
        if base in ("peghole.dat", "connhole.dat", "beamhole.dat", "beamhol2.dat", "axlehole.dat", "axl3hole.dat", "axlehol4.dat", "axlehol5.dat"):
            ax = r @ Y
            nrm = np.linalg.norm(ax)
            if nrm > 1e-6:
                feats.append(("F", p.copy(), ax / nrm))
        for sub in ("parts", "p"):
            sp = SHADOW_ROOT / sub / pl
            if sp.is_file():
                for line in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    m_cyl = SNAP_CYL_RE.match(s)
                    if m_cyl:
                        props = {k.lower(): v for k, v in PROP_RE.findall(m_cyl.group(1))}
                        gender = props.get("gender", "").upper()
                        pos_s = props.get("pos", "0 0 0").split()
                        pos = np.array([float(v) for v in pos_s[:3]]) if len(pos_s) >= 3 else np.zeros(3)
                        ori_s = props.get("ori", "1 0 0 0 1 0 0 0 1").split()
                        ori = np.array([float(v) for v in ori_s[:9]]).reshape(3, 3) if len(ori_s) >= 9 else I
                        axis = r @ (ori @ Y)
                        nrm = np.linalg.norm(axis)
                        if nrm > 1e-6:
                            axis = axis / nrm
                            for goff in expand_ldcad_grid(props.get("grid")):
                                local_p = pos + ori @ goff
                                feats.append((gender, p + r @ local_p, axis))
                        continue
                    m_inc = SNAP_INCL_RE.match(s)
                    if m_inc:
                        props = {k.lower(): v for k, v in PROP_RE.findall(m_inc.group(1))}
                        ref = props.get("ref", "")
                        if not ref:
                            continue
                        pos_s = props.get("pos", "0 0 0").split()
                        pos = np.array([float(v) for v in pos_s[:3]]) if len(pos_s) >= 3 else np.zeros(3)
                        ori_s = props.get("ori", "1 0 0 0 1 0 0 0 1").split()
                        ori = np.array([float(v) for v in ori_s[:9]]).reshape(3, 3) if len(ori_s) >= 9 else I
                        for goff in expand_ldcad_grid(props.get("grid")):
                            local_p = pos + ori @ goff
                            walk(ref, r @ ori, p + r @ local_p, depth + 1)
        try:
            for row in lib.records(name):
                if isinstance(row, Reference):
                    walk(row.part, r @ row.r, p + r @ row.p, depth + 1)
        except Exception:
            pass

    walk(part, I, np.zeros(3))
    # Deduplicate near-identical (gender, pos, axis) entries for speed
    dedup = []
    for g, pos, ax in feats:
        if not any(g == dg and np.linalg.norm(pos - dp) < 0.5 and abs(float(np.dot(ax, da))) > 0.999 for dg, dp, da in dedup):
            dedup.append((g, pos, ax))
    return dedup


def has_coaxial_snap_mate(feats_a, pa, ra, feats_b, pb, rb, radial_tol_ldu=1.2) -> bool:
    """Return True if A and B share an opposite-gender (M<->F) coaxial LDCad SNAP_CYL within radial_tol."""
    if not feats_a or not feats_b:
        return False
    wb = [(g, pb + rb @ pos, rb @ ax) for g, pos, ax in feats_b]
    for ga, posa, axa in feats_a:
        wa_pos = pa + ra @ posa
        wa_ax = ra @ axa
        for gb, wb_pos, wb_ax in wb:
            if ga and gb and ga == gb:
                continue
            if abs(float(np.dot(wa_ax, wb_ax))) < 0.992:  # within ~7 deg
                continue
            d = wb_pos - wa_pos
            radial = float(np.linalg.norm(d - float(np.dot(d, wa_ax)) * wa_ax))
            axial = abs(float(np.dot(d, wa_ax)))
            if radial <= radial_tol_ldu and axial <= 85.0:
                return True
    return False


def build_core_mesh_cache(lib):
    @lru_cache(maxsize=None)
    def core_mesh(part: str) -> np.ndarray:
        faces = []
        for record in lib.records(part):
            if isinstance(record, Reference):
                base = record.part.lower().replace("\\", "/").split("/")[-1]
                # Omit standard LEGO top stud primitives so legal stud-into-antistud stacking is 0.000 mm
                if base.startswith("stud") and base.endswith(".dat"):
                    continue
                v = core_mesh(record.part)
                if len(v):
                    faces.append(v @ record.r.T + record.p)
            else:
                faces.append(record[0])
        return np.concatenate(faces) if faces else np.empty((0, 3, 3))

    return core_mesh


def make_bvh(tris_world: np.ndarray) -> fcl.CollisionObject:
    verts = tris_world.reshape(-1, 3)
    tris = np.arange(len(verts)).reshape(-1, 3)
    m = fcl.BVHModel()
    m.beginModel(len(verts), len(tris))
    m.addSubModel(verts, tris)
    m.endModel()
    return fcl.CollisionObject(m)


def check_straddle(wa: np.ndarray, wb: np.ndarray, oa: fcl.CollisionObject, ob: fcl.CollisionObject, tol=STRADDLE_TOL_LDU):
    res = fcl.CollisionResult()
    if not fcl.collide(oa, ob, REQ_CONTACTS, res) or not res.contacts:
        return False, 0
    idx = np.array([(c.b1, c.b2) for c in res.contacts])
    ta = wa[idx[:, 0]]
    tb = wb[idx[:, 1]]

    def one(u, v):
        n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        l = np.linalg.norm(n, axis=1)
        off = np.einsum("ijk,ik->ij", u - v[:, :1], n)
        m = tol * l
        return (off.min(1) < -m) & (off.max(1) > m)

    mask = one(ta, tb) & one(tb, ta)
    return bool(np.any(mask)), int(mask.sum())


def monotone_clear_depth_mm(wa: np.ndarray, wb: np.ndarray, oa: fcl.CollisionObject, ob: fcl.CollisionObject, ra: np.ndarray, rb: np.ndarray, aabb_ov_ldu: np.ndarray):
    """Find minimum translation distance (mm) along candidate axes past which A and B remain clear of straddling.

    Scans downward from max clear distance so hollow-brick internal cavities do not cause false early exits.
    """
    axes_list = [X, -X, Y, -Y, Z, -Z]
    for R in (ra, rb):
        for col in range(3):
            v = R[:, col]
            n = np.linalg.norm(v)
            if n > 1e-6:
                v = v / n
                axes_list.extend([v, -v])
    uniq = []
    for a in axes_list:
        if not any(float(np.dot(a, u)) > 0.995 for u in uniq):
            uniq.append(a)

    loa, hia = wa.reshape(-1, 3).min(0), wa.reshape(-1, 3).max(0)
    lob, hib = wb.reshape(-1, 3).min(0), wb.reshape(-1, 3).max(0)

    best_ldu = float(np.linalg.norm(aabb_ov_ldu)) + 1.0
    best_axis = X

    for axis in uniq:
        # Exact projected AABB overlap along this axis gives guaranteed upper clear bound
        proj_a_lo = float(np.dot(axis, np.where(axis >= 0, loa, hia)))
        proj_a_hi = float(np.dot(axis, np.where(axis >= 0, hia, loa)))
        proj_b_lo = float(np.dot(axis, np.where(axis >= 0, lob, hib)))
        proj_b_hi = float(np.dot(axis, np.where(axis >= 0, hib, lob)))
        # Moving A along +axis clears B when proj_a_lo + d >= proj_b_hi
        axis_max = max(0.0, proj_b_hi - proj_a_lo) + 0.5
        if axis_max <= 0.1:
            continue
        hi_limit = min(best_ldu, axis_max)
        # Scan backward from hi_limit in coarse steps to find the outermost straddle (bypassing hollow gaps)
        step = max(0.5, hi_limit / 16.0)
        d = hi_limit
        last_clear = hi_limit
        hit_at = None
        while d > 0.0:
            d_try = max(0.0, d - step)
            oa.setTransform(fcl.Transform(np.eye(3), axis * d_try))
            if check_straddle(wa + axis * d_try, wb, oa, ob)[0]:
                hit_at = d_try
                break
            last_clear = d_try
            d = d_try
        if hit_at is None:
            # Never hit below hi_limit -> shouldn't happen since hit at 0, guard
            continue
        # Refine between hit_at (colliding) and last_clear (clear) with 8 bisection steps (~0.01 mm precision)
        lo_b, hi_b = hit_at, last_clear
        for _ in range(8):
            mid = 0.5 * (lo_b + hi_b)
            oa.setTransform(fcl.Transform(np.eye(3), axis * mid))
            if check_straddle(wa + axis * mid, wb, oa, ob)[0]:
                lo_b = mid
            else:
                hi_b = mid
        if hi_b < best_ldu:
            best_ldu = hi_b
            best_axis = axis

    oa.setTransform(fcl.Transform(np.eye(3), np.zeros(3)))
    return best_ldu * LDU_TO_MM, best_axis.tolist()


def main():
    t0 = time.time()
    print("[1/5] Loading Integrated Kart model & stock reference...")
    lib, _, _, _, _, _, stock_all = build_stock_reference()
    kart = Kart(lib)

    # Map every placement with its section name
    placements = []
    sec_of = {}
    for sec, plist in kart.sections.items():
        for p in plist:
            placements.append(p)
            sec_of[p.name] = sec
    n = len(placements)
    total_pairs = n * (n - 1) // 2
    print(f"      Loaded {n} placements ({total_pairs:,} total pairs).")

    # Build lookup of original stock placements by name to detect unmodified stock-internal pairs
    stock_by_name = {}
    stock_sec_of = {}
    for ssec, plist in stock_all.items():
        for p in plist:
            stock_by_name[p.name] = p
            stock_sec_of[p.name] = ssec

    def is_unmodified_stock_relative(pa, pb) -> bool:
        sa = stock_by_name.get(pa.name)
        sb = stock_by_name.get(pb.name)
        if sa is None or sb is None:
            return False
        # Identical relative 6-DOF transform as in original LEGO 72037 (even across Mario head/cap split!)
        rel_v5 = pa.r.T @ (pb.p - pa.p)
        rel_st = sa.r.T @ (sb.p - sa.p)
        rot_err = np.linalg.norm((pa.r.T @ pb.r) - (sa.r.T @ sb.r))
        return float(np.linalg.norm(rel_v5 - rel_st)) < 0.25 and float(rot_err) < 0.01

    print("[2/5] Building stud-free core-body BVH models & 3D R-tree spatial index...")
    core_mesh_fn = build_core_mesh_cache(lib)
    core_world = []
    bvhs = []
    bounds_lo = []
    bounds_hi = []
    prop = rtree_index.Property()
    prop.dimension = 3
    rt = rtree_index.Index(properties=prop)

    for i, p in enumerate(placements):
        cm = core_mesh_fn(p.part)
        if len(cm) == 0:
            # Fallback to full mesh if part is purely stud-like
            cm = lib.mesh(p.part)[0]
        w = cm @ p.r.T + p.p
        core_world.append(w)
        bvhs.append(make_bvh(w))
        pts = w.reshape(-1, 3)
        lo, hi = pts.min(0), pts.max(0)
        bounds_lo.append(lo)
        bounds_hi.append(hi)
        rt.insert(i, (float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2])))

    # Collect all broad-phase overlapping AABB candidate pairs (overlap > STRADDLE_TOL_LDU on all 3 axes)
    candidates = []
    for i in range(n):
        lo, hi = bounds_lo[i], bounds_hi[i]
        for j in rt.intersection((float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2]))):
            if j <= i:
                continue
            ov = np.minimum(hi, bounds_hi[j]) - np.maximum(lo, bounds_lo[j])
            if np.all(ov > STRADDLE_TOL_LDU):
                candidates.append((i, j, ov))
    print(f"      R-tree broad-phase: {len(candidates):,} AABB-overlapping pairs out of {total_pairs:,} ({time.time()-t0:.1f}s).")

    print("[3/5] Running exact python-fcl BVH mutual-straddle narrow-phase...")
    straddle_pairs = []
    for i, j, ov in candidates:
        hit, n_str = check_straddle(core_world[i], core_world[j], bvhs[i], bvhs[j])
        if hit:
            straddle_pairs.append((i, j, ov, n_str))
    print(f"      BVH narrow-phase: {len(straddle_pairs):,} core-straddling pairs ({time.time()-t0:.1f}s).")

    print("[4/5] Parsing LDCad snap shadow library & classifying legal mates + computing penetration depths...")
    snap_cache = {}
    for pt in sorted({p.part.lower() for p in placements}):
        snap_cache[pt] = parse_shadow_snaps(lib, pt)

    records = []
    cat_counts = Counter()
    for i, j, ov, n_str in straddle_pairs:
        pa, pb = placements[i], placements[j]
        sa, sb = sec_of[pa.name], sec_of[pb.name]
        part_a, part_b = pa.part.lower(), pb.part.lower()

        # Classify pair origin & legal mate status
        stock_internal = is_unmodified_stock_relative(pa, pb)
        is_tyre_rim = (part_a in TYRE_PARTS and part_b in RIM_PARTS) or (part_b in TYRE_PARTS and part_a in RIM_PARTS)
        is_ujoint_mate = {part_a, part_b} == {"62520.dat", "62519.dat"}
        is_pin_or_axle = (part_a in PIN_PARTS | AXLE_PARTS) or (part_b in PIN_PARTS | AXLE_PARTS)
        coax_snap = has_coaxial_snap_mate(
            snap_cache[part_a], pa.p, pa.r,
            snap_cache[part_b], pb.p, pb.r,
            radial_tol_ldu=1.2,
        )
        is_ball_clip = (part_a in BALL_CLIP_PARTS) or (part_b in BALL_CLIP_PARTS)

        if is_tyre_rim:
            category = "legal_mate_tyre_rim"
        elif is_ujoint_mate:
            category = "legal_mate_ujoint"
        elif coax_snap and is_pin_or_axle:
            category = "legal_mate_coaxial_pin_axle"
        elif stock_internal:
            category = "stock_internal_unchanged"
        elif coax_snap:
            category = "legal_mate_shadow_snap"
        else:
            category = "v5_interference"

        # Compute exact monotone-clear penetration depth for all non-mate V5 interferences (and stock-internal sample!)
        if category in ("v5_interference", "stock_internal_unchanged"):
            pen_mm, sep_axis = monotone_clear_depth_mm(
                core_world[i], core_world[j], bvhs[i], bvhs[j], pa.r, pb.r, ov
            )
        else:
            pen_mm, sep_axis = 0.0, [0.0, 0.0, 0.0]

        cat_counts[category] += 1
        rec = {
            "category": category,
            "penetration_mm": round(pen_mm, 3),
            "aabb_overlap_mm": [round(float(v * LDU_TO_MM), 2) for v in ov],
            "straddle_triangles": n_str,
            "part_a": pa.name,
            "ldraw_a": pa.part,
            "section_a": sa,
            "part_b": pb.name,
            "ldraw_b": pb.part,
            "section_b": sb,
            "coaxial_shadow_snap": coax_snap,
            "involves_ball_or_clip": is_ball_clip,
            "sep_axis": [round(float(v), 3) for v in sep_axis],
        }
        records.append(rec)

    v5_hits = sorted([r for r in records if r["category"] == "v5_interference"], key=lambda r: -r["penetration_mm"])
    stock_hits = sorted([r for r in records if r["category"] == "stock_internal_unchanged"], key=lambda r: -r["penetration_mm"])

    # Tier breakdown of v5_interference
    severe = [r for r in v5_hits if r["penetration_mm"] > 1.5]
    moderate = [r for r in v5_hits if 0.4 < r["penetration_mm"] <= 1.5]
    grazing = [r for r in v5_hits if r["penetration_mm"] <= 0.4]

    # Section-pair rollup for v5_interference (>0.4 mm)
    sec_pair_counts = Counter()
    sec_pair_max = defaultdict(float)
    for r in v5_hits:
        if r["penetration_mm"] > 0.4:
            key = " <-> ".join(sorted([r["section_a"], r["section_b"]]))
            sec_pair_counts[key] += 1
            sec_pair_max[key] = max(sec_pair_max[key], r["penetration_mm"])

    summary = {
        "model": "Integrated Kart (read-only audit; model unmodified)",
        "placements_checked": n,
        "total_pairs_evaluated": total_pairs,
        "broad_phase_aabb_pairs": len(candidates),
        "narrow_phase_core_straddle_pairs": len(straddle_pairs),
        "runtime_seconds": round(time.time() - t0, 2),
        "shadow_library": {
            "path": "build/ldraw/shadow",
            "unique_kart_parts": len(snap_cache),
            "parts_with_snap_cyl_features": sum(1 for v in snap_cache.values() if v),
        },
        "counts_by_category": dict(cat_counts),
        "v5_interference_tiers": {
            "total": len(v5_hits),
            "severe_gt_1_5mm": len(severe),
            "moderate_0_4_to_1_5mm": len(moderate),
            "grazing_le_0_4mm": len(grazing),
        },
        "v5_interference_by_section_pair_gt_0_4mm": [
            {"sections": k, "count": cnt, "max_penetration_mm": round(sec_pair_max[k], 3)}
            for k, cnt in sec_pair_counts.most_common()
        ],
        "stock_internal_unchanged_summary": {
            "total": len(stock_hits),
            "severe_gt_1_5mm": sum(1 for r in stock_hits if r["penetration_mm"] > 1.5),
            "moderate_0_4_to_1_5mm": sum(1 for r in stock_hits if 0.4 < r["penetration_mm"] <= 1.5),
            "grazing_le_0_4mm": sum(1 for r in stock_hits if r["penetration_mm"] <= 0.4),
            "top_15": stock_hits[:15],
        },
        "v5_interferences_all": v5_hits,
    }

    print("[5/5] Writing penetration-audit.json and penetration-audit.md...")
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Write concise human-readable Markdown report
    md = [
        f"# LEGO 72037 Integrated Kart — Full {n:,} × {n:,} BVH Penetration-Depth Audit",
        "",
        "*(Read-only diagnostic report on the current exported Integrated Kart model; no model files were modified.)*",
        "",
        "## Executive Summary",
        "",
        f"- **Placements audited**: **{n:,}** (**{total_pairs:,}** unordered pairs evaluated; 0 pairs skipped)",
        f"- **3D R-tree broad-phase candidates**: `{len(candidates):,}` AABB-overlapping pairs (`> 0.10 mm` on all 3 axes)",
        f"- **BVH core-body strict straddles** (top studs stripped; coplanar flush faces excluded): `{len(straddle_pairs):,}` pairs",
        f"- **Audit runtime**: `{summary['runtime_seconds']:.2f} s`",
        "",
        "### Classification of All Core-Straddling Pairs",
        "",
        "| Category | Pair Count | Meaning |",
        "|---|---:|---|",
        f"| **Legal coaxial Technic pin/axle mates** (`LDCad SNAP_CYL`) | {cat_counts['legal_mate_coaxial_pin_axle']} | Expected snap-flange / bore engagement (`<= 0.48 mm` radial) |",
        f"| **Legal shadow-snap mates** (`LDCad SNAP_CYL`) | {cat_counts['legal_mate_shadow_snap']} | Coaxial bar/clip/cylinder snaps verified against LDCad shadow metadata |",
        f"| **Legal tyre-on-rim & Cardan U-joint mates** | {cat_counts['legal_mate_tyre_rim'] + cat_counts['legal_mate_ujoint']} | Rubber bead on rim (`44771`/`41897`) & `62520+62519` cross-spider joints |",
        f"| **Unmodified stock-internal pairs** | {cat_counts['stock_internal_unchanged']} | Both bricks unchanged from DBIX stock 72037 (same relative offset) |",
        f"| **Integrated-kart / cross-module interferences** | **{len(v5_hits)}** | **Severe (>1.5 mm): `{len(severe)}` | Moderate (0.4–1.5 mm): `{len(moderate)}` | Grazing (≤0.4 mm): `{len(grazing)}`** |",
        "",
        "## Integrated-Kart / Cross-Module Interferences by Section Pair (`> 0.4 mm`)",
        "",
        "| Section Pair | Pair Count | Max Penetration (mm) |",
        "|---|---:|---:|",
    ]
    for row in summary["v5_interference_by_section_pair_gt_0_4mm"]:
        md.append(f"| `{row['sections']}` | {row['count']} | **{row['max_penetration_mm']:.2f} mm** |")

    md += [
        "",
        f"## Severe Interferences (`> 1.5 mm`, `{len(severe)}` pairs)",
        "",
        "| Penetration (mm) | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |",
        "|---:|---|---|---|---|---|",
    ]
    for r in severe:
        md.append(
            f"| **{r['penetration_mm']:.2f}** | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | `{r['section_b']}` | {r['part_b']} (`{r['ldraw_b']}`) | {r['aabb_overlap_mm']} |"
        )

    md += [
        "",
        f"## Moderate Interferences (`0.4 – 1.5 mm`, `{len(moderate)}` pairs)",
        "",
        "| Penetration (mm) | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |",
        "|---:|---|---|---|---|---|",
    ]
    for r in moderate:
        md.append(
            f"| {r['penetration_mm']:.2f} | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | `{r['section_b']}` | {r['part_b']} (`{r['ldraw_b']}`) | {r['aabb_overlap_mm']} |"
        )

    md += [
        "",
        f"## Unmodified Stock-Internal Pairs (Top 15 of `{len(stock_hits)}` — inherited from DBIX 72037 reconstruction)",
        "",
        f"- Severe (`> 1.5 mm`): `{summary['stock_internal_unchanged_summary']['severe_gt_1_5mm']}` | Moderate (`0.4–1.5 mm`): `{summary['stock_internal_unchanged_summary']['moderate_0_4_to_1_5mm']}` | Grazing (`<= 0.4 mm`): `{summary['stock_internal_unchanged_summary']['grazing_le_0_4mm']}`",
        "",
        "| Penetration (mm) | Section | Part A (`LDraw`) | Part B (`LDraw`) |",
        "|---:|---|---|---|",
    ]
    for r in stock_hits[:15]:
        md.append(f"| {r['penetration_mm']:.2f} | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | {r['part_b']} (`{r['ldraw_b']}`) |")

    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n=== AUDIT SUMMARY ===")
    print(f"Total pairs evaluated : {total_pairs:,} in {summary['runtime_seconds']:.2f}s")
    print(f"Categories            : {dict(cat_counts)}")
    print(f"Kart interferences    : total={len(v5_hits)} | severe(>1.5mm)={len(severe)} | moderate(0.4..1.5mm)={len(moderate)} | grazing(<=0.4mm)={len(grazing)}")
    print("Top section pairs (>0.4mm):")
    for row in summary["v5_interference_by_section_pair_gt_0_4mm"][:20]:
        print(f"  {row['sections']:50s}: {row['count']:3d} pairs (max {row['max_penetration_mm']:.2f} mm)")


if __name__ == "__main__":
    main()
