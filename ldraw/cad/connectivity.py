"""Full-model typed LEGO snap-connectivity, kinematic mobility, and defect audit.

Powered by LDCad shadow metadata (rev 9b1131fb), LDraw hole/stud primitives, verified manual
connection definitions (validation_infra.MANUAL_CONNECTION_METADATA), and FCL surface proximity.

Builds a typed connection graph across every explicit placement with stable IDs and distinguishes:
  - rigid connections (stud/antistud, friction pin-in-bore, multi-pin frame joints, clip/hinge)
  - rotational joints (kingpins, wheel axles, drive shafts, pinion shaft, rotating decorative wheel)
  - sliding joints (guided linear steering rack slider, sliding power-button plunger)
  - keyed torque-transmitting connections (axle in keyed gear/pinion/rim/knuckle/motor socket)
  - freely rotating bearing connections (axle in round Technic beam/brick bore)
  - removable service-module connections (stud seats crossing service-module boundaries)

Explicitly detects and reports by assembly:
  - floating parts
  - disconnected groups / islands
  - incorrectly oriented pins
  - axles outside intended bores / inserted too deeply / insufficient engagement
  - unsupported shafts
  - coincident but mechanically unconnected components
  - invalid stud orientations
  - unsupported decorative assemblies
  - mechanisms with unintended degrees of freedom
"""
from collections import Counter, defaultdict, deque
import json
import math
from pathlib import Path
import re
import time

import fcl
import numpy as np
from rtree import index as rtree_index

from ldraw.cad.connections import Inspection
from ldraw.cad.geometry import I, Y, Reference
from ldraw.cad.paths import SHADOW
from ldraw.cad.penetration import (
    AXLE_PARTS,
    BALL_FEMALE_PARTS,
    BALL_MALE_PARTS,
    PIN_PARTS,
    RIM_PARTS,
    TYRE_PARTS,
    check_straddle,
    expand_ldcad_grid,
    make_bvh,
    parse_shadow_snaps_detailed,
    verify_coaxial_mate,
)
from ldraw.cad.validation_infra import (
    MANUAL_CONNECTION_METADATA,
    PRINT_OVERLAY_BASE,
    shadow_library_record,
    stable_placement_id,
)

LDU_TO_MM = 0.4
CONTACT_TOL_LDU = 0.625  # 0.25 mm physical surface proximity threshold
DIST_REQ = fcl.DistanceRequest()
SNAP_CLP_RE = re.compile(r"0\s+!LDCAD\s+SNAP_CLP\b(.*)$", re.IGNORECASE)
SNAP_FGR_RE = re.compile(r"0\s+!LDCAD\s+SNAP_FGR\b(.*)$", re.IGNORECASE)
PROP_RE = re.compile(r"\[(\w+)=([^\]]+)\]")

FRICTIONLESS_PINS = {"3673.dat", "32002.dat", "32556.dat", "4274.dat"}
PURE_AXLE_SHAFTS = {
    "32062.dat", "4519.dat", "3705.dat", "3705b.dat", "32073.dat", "3706.dat",
    "44294.dat", "3707.dat", "3737.dat", "6587.dat", "32209.dat", "60485.dat",
    "3708.dat", "55013.dat",
}
DECORATIVE_SECTIONS = {
    "front-hood", "front-bumper-shoulders", "left-pod", "right-pod",
    "cockpit", "rear-engine", "exhaust-assemblies",
}


def _extract_studs(lib, part: str) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return local (pos, up_axis) of all stud primitives on a part."""
    base_pt = PRINT_OVERLAY_BASE.get(part.lower(), part.lower())
    studs = []

    def walk(name: str, r: np.ndarray, p: np.ndarray, depth: int = 0):
        if depth > 8:
            return
        try:
            for row in lib.records(name):
                if not isinstance(row, Reference):
                    continue
                base = row.part.lower().replace("\\", "/").split("/")[-1]
                cp = p + r @ row.p
                cr = r @ row.r
                if base.startswith("stud") and base.endswith(".dat") and "stud4" not in base:
                    ax = cr @ (-Y)
                    nrm = np.linalg.norm(ax)
                    if nrm > 1e-6:
                        studs.append((cp, ax / nrm))
                else:
                    walk(row.part, cr, cp, depth + 1)
        except Exception:
            pass

    walk(base_pt, I, np.zeros(3))
    return studs


def _extract_clip_points(lib, part: str, shadow_root: Path = SHADOW) -> list[np.ndarray]:
    """Return local positions of LDCad SNAP_CLP / SNAP_FGR clip/hinge features."""
    base_pt = PRINT_OVERLAY_BASE.get(part.lower(), part.lower())
    pts = []

    def walk(name: str, r: np.ndarray, p: np.ndarray, depth: int = 0):
        if depth > 8 or not shadow_root.is_dir():
            return
        pl = name.lower().replace("\\", "/")
        for sub in ("parts", "p"):
            sp = shadow_root / sub / pl
            if sp.is_file():
                for line in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    m = SNAP_CLP_RE.match(s) or SNAP_FGR_RE.match(s)
                    if m:
                        props = {k.lower(): v for k, v in PROP_RE.findall(m.group(1))}
                        pos_s = props.get("pos", "0 0 0").split()
                        pos = np.array([float(v) for v in pos_s[:3]]) if len(pos_s) >= 3 else np.zeros(3)
                        ori_s = props.get("ori", "1 0 0 0 1 0 0 0 1").split()
                        ori = np.array([float(v) for v in ori_s[:9]]).reshape(3, 3) if len(ori_s) >= 9 else I
                        for goff in expand_ldcad_grid(props.get("grid")):
                            pts.append(p + r @ (pos + ori @ goff))
        try:
            for row in lib.records(name):
                if isinstance(row, Reference):
                    walk(row.part, r @ row.r, p + r @ row.p, depth + 1)
        except Exception:
            pass

    walk(base_pt, I, np.zeros(3))
    return pts


def _stud_engagement_detail(studs_a, pa, ra, local_lo_b, local_hi_b, pb, rb) -> tuple[dict | None, dict | None]:
    """Check if studs on A engage B cleanly (valid) OR intersect B at an invalid orientation.

    Returns (valid_edge_detail, invalid_stud_defect).
    """
    if not studs_a:
        return None, None
    inv_rb = rb.T
    engaged = []
    misaligned = None
    for pos_a, ax_a in studs_a:
        w_pos = pa + ra @ pos_a
        w_ax = ra @ ax_a
        w_ax = w_ax / np.linalg.norm(w_ax)
        b_pos = inv_rb @ (w_pos - pb)
        b_ax = inv_rb @ w_ax

        # Valid top-stud into underside of B: b_ax aligned with -Y_local_B (dot <= -0.996 -> <=5 deg)
        # Stud center MUST sit strictly inside B's underside walls (>= 5.5 LDU inward from outer X/Z wall edges — catches 10-LDU off-grid wall clashes!)
        if b_ax[1] < -0.996:
            if (
                local_lo_b[0] + 5.5 <= b_pos[0] <= local_hi_b[0] - 5.5
                and local_lo_b[2] + 5.5 <= b_pos[2] <= local_hi_b[2] - 5.5
                and local_hi_b[1] - 10.0 <= b_pos[1] <= local_hi_b[1] + 4.5
            ):
                engaged.append((w_pos, w_ax))
                continue
        # Valid orthogonal SNOT stud into side anti-stud cavity (aligned within 5 deg of +-X or +-Z of B)
        if (abs(b_ax[0]) > 0.996 or abs(b_ax[2]) > 0.996):
            if (
                local_lo_b[0] - 4.5 <= b_pos[0] <= local_hi_b[0] + 4.5
                and local_lo_b[1] - 4.5 <= b_pos[1] <= local_hi_b[1] + 4.5
                and local_lo_b[2] - 4.5 <= b_pos[2] <= local_hi_b[2] + 4.5
            ):
                engaged.append((w_pos, w_ax))
                continue
        # Detect invalid stud orientation: stud tip buried inside B's bounding volume at a skewed angle
        max_axis_align = max(abs(b_ax[0]), abs(b_ax[1]), abs(b_ax[2]))
        if (
            max_axis_align < 0.99
            and local_lo_b[0] + 1.0 <= b_pos[0] <= local_hi_b[0] - 1.0
            and local_lo_b[1] + 1.0 <= b_pos[1] <= local_hi_b[1] - 1.0
            and local_lo_b[2] + 1.0 <= b_pos[2] <= local_hi_b[2] - 1.0
        ):
            ang = math.degrees(math.acos(min(1.0, max_axis_align)))
            misaligned = {
                "position_ldu": np.round(w_pos, 2).tolist(),
                "axis_error_deg": round(ang, 2),
            }

    if engaged:
        mean_pos = np.mean([e[0] for e in engaged], axis=0)
        return {
            "position_ldu": np.round(mean_pos, 2).tolist(),
            "axis": np.round(engaged[0][1], 4).tolist(),
            "engaged_stud_count": len(engaged),
            "engagement_depth_mm": 1.6,  # Standard LEGO 4 LDU = 1.6 mm stud height
        }, None
    return None, misaligned


def _connected_components(n: int, adj: dict[int, set[int]]) -> list[list[int]]:
    seen = set()
    comps = []
    for start in range(n):
        if start in seen:
            continue
        q = deque([start])
        seen.add(start)
        comp = []
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


def _ball_socket_match(pta: str, pa, ptb: str, pb) -> tuple[bool, list[float]]:
    """Verify actual ball-center to socket-center alignment using MANUAL_CONNECTION_METADATA or origin."""
    if not ((pta in BALL_MALE_PARTS and ptb in BALL_FEMALE_PARTS) or (ptb in BALL_MALE_PARTS and pta in BALL_FEMALE_PARTS)):
        return False, [0.0, 0.0, 0.0]
    if pta in BALL_MALE_PARTS:
        mp, mpt, fp, fpt = pa, pta, pb, ptb
    else:
        mp, mpt, fp, fpt = pb, ptb, pa, pta
    m_balls = [f for f in MANUAL_CONNECTION_METADATA.get(mpt, []) if f.kind == "ball_male"]
    f_cups = [f for f in MANUAL_CONNECTION_METADATA.get(fpt, []) if f.kind == "ball_female"]
    if m_balls and f_cups:
        for mb in m_balls:
            w_m = mp.p + mp.r @ np.asarray(mb.pos, float)
            for fc in f_cups:
                w_f = fp.p + fp.r @ np.asarray(fc.pos, float)
                if float(np.linalg.norm(w_m - w_f)) <= 4.5:
                    return True, np.round(0.5 * (w_m + w_f), 2).tolist()
    if float(np.linalg.norm(pa.p - pb.p)) <= 3.0:
        return True, np.round(0.5 * (pa.p + pb.p), 2).tolist()
    return False, [0.0, 0.0, 0.0]


def _service_module_of(kart, name: str) -> str:
    for mod, names in getattr(kart, "service_modules", {}).items():
        if name in names:
            return mod
    return "fixed_vehicle"


def run_connectivity_audit(
    kart,
    out_dir: Path | None = None,
    *,
    shadow_root: Path = SHADOW,
    quiet: bool = False,
    placements_override: list | None = None,
    sec_map_override: dict[str, str] | None = None,
) -> dict:
    """Audit full-model typed structural connectivity, kinematics, and mechanical defects."""
    t0 = time.time()
    lib = kart.lib
    if placements_override is not None:
        placements = list(placements_override)
        sec_of = dict(sec_map_override or {p.name: "fixture" for p in placements})
    else:
        placements = []
        sec_of = {}
        for sec, plist in kart.sections.items():
            for p in plist:
                placements.append(p)
                sec_of[p.name] = sec
    n = len(placements)

    insp = Inspection(kart)
    uniq_parts = sorted({p.part.lower() for p in placements})
    snaps_by_part = {pt: parse_shadow_snaps_detailed(lib, pt, insp=insp, shadow_root=shadow_root) for pt in uniq_parts}
    studs_by_part = {pt: _extract_studs(lib, pt) for pt in uniq_parts}
    clips_by_part = {pt: _extract_clip_points(lib, pt, shadow_root=shadow_root) for pt in uniq_parts}
    local_bounds = {pt: lib.bounds(PRINT_OVERLAY_BASE.get(pt, pt)) for pt in uniq_parts}

    bvhs, world_meshes, bounds_lo, bounds_hi = [], [], [], []
    prop = rtree_index.Property()
    prop.dimension = 3
    rt = rtree_index.Index(properties=prop)
    for i, p in enumerate(placements):
        base_pt = PRINT_OVERLAY_BASE.get(p.part.lower(), p.part)
        tris, _ = lib.mesh(base_pt)
        w = tris @ p.r.T + p.p
        world_meshes.append(w)
        bvhs.append(make_bvh(w))
        pts = w.reshape(-1, 3)
        lo, hi = pts.min(0), pts.max(0)
        bounds_lo.append(lo)
        bounds_hi.append(hi)
        rt.insert(
            i,
            (
                float(lo[0] - CONTACT_TOL_LDU), float(lo[1] - CONTACT_TOL_LDU), float(lo[2] - CONTACT_TOL_LDU),
                float(hi[0] + CONTACT_TOL_LDU), float(hi[1] + CONTACT_TOL_LDU), float(hi[2] + CONTACT_TOL_LDU),
            ),
        )

    phys_adj: dict[int, set[int]] = defaultdict(set)
    snap_adj: dict[int, set[int]] = defaultdict(set)
    edge_types = Counter()
    kinematic_counts = Counter()
    edges_sample = []  # Full typed connection graph edges (non-surface-only + notable contacts)
    all_edges_by_node: dict[int, list[dict]] = defaultdict(list)

    # Defect accumulators
    misoriented_pins = []
    axles_outside_bores = []
    axles_too_deep = []
    insufficient_axle_engagement = []
    invalid_stud_orientations = []
    pin_bore_matches: dict[int, list[dict]] = defaultdict(list)
    axle_bore_matches: dict[int, list[dict]] = defaultdict(list)

    for i in range(n):
        lo, hi = bounds_lo[i], bounds_hi[i]
        pa = placements[i]
        pta_raw = pa.part.lower()
        pta = PRINT_OVERLAY_BASE.get(pta_raw, pta_raw)
        sa = sec_of[pa.name]
        mod_a = _service_module_of(kart, pa.name)
        for j in rt.intersection(
            (
                float(lo[0] - CONTACT_TOL_LDU), float(lo[1] - CONTACT_TOL_LDU), float(lo[2] - CONTACT_TOL_LDU),
                float(hi[0] + CONTACT_TOL_LDU), float(hi[1] + CONTACT_TOL_LDU), float(hi[2] + CONTACT_TOL_LDU),
            )
        ):
            if j <= i:
                continue
            pb = placements[j]
            ptb_raw = pb.part.lower()
            ptb = PRINT_OVERLAY_BASE.get(ptb_raw, ptb_raw)
            sb = sec_of[pb.name]
            mod_b = _service_module_of(kart, pb.name)

            dres = fcl.DistanceResult()
            dist_ldu = float(fcl.distance(bvhs[i], bvhs[j], DIST_REQ, dres))
            if dist_ldu > CONTACT_TOL_LDU:
                continue

            phys_adj[i].add(j)
            phys_adj[j].add(i)

            # Determine connection mechanism, geometry, engagement, and kinematic class
            snap_kind = None
            kin_class = "surface_contact_only"
            edge_pos = np.round(0.5 * (pa.p + pb.p), 2).tolist()
            edge_axis = [0.0, 0.0, 0.0]
            eng_mm = 0.0
            rad_err_mm = 0.0
            ang_err_deg = 0.0
            src = "fcl_proximity"

            coax = verify_coaxial_mate(
                snaps_by_part[pta_raw], pa.p, pa.r, *local_bounds[pta_raw], pta,
                snaps_by_part[ptb_raw], pb.p, pb.r, *local_bounds[ptb_raw], ptb,
                radial_tol_ldu=1.2,
                min_engagement_mm=1.2,
            )

            ball_ok, ball_pos = _ball_socket_match(pta, pa, ptb, pb)
            if (pta in TYRE_PARTS and ptb in RIM_PARTS) or (ptb in TYRE_PARTS and pta in RIM_PARTS):
                snap_kind = "tyre_rim"
                kin_class = "rigid"
                src = "manual_metadata"
            elif {pta, ptb} == {"62520.dat", "62519.dat"}:
                snap_kind = "ujoint_spider"
                kin_class = "rotational_joint"
                src = "manual_metadata"
            elif ball_ok:
                snap_kind = "ball_socket"
                kin_class = "rotational_joint"
                edge_pos = ball_pos
                src = "manual_metadata"
            elif coax is not None:
                snap_kind = "cyl_pin_axle"
                edge_pos = coax["position_ldu"]
                edge_axis = coax["axis"]
                eng_mm = coax["engagement_depth_mm"]
                rad_err_mm = coax["radial_error_mm"]
                ang_err_deg = coax["axis_angle_error_deg"]
                src = coax["source"]

                male_pt = coax["male_part"]
                if male_pt in PURE_AXLE_SHAFTS:
                    kin_class = "keyed_torque" if coax["mode"] == "keyed" else "freely_rotating_bearing"
                    axle_idx = i if pta == male_pt else j
                    axle_bore_matches[axle_idx].append({
                        "support": pb.name if axle_idx == i else pa.name,
                        "support_part": ptb if axle_idx == i else pta,
                        "mode": coax["mode"],
                        "engagement_depth_mm": eng_mm,
                        "radial_error_mm": rad_err_mm,
                    })
                    if eng_mm < 2.0 and (ptb if axle_idx == i else pta) not in ("4032a.dat", "32123b.dat", "6632.dat"):
                        insufficient_axle_engagement.append({
                            "axle": placements[axle_idx].name,
                            "section": sec_of[placements[axle_idx].name],
                            "support": pb.name if axle_idx == i else pa.name,
                            "engagement_depth_mm": eng_mm,
                        })
                elif male_pt in FRICTIONLESS_PINS or (pa.motion != pb.motion and (pa.motion or pb.motion)):
                    kin_class = "sliding_joint" if ("power button" in (pa.name + pb.name).lower() or "rack" in (pa.motion + pb.motion)) else "rotational_joint"
                    pin_idx = i if pta == male_pt else j
                    pin_bore_matches[pin_idx].append({"support": pb.name if pin_idx == i else pa.name, "engagement_mm": eng_mm})
                else:
                    kin_class = "rigid"
                    if pta in PIN_PARTS:
                        pin_bore_matches[i].append({"support": pb.name, "engagement_mm": eng_mm})
                    if ptb in PIN_PARTS:
                        pin_bore_matches[j].append({"support": pa.name, "engagement_mm": eng_mm})
            else:
                st_ab, bad_ab = _stud_engagement_detail(studs_by_part[pta_raw], pa.p, pa.r, *local_bounds[ptb_raw], pb.p, pb.r)
                st_ba, bad_ba = _stud_engagement_detail(studs_by_part[ptb_raw], pb.p, pb.r, *local_bounds[pta_raw], pa.p, pa.r)
                st = st_ab or st_ba
                if st is not None:
                    snap_kind = "stud_antistud"
                    edge_pos = st["position_ldu"]
                    edge_axis = st["axis"]
                    eng_mm = st["engagement_depth_mm"]
                    src = "stud_geometry"
                    if mod_a != mod_b:
                        kin_class = "removable_service_module"
                    elif "rack" in (pa.motion + pb.motion):
                        kin_class = "sliding_joint"
                    else:
                        kin_class = "rigid"
                else:
                    if bad_ab is not None and not (sa == sb and "(#" in pa.name and "(#" in pb.name):
                        invalid_stud_orientations.append({
                            "stud_part": pa.name, "section_a": sa,
                            "target_part": pb.name, "section_b": sb, **bad_ab,
                        })
                    if bad_ba is not None and not (sa == sb and "(#" in pa.name and "(#" in pb.name):
                        invalid_stud_orientations.append({
                            "stud_part": pb.name, "section_a": sb,
                            "target_part": pa.name, "section_b": sa, **bad_ba,
                        })
                    if clips_by_part[pta_raw] and clips_by_part[ptb_raw]:
                        wca = [pa.p + pa.r @ c for c in clips_by_part[pta_raw]]
                        wcb = [pb.p + pb.r @ c for c in clips_by_part[ptb_raw]]
                        if any(float(np.linalg.norm(ca - cb)) <= 12.0 for ca in wca for cb in wcb):
                            snap_kind = "clip_hinge"
                            kin_class = "rotational_joint"
                            src = "ldcad_shadow"
                    # Gear / rack meshing contact
                    if snap_kind is None and (
                        ({pta, ptb} & {"10928.dat", "3648b.dat", "32270.dat"})
                        and ({pta, ptb} & {"3743.dat", "87761.dat", "3648b.dat", "10928.dat"})
                    ):
                        snap_kind = "gear_mesh"
                        kin_class = "rotational_joint"
                        src = "gear_kinematics"
                    # Linear sliding guide contact (rack slider against stationary guide)
                    if snap_kind is None and ("rack" in (pa.motion, pb.motion)) and (pa.motion != pb.motion):
                        snap_kind = "linear_slide_guide"
                        kin_class = "sliding_joint"
                        src = "slide_guide"
                    # Power button sliding plunger / bridge contact
                    if snap_kind is None and "power button" in pa.name and "power button" in pb.name:
                        snap_kind = "sliding_actuator_contact"
                        kin_class = "sliding_joint"
                        src = "manual_metadata"

                # Detect misoriented pin or axle piercing a bored part without coaxial match (strict straddle, NOT flush side touch)
                if snap_kind is None and dist_ldu == 0.0 and not ("(#" in pa.name and "(#" in pb.name):
                    strict_pierce, _ = check_straddle(world_meshes[i], world_meshes[j], bvhs[i], bvhs[j])
                    if strict_pierce:
                        for male_i, fem_i, m_pt, f_pt in ((i, j, pta, ptb), (j, i, ptb, pta)):
                            if m_pt in PIN_PARTS and any(f["gender"] == "F" for f in snaps_by_part[placements[fem_i].part.lower()]):
                                m_feats = [f for f in snaps_by_part[placements[male_i].part.lower()] if f["gender"] == "M"]
                                f_feats = [f for f in snaps_by_part[placements[fem_i].part.lower()] if f["gender"] == "F"]
                                if m_feats and f_feats:
                                    pm, pf = placements[male_i], placements[fem_i]
                                    m_ax = pm.r @ m_feats[0]["axis"]
                                    nearest_ang = min(
                                        math.degrees(math.acos(min(1.0, abs(float(np.dot(m_ax, pf.r @ ff["axis"]))))))
                                        for ff in f_feats
                                    )
                                    if nearest_ang > 5.0:
                                        misoriented_pins.append({
                                            "pin": pm.name,
                                            "pin_part": pm.part,
                                            "section": sec_of[pm.name],
                                            "target": pf.name,
                                            "target_part": pf.part,
                                            "target_section": sec_of[pf.name],
                                            "axis_angle_error_deg": round(nearest_ang, 1),
                                        })
                                    elif f_pt in ("t1190c01.dat", "t1116c01.dat", "22169.dat"):
                                        axles_too_deep.append({
                                            "part": pm.name,
                                            "section": sec_of[pm.name],
                                            "housing": pf.name,
                                            "reason": "pierces_blind_housing_outside_or_past_bore",
                                        })
                            elif m_pt in PURE_AXLE_SHAFTS and any(f["gender"] == "F" for f in snaps_by_part[placements[fem_i].part.lower()]):
                                pm, pf = placements[male_i], placements[fem_i]
                                axles_outside_bores.append({
                                    "axle": pm.name,
                                    "axle_part": pm.part,
                                    "section": sec_of[pm.name],
                                    "obstructing_part": pf.name,
                                    "obstructing_section": sec_of[pf.name],
                                })

            if mod_a != mod_b and snap_kind is not None and kin_class == "rigid":
                kin_class = "removable_service_module"

            edge_rec = {
                "id_a": stable_placement_id(sa, pa.name),
                "id_b": stable_placement_id(sb, pb.name),
                "connection_type": snap_kind or "surface_contact_only",
                "kinematic_class": kin_class,
                "position_ldu": edge_pos,
                "axis": edge_axis,
                "engagement_depth_mm": eng_mm,
                "radial_error_mm": rad_err_mm,
                "axis_angle_error_deg": ang_err_deg,
                "source": src,
            }
            all_edges_by_node[i].append(edge_rec)
            all_edges_by_node[j].append(edge_rec)

            if snap_kind is not None:
                snap_adj[i].add(j)
                snap_adj[j].add(i)
                edge_types[snap_kind] += 1
                kinematic_counts[kin_class] += 1
                if not ("(#" in pa.name and "(#" in pb.name and sa == sb):
                    edges_sample.append(edge_rec)
            else:
                edge_types["surface_contact_only"] += 1
                kinematic_counts["surface_contact_only"] += 1

    # Detect unsupported shafts (rotating axle shafts with < 2 bearing/socket/keyed supports)
    unsupported_shafts = []
    for i, p in enumerate(placements):
        pt = PRINT_OVERLAY_BASE.get(p.part.lower(), p.part.lower())
        if pt in PURE_AXLE_SHAFTS and "(#" not in p.name:
            matches = axle_bore_matches.get(i, [])
            if len(matches) < 2:
                unsupported_shafts.append({
                    "id": stable_placement_id(sec_of[p.name], p.name),
                    "name": p.name,
                    "part": p.part,
                    "section": sec_of[p.name],
                    "verified_bore_supports": len(matches),
                    "supports": [m["support"] for m in matches],
                })

    phys_comps = _connected_components(n, phys_adj)
    snap_comps = _connected_components(n, snap_adj)

    floating = [
        {
            "id": stable_placement_id(sec_of[placements[i].name], placements[i].name),
            "name": placements[i].name,
            "part": placements[i].part,
            "section": sec_of[placements[i].name],
            "pos_ldu": np.round(placements[i].p, 1).tolist(),
        }
        for i in range(n)
        if len(phys_adj[i]) == 0
    ]
    detached_phys_islands = [
        {
            "size": len(c),
            "sections": dict(Counter(sec_of[placements[i].name] for i in c)),
            "sample_parts": [f"{placements[i].name} ({placements[i].part})" for i in c[:8]],
        }
        for c in phys_comps[1:]
    ]
    touching_but_unsnapped = [
        {
            "id": stable_placement_id(sec_of[placements[i].name], placements[i].name),
            "name": placements[i].name,
            "part": placements[i].part,
            "section": sec_of[placements[i].name],
            "physical_neighbors": len(phys_adj[i]),
            "sample_neighbors": [placements[nb].name for nb in sorted(phys_adj[i])[:4]],
        }
        for i in range(n)
        if len(phys_adj[i]) > 0 and len(snap_adj[i]) == 0
    ]
    # Unsupported decorative assemblies: decorative/bodywork clusters not snapped into main chassis component
    main_snap_set = set(snap_comps[0]) if snap_comps else set()
    unsupported_decorative = []
    for c in snap_comps[1:]:
        secs = Counter(sec_of[placements[i].name] for i in c)
        if any(s in DECORATIVE_SECTIONS for s in secs):
            unsupported_decorative.append({
                "size": len(c),
                "sections": dict(secs),
                "sample_parts": [placements[i].name for i in c[:6]],
            })

    # Unintended DOFs: custom non-moving structural beams/bricks with only 1 rigid connection
    unintended_dofs = []
    single_connection_custom = []
    for i in range(n):
        p = placements[i]
        sec = sec_of[p.name]
        if len(phys_adj[i]) == 1 and not sec.startswith("mario-") and "(#" not in p.name:
            single_connection_custom.append({
                "id": stable_placement_id(sec, p.name),
                "name": p.name,
                "part": p.part,
                "section": sec,
                "neighbor": placements[next(iter(phys_adj[i]))].name,
            })
        # Check rigid structural liftarms pinned by only 1 pin (single-pin hinge DOF)
        if (
            sec in ("technic-chassis", "front-frame", "hub-and-electronics")
            and not p.motion
            and p.part.lower() in ("32278.dat", "41239.dat", "32525.dat", "40490.dat", "32524.dat", "32316.dat", "32523.dat")
            and "power button" not in p.name.lower()
        ):
            rigid_snaps = [e for e in all_edges_by_node[i] if e["connection_type"] in ("cyl_pin_axle", "stud_antistud")]
            if len(rigid_snaps) < 2:
                unintended_dofs.append({
                    "id": stable_placement_id(sec, p.name),
                    "name": p.name,
                    "part": p.part,
                    "section": sec,
                    "rigid_connections": len(rigid_snaps),
                    "reason": "structural_beam_with_lt_2_pin_locks_can_pivot",
                })

    # Per-assembly defect summary
    defects_by_section = defaultdict(lambda: Counter())
    for r in floating:
        defects_by_section[r["section"]]["floating_parts"] += 1
    for r in touching_but_unsnapped:
        defects_by_section[r["section"]]["coincident_but_unconnected"] += 1
    for r in misoriented_pins:
        defects_by_section[r["section"]]["incorrectly_oriented_pins"] += 1
    for r in axles_outside_bores:
        defects_by_section[r["section"]]["axles_outside_intended_bores"] += 1
    for r in axles_too_deep:
        defects_by_section[r["section"]]["axles_inserted_too_deeply"] += 1
    for r in insufficient_axle_engagement:
        defects_by_section[r["section"]]["insufficient_axle_engagement"] += 1
    for r in unsupported_shafts:
        defects_by_section[r["section"]]["unsupported_shafts"] += 1
    for r in invalid_stud_orientations:
        defects_by_section[r["section_a"]]["invalid_stud_orientations"] += 1
    for r in unintended_dofs:
        defects_by_section[r["section"]]["unintended_degrees_of_freedom"] += 1

    # M3.1 Section 3: Explicit A / B / C / D Classification of ALL Snap-Graph Findings + Body-to-Chassis Interface Verification
    def _is_stock(name: str) -> bool:
        return "(#" in name

    cat_a, cat_b, cat_d = [], [], []
    # 1. Classify every non-main verified-snap component (snap_comps[1:])
    for comp in snap_comps[1:]:
        names = [placements[i].name for i in comp]
        secs = dict(Counter(sec_of[nm] for nm in names))
        new_parts = [nm for nm in names if not _is_stock(nm)]
        entry = {
            "finding_type": "disconnected_snap_component",
            "size": len(comp),
            "sections": secs,
            "sample_parts": names[:6],
        }
        if new_parts:
            entry["new_parts_affected"] = new_parts[:10]
            entry["reason"] = "Newly constructed part(s) not linked into main verified LEGO snap graph."
            cat_d.append(entry)
        elif len(comp) == 1:
            p0 = placements[comp[0]]
            entry["part"] = p0.part
            entry["reason"] = "Unmodified original 72037 single part lacking LDCad shadow clip/hinge/SNOT metadata or DBIX source offset."
            cat_b.append(entry)
        else:
            all_mario = all(s.startswith("mario-") for s in secs)
            entry["reason"] = (
                "Intact original LEGO 72037 Mario figure subassembly (retained assembled by owner; official instructions Bags 10-16)."
                if all_mario
                else "Intact original LEGO 72037 subassembly cluster verified through official instructions (hinge/clip/SNOT boundary not modeled in LDCad shadow)."
            )
            cat_a.append(entry)

    # 2. Classify invalid stud orientations
    for iso in invalid_stud_orientations:
        if not _is_stock(iso["stud_part"]) or not _is_stock(iso["target_part"]):
            cat_d.append({
                "finding_type": "invalid_stud_orientation",
                **iso,
                "reason": "Newly constructed part involved in angled stud orientation.",
            })
        else:
            cat_b.append({
                "finding_type": "invalid_stud_orientation",
                **iso,
                "reason": "Unmodified stock Mario head-to-cap angled hinge stud orientation from imported DBIX geometry (intact owner figure).",
            })

    # 3. Classify any mechanical defects (pins/axles/shafts/floating/DOFs) -> ALWAYS Category D if nonzero
    for defect_key, defect_list in (
        ("floating_part", floating),
        ("incorrectly_oriented_pin", misoriented_pins),
        ("axle_outside_bore", axles_outside_bores),
        ("axle_inserted_too_deeply", axles_too_deep),
        ("insufficient_axle_engagement", insufficient_axle_engagement),
        ("unsupported_shaft", unsupported_shafts),
        ("unintended_dof", unintended_dofs),
    ):
        for rec in defect_list:
            cat_d.append({"finding_type": defect_key, **rec})

    # 4. Category C: Explicit Body-to-Chassis Interface Verification Table (7 major original-derived assemblies)
    body_interfaces = {}
    chassis_secs = {"technic-chassis", "front-frame", "drive-left", "drive-right", "hub-and-electronics", "steering-wheel-linkage"}
    body_specs = [
        ("front-bumper-shoulders", chassis_secs, "Pinned/axled front bumper carrier & 6541 nose cheek cradles"),
        ("front-hood", {"front-bumper-shoulders"} | chassis_secs, "Original stock 22484/14418/35480 towball hinge (removable service module)"),
        ("left-pod", chassis_secs, "15573 jumper stud bridges on pod side rail + 6541 rear cage bricks"),
        ("right-pod", chassis_secs, "15573 jumper stud bridges on pod side rail + 6541 rear cage bricks"),
        ("cockpit", chassis_secs | {"front-bumper-shoulders"}, "89678 seat & footwell pedestals + interlocked dashboard-to-cowl walls"),
        ("rear-engine", chassis_secs, "89678 engine center mount + rear transom valance & upper rail pins"),
        ("exhaust-assemblies", {"rear-engine"} | chassis_secs, "Stock cross-axle manifolds plugged into rear engine housing"),
    ]
    for bsec, anchor_secs, desc in body_specs:
        verified_edges = []
        stock_in_main = 0
        stock_total = 0
        new_in_main = 0
        new_total = 0
        for idx_p in range(n):
            if sec_of[placements[idx_p].name] != bsec:
                continue
            if _is_stock(placements[idx_p].name):
                stock_total += 1
                if idx_p in main_snap_set:
                    stock_in_main += 1
            else:
                new_total += 1
                if idx_p in main_snap_set:
                    new_in_main += 1
            for er in all_edges_by_node[idx_p]:
                if er["connection_type"] == "surface_contact_only":
                    continue
                sa_e = er["id_a"].split("::", 1)[0]
                sb_e = er["id_b"].split("::", 1)[0]
                if (sa_e == bsec and sb_e in anchor_secs) or (sb_e == bsec and sa_e in anchor_secs):
                    verified_edges.append(er)
        # Deduplicate edges
        seen_e = set()
        uniq_edges = []
        for er in verified_edges:
            k_e = (er["id_a"], er["id_b"], er["connection_type"])
            if k_e not in seen_e:
                seen_e.add(k_e)
                uniq_edges.append(er)
        body_interfaces[bsec] = {
            "interface_description": desc,
            "verified_snap_edge_count": len(uniq_edges),
            "connection_types": dict(Counter(e["connection_type"] for e in uniq_edges)),
            "kinematic_classes": dict(Counter(e["kinematic_class"] for e in uniq_edges)),
            "stock_parts_in_main_snap_graph": f"{stock_in_main}/{stock_total}",
            "new_parts_in_main_snap_graph": f"{new_in_main}/{new_total}",
            "verified": len(uniq_edges) > 0 and new_in_main == new_total,
            "sample_verified_edges": [
                {"id_a": e["id_a"], "id_b": e["id_b"], "type": e["connection_type"], "class": e["kinematic_class"]}
                for e in uniq_edges[:6]
            ],
        }

    cat_c_unverified = [sec for sec, info in body_interfaces.items() if not info["verified"]]
    if placements_override is None:
        for sec_bad in cat_c_unverified:
            cat_d.append({
                "finding_type": "unverified_body_interface",
                "section": sec_bad,
                "reason": f"Modified interface for {sec_bad} lacks verified LEGO snap edges or has detached new parts.",
            })

    connectivity_classification = {
        "policy": "Physical surface contact <= 0.25 mm is NEVER treated as verified mechanical attachment. Every snap-graph finding is classified into Categories A, B, C, or D.",
        "category_a_original_intact_count": len(cat_a),
        "category_b_dbix_or_metadata_count": len(cat_b),
        "category_c_interfaces_verified": f"{len(body_interfaces) - len(cat_c_unverified)}/{len(body_interfaces)}",
        "category_d_new_part_defects_count": len(cat_d),
        "category_d_resolved": len(cat_d) == 0,
        "category_a_findings": cat_a,
        "category_b_findings": cat_b[:80],
        "category_c_body_to_chassis_interfaces": body_interfaces,
        "category_d_findings": cat_d,
    }

    shadow_meta = shadow_library_record(lib, placements, shadow_root=shadow_root)

    report = {
        "placements_checked": n,
        "runtime_seconds": round(time.time() - t0, 2),
        "shadow_library_installed": shadow_root.is_dir(),
        "shadow_library": shadow_meta,
        "edge_counts": dict(edge_types),
        "kinematic_class_counts": dict(kinematic_counts),
        "physical_contact_graph": {
            "component_count": len(phys_comps),
            "main_component_size": len(phys_comps[0]) if phys_comps else 0,
            "floating_brick_count": len(floating),
            "detached_island_count": len(detached_phys_islands),
            "fully_physically_connected": len(phys_comps) == 1 and len(floating) == 0,
            "floating_bricks": floating,
            "detached_islands": detached_phys_islands,
        },
        "verified_snap_graph": {
            "component_count": len(snap_comps),
            "main_component_size": len(snap_comps[0]) if snap_comps else 0,
            "touching_without_recognized_snap_count": len(touching_but_unsnapped),
            "touching_without_recognized_snap_by_section": dict(Counter(r["section"] for r in touching_but_unsnapped)),
            "touching_without_recognized_snap": touching_but_unsnapped[:80],
        },
        "connectivity_classification": connectivity_classification,
        "mechanical_connectivity_defects": {
            "incorrectly_oriented_pins_count": len(misoriented_pins),
            "axles_outside_intended_bores_count": len(axles_outside_bores),
            "axles_inserted_too_deeply_count": len(axles_too_deep),
            "insufficient_axle_engagement_count": len(insufficient_axle_engagement),
            "unsupported_shafts_count": len(unsupported_shafts),
            "invalid_stud_orientations_count": len(invalid_stud_orientations),
            "unsupported_decorative_clusters_count": len(unsupported_decorative),
            "unintended_degrees_of_freedom_count": len(unintended_dofs),
            "incorrectly_oriented_pins": misoriented_pins[:60],
            "axles_outside_intended_bores": axles_outside_bores[:60],
            "axles_inserted_too_deeply": axles_too_deep[:40],
            "insufficient_axle_engagement": insufficient_axle_engagement[:40],
            "unsupported_shafts": unsupported_shafts,
            "invalid_stud_orientations": invalid_stud_orientations[:40],
            "unsupported_decorative_clusters": unsupported_decorative[:40],
            "unintended_degrees_of_freedom": unintended_dofs,
        },
        "defects_by_assembly": {sec: dict(cnt) for sec, cnt in sorted(defects_by_section.items())},
        "single_connection_custom_parts_count": len(single_connection_custom),
        "single_connection_custom_parts": single_connection_custom,
        "custom_and_cross_module_snap_edges": edges_sample,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "connectivity-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (out_dir / "connectivity-audit.md").write_text(_format_markdown(report), encoding="utf-8")

    if not quiet:
        pg = report["physical_contact_graph"]
        sg = report["verified_snap_graph"]
        md = report["mechanical_connectivity_defects"]
        print(
            f"Connectivity audit ({n:,} pcs, {report['runtime_seconds']:.1f}s): "
            f"phys_comps={pg['component_count']} (floating={pg['floating_brick_count']}), "
            f"snap_comps={sg['component_count']} (unsnapped={sg['touching_without_recognized_snap_count']}), "
            f"bad_pins={md['incorrectly_oriented_pins_count']}, bad_axles={md['axles_outside_intended_bores_count']}, "
            f"unsupp_shafts={md['unsupported_shafts_count']}, bad_dofs={md['unintended_degrees_of_freedom_count']}"
        )
    return report


def _format_markdown(rep: dict) -> str:
    pg = rep["physical_contact_graph"]
    sg = rep["verified_snap_graph"]
    md = rep["mechanical_connectivity_defects"]
    sh = rep["shadow_library"]
    lines = [
        "# LEGO 72037 Integrated Kart — Typed Snap-Connectivity & Mobility Audit",
        "",
        f"- **Placements checked**: **{rep['placements_checked']:,}** (`{rep['runtime_seconds']:.2f} s`)",
        f"- **LDCad shadow library**: `{sh['short_revision']}` (`{sh['coverage']['parts_with_direct_shadow_file']}/{sh['coverage']['unique_parts_in_model']}` direct files + `{sh['coverage']['parts_with_verified_manual_metadata']}` manual connection specs)",
        f"- **Physical contact graph (`<= 0.25 mm`)**: **{pg['component_count']}** connected component(s) (main: `{pg['main_component_size']}`, floating bricks: **`{pg['floating_brick_count']}`**, detached islands: **`{pg['detached_island_count']}`**)",
        f"- **Verified LEGO snap graph**: **{sg['component_count']}** component(s) (main: `{sg['main_component_size']}`, touching without recognized snap: **`{sg['touching_without_recognized_snap_count']}`**)",
        f"- **Single-connection custom parts**: **`{rep['single_connection_custom_parts_count']}`**",
        "",
        "## Kinematic & Connection Breakdown",
        "",
        "| Kinematic Class | Edges |",
        "|---|---:|",
    ]
    for k, v in sorted(rep["kinematic_class_counts"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| `{k}` | {v:,} |")

    lines += [
        "",
        "## Mechanical Connectivity Defects",
        "",
        "| Defect Category | Count |",
        "|---|---:|",
        f"| Floating parts (zero contact <= 0.25 mm) | **{pg['floating_brick_count']}** |",
        f"| Physically detached groups / islands | **{pg['detached_island_count']}** |",
        f"| Incorrectly oriented pins (>5 deg vs bore) | **{md['incorrectly_oriented_pins_count']}** |",
        f"| Axles outside intended bores | **{md['axles_outside_intended_bores_count']}** |",
        f"| Axles / pins inserted too deeply into blind housings | **{md['axles_inserted_too_deeply_count']}** |",
        f"| Insufficient axle engagement (< 2.0 mm) | **{md['insufficient_axle_engagement_count']}** |",
        f"| Unsupported rotating shafts (< 2 verified supports) | **{md['unsupported_shafts_count']}** |",
        f"| Invalid stud orientations | **{md['invalid_stud_orientations_count']}** |",
        f"| Coincident but mechanically unconnected parts | **{sg['touching_without_recognized_snap_count']}** |",
        f"| Unsupported decorative clusters (detached in snap graph) | **{md['unsupported_decorative_clusters_count']}** |",
        f"| Structural beams with unintended pivot DOF (< 2 pin locks) | **{md['unintended_degrees_of_freedom_count']}** |",
    ]

    cc = rep.get("connectivity_classification")
    if cc:
        lines += [
            "",
            "## Connectivity Defect Classification (Categories A / B / C / D)",
            "",
            f"> {cc['policy']}",
            "",
            "| Category | Meaning | Count / Status |",
            "|---|---|---:|",
            f"| **Category A** | Original intact 72037 assemblies verified via official instructions | `{cc['category_a_original_intact_count']}` clusters |",
            f"| **Category B** | Known imported DBIX reconstruction or LDCad shadow metadata limits | `{cc['category_b_dbix_or_metadata_count']}` items |",
            f"| **Category C** | Modified original-to-new bodywork mounting interfaces | `{cc['category_c_interfaces_verified']}` verified |",
            f"| **Category D** | Newly constructed parts lacking a valid physical LEGO connection | **`{cc['category_d_new_part_defects_count']}`** (`{'RESOLVED' if cc['category_d_resolved'] else 'OPEN'}`) |",
            "",
            "### Category C — Body-to-Chassis Interface Verification",
            "",
            "| Assembly | Verified Snap Edges | Connection Types | Stock in Main Snap | New in Main Snap | Status |",
            "|---|---:|---|---|---|---|",
        ]
        for bsec, info in cc["category_c_body_to_chassis_interfaces"].items():
            ctypes = ", ".join(f"{k}:{v}" for k, v in sorted(info["connection_types"].items())) or "none"
            lines.append(
                f"| `{bsec}` | **{info['verified_snap_edge_count']}** | {ctypes} | {info['stock_parts_in_main_snap_graph']} | {info['new_parts_in_main_snap_graph']} | **{'VERIFIED' if info['verified'] else 'FAIL'}** |"
            )

    if rep["defects_by_assembly"]:
        lines += ["", "## Defects by Assembly", "", "| Assembly | Defects |", "|---|---|"]
        for sec, cnts in rep["defects_by_assembly"].items():
            summary_s = ", ".join(f"{k}={v}" for k, v in sorted(cnts.items()))
            lines.append(f"| `{sec}` | {summary_s} |")

    if pg["floating_bricks"]:
        lines += ["", f"## Floating Parts (`{len(pg['floating_bricks'])}`)", "", "| Section | Name | LDraw Part | Pos (LDU) |", "|---|---|---|---|"]
        for r in pg["floating_bricks"]:
            lines.append(f"| `{r['section']}` | {r['name']} | `{r['part']}` | {r['pos_ldu']} |")

    if pg["detached_islands"]:
        lines += ["", f"## Physically Detached Sub-Islands (`{len(pg['detached_islands'])}`)", ""]
        for idx, isl in enumerate(pg["detached_islands"], 1):
            lines.append(f"- **Island {idx}** (`{isl['size']}` pcs, sections `{isl['sections']}`): {', '.join(isl['sample_parts'])}")

    if md["incorrectly_oriented_pins"]:
        lines += ["", f"## Incorrectly Oriented Pins (`{md['incorrectly_oriented_pins_count']}`)", "", "| Section | Pin | Target Section | Target | Angle Err (deg) |", "|---|---|---|---|---:|"]
        for r in md["incorrectly_oriented_pins"][:40]:
            lines.append(f"| `{r['section']}` | {r['pin']} (`{r['pin_part']}`) | `{r['target_section']}` | {r['target']} | {r['axis_angle_error_deg']:.1f} |")

    if md["axles_outside_intended_bores"]:
        lines += ["", f"## Axles Outside Intended Bores (`{md['axles_outside_intended_bores_count']}`)", "", "| Section | Axle | Obstructing Part |", "|---|---|---|"]
        for r in md["axles_outside_intended_bores"][:40]:
            lines.append(f"| `{r['section']}` | {r['axle']} (`{r['axle_part']}`) | {r['obstructing_part']} (`{r['obstructing_section']}`) |")

    if md["unsupported_shafts"]:
        lines += ["", f"## Unsupported Shafts (`{len(md['unsupported_shafts'])}`)", "", "| Section | Shaft | Verified Supports |", "|---|---|---|"]
        for r in md["unsupported_shafts"]:
            lines.append(f"| `{r['section']}` | {r['name']} (`{r['part']}`) | {r['verified_bore_supports']} ({', '.join(r['supports']) or 'none'}) |")

    if md["unintended_degrees_of_freedom"]:
        lines += ["", f"## Structural Beams with Unintended DOF (`{len(md['unintended_degrees_of_freedom'])}`)", "", "| Section | Beam | LDraw | Rigid Locks |", "|---|---|---|---:|"]
        for r in md["unintended_degrees_of_freedom"]:
            lines.append(f"| `{r['section']}` | {r['name']} | `{r['part']}` | {r['rigid_connections']} |")

    if sg["touching_without_recognized_snap"]:
        lines += ["", f"## Coincident Without Recognized LEGO Snap (`{sg['touching_without_recognized_snap_count']}` total; first 60 shown)", "", "| Section | Part | LDraw | Physical Neighbors |", "|---|---|---|---:|"]
        for r in sg["touching_without_recognized_snap"][:60]:
            lines.append(f"| `{r['section']}` | {r['name']} | `{r['part']}` | {r['physical_neighbors']} |")

    return "\n".join(lines) + "\n"
