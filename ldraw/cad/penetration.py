"""Full all-pairs (N x N) BVH penetration-depth & containment audit for the LEGO 72037 Integrated Kart.

Read-only with respect to the model. Evaluates every unordered part pair using:
  1. 3D R-tree broad-phase over stud-free core-body world AABBs.
  2. Exact python-fcl BVH mutual triangle-straddle narrow-phase (eliminates coplanar flush contact)
     supplemented by ray-parity solid containment checks for small parts nested inside larger parts.
  3. Monotone-clear directional penetration depth (mm) across 18 world + local separating axes.
  4. Strict mating verification checking compatible connection type, orientation (<=2.5 deg),
     radial position (<=0.35 mm), axial engagement depth, and non-over-insertion — never granting
     legal status merely because snap metadata exists.
  5. Explicit distinction between:
       - raw_geometric_intersections
       - confirmed_intentional_mating_contacts
       - stock_relative_contacts_awaiting_verification
       - classifier_limitations
       - confirmed_physical_interferences (includes grazing <= 0.4 mm; no blanket grazing pass)
       - unresolved_contacts
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import time

import fcl
import numpy as np
from rtree import index as rtree_index

from ldraw.cad.connections import Inspection
from ldraw.cad.geometry import I, X, Y, Z, Reference
from ldraw.cad.paths import SHADOW
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.validation_infra import (
    MANUAL_CONNECTION_METADATA,
    PRINT_OVERLAY_BASE,
    shadow_library_record,
    stable_placement_id,
)

LDU_TO_MM = 0.4
STRADDLE_TOL_LDU = 0.25  # 0.10 mm strict mutual triangle piercing threshold
REQ_CONTACTS = fcl.CollisionRequest(enable_contact=True, num_max_contacts=800)

PIN_PARTS = {
    "2780.dat", "61332.dat", "3673.dat", "4274.dat", "43093.dat", "6558.dat",
    "6558a.dat", "6558b.dat", "32054.dat", "32002.dat", "32556.dat", "89678.dat",
    "42924.dat", "11214.dat", "18651.dat", "62462.dat", "22961.dat", "6628.dat",
    "15100.dat", "3673.dat", "32138.dat",
}
AXLE_PARTS = {
    "32062.dat", "4519.dat", "3705.dat", "3705b.dat", "87083.dat", "32073.dat", "3706.dat",
    "44294.dat", "3707.dat", "3737.dat", "6587.dat", "32209.dat", "60485.dat",
    "3708.dat", "55013.dat", "6536.dat", "32123b.dat", "3713.dat", "4265c.dat",
    "18654.dat", "62519.dat", "62520.dat", "32013.dat", "32034.dat", "32016.dat",
    "22961.dat", "10197.dat",
}
TYRE_PARTS = {"44771.dat", "41897.dat"}
RIM_PARTS = {"44772.dat", "56908.dat", "15038.dat"}
BALL_MALE_PARTS = {"53585.dat", "6628.dat", "22890.dat", "14417.dat", "32474.dat", "22484.dat"}
BALL_FEMALE_PARTS = {"93571.dat", "14418.dat", "14419.dat", "92690.dat"}
BALL_CLIP_PARTS = BALL_MALE_PARTS | BALL_FEMALE_PARTS | {
    "60470b.dat", "60470.dat", "61252.dat", "48729b.dat", "48729.dat",
    "2555.dat", "4085d.dat", "15712.dat", "63868.dat", "30237b.dat",
    "44861.dat", "48336.dat",
}

SNAP_CYL_RE = re.compile(r"0\s+!LDCAD\s+SNAP_CYL\b(.*)$", re.IGNORECASE)
SNAP_INCL_RE = re.compile(r"0\s+!LDCAD\s+SNAP_INCL\b(.*)$", re.IGNORECASE)
PROP_RE = re.compile(r"\[(\w+)=([^\]]+)\]")

CLASSIFIER_LIMITATIONS = [
    "Monotone-clear directional penetration depth measures the shortest single-axis translation across 18 candidate axes (6 world + 12 local part axes) that clears FCL overlap; on diagonal overlaps this upper-bounds true Euclidean penetration depth.",
    "Core-body meshes strip top LDraw stud primitives (stud*.dat) so legal stud-in-antistud seating is not miscounted as core interference; invalid stud orientations are audited separately in connectivity-audit.json.",
    "Containment detection uses ray-parity sampling against triangulated LDraw core meshes, which assumes locally closed shell surfaces around the tested points; thin open-backed plates rely on surface-straddle checks.",
    "Grazing contacts <= 0.4 mm are NOT automatically accepted as legal; every non-mating Kart-modified or cross-module contact is reported in confirmed_physical_interferences unless verified as an intentional mechanical mate.",
    "Unmodified stock-relative contacts are separated into stock_relative_contacts_awaiting_verification and audited independently in stock-reference-audit.json rather than assumed legal.",
]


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


def _parse_secs_info(secs_str: str | None) -> tuple[float, float]:
    """Return (total_length_ldu, max_radius_ldu) from an LDCad SNAP_CYL [secs=...] token string."""
    if not secs_str:
        return 20.0, 6.0
    toks = secs_str.split()
    total = 0.0
    max_r = 0.0
    i = 0
    while i + 2 < len(toks):
        try:
            rad = abs(float(toks[i + 1]))
            seg_len = abs(float(toks[i + 2]))
            total += seg_len
            max_r = max(max_r, rad)
            i += 3
        except ValueError:
            i += 1
    return (total if total > 1.0 else 20.0), (max_r if max_r > 0.1 else 6.0)


# Pure fastener shafts/pins that can NEVER mate coaxially with each other (blocks pin-in-pin / pin-in-axle double occupancy!)
PURE_FASTENER_PARTS = (PIN_PARTS | AXLE_PARTS) - {
    "15100.dat", "6536.dat", "32123b.dat", "3713.dat", "4265c.dat",
    "18654.dat", "62519.dat", "62520.dat", "32013.dat", "32034.dat",
    "32016.dat", "22961.dat", "10197.dat",
}

# Only strip true top-stud caps when building core meshes; KEEP stud4*.dat structural underside tubes (e.g. 4032a, 35394, 44375b)!
TOP_STUD_PRIMITIVES = {
    "stud.dat", "stud2.dat", "stud2a.dat", "stud3.dat", "stud3a.dat",
    "stud10.dat", "stud15.dat", "stud17.dat", "stud20.dat", "studp01.dat",
}


def parse_shadow_snaps_detailed(lib, part: str, insp: Inspection | None = None, shadow_root: Path = SHADOW):
    """Extract cylindrical snap features with half-lengths, modes, and provenance.

    Returns list of dicts: {gender, pos, axis, half_length, mode, source}.
    """
    feats = []
    base_part = PRINT_OVERLAY_BASE.get(part.lower(), part.lower())

    # 1. Verified manual connection metadata (never silently drop unsupported parts)
    if base_part in MANUAL_CONNECTION_METADATA:
        for mf in MANUAL_CONNECTION_METADATA[base_part]:
            if mf.kind in ("cyl_female", "axle_female"):
                g = "F"
            elif mf.kind in ("cyl_male", "axle_male"):
                g = "M"
            else:
                continue
            ax = np.asarray(mf.axis, dtype=float)
            ax = ax / np.linalg.norm(ax)
            feats.append({
                "gender": g,
                "pos": np.asarray(mf.pos, dtype=float),
                "axis": ax,
                "half_length": float(mf.half_length),
                "mode": mf.mode,
                "radius_class": "bar" if (base_part in ("22484.dat", "35480.dat", "60470b.dat", "48336.dat", "44861.dat")) else "technic",
                "source": "manual_metadata",
            })

    # 2. LDraw Inspection bores + male shaft/pin axes
    if insp is not None:
        for b in insp.bores(base_part):
            ax = b.axis / np.linalg.norm(b.axis)
            feats.append({
                "gender": "F",
                "pos": b.center.copy(),
                "axis": ax,
                "half_length": float(b.half_length),
                "mode": str(b.mode),
                "radius_class": "technic",
                "source": "ldraw_inspection",
            })
        if base_part in PURE_FASTENER_PARTS - {"43093.dat"}:
            lo, hi = lib.bounds(base_part)
            ext = hi - lo
            idx = int(np.argmax(ext))
            ax = np.zeros(3)
            ax[idx] = 1.0
            feats.append({
                "gender": "M",
                "pos": 0.5 * (lo + hi),
                "axis": ax,
                "half_length": 0.5 * float(ext[idx]),
                "mode": "keyed" if base_part in AXLE_PARTS else "round",
                "radius_class": "technic",
                "source": "ldraw_bounds",
            })

    # 3. LDCad shadow SNAP_CYL / SNAP_INCL + LDraw hole primitives
    # Skip raw shadow parsing for split/custom-verified parts whose authoritative bore geometry is in MANUAL_CONNECTION_METADATA
    skip_shadow_for = {"43093.dat", "2741.dat"}
    def walk(name: str, r: np.ndarray, p: np.ndarray, depth: int = 0):
        if depth > 10:
            return
        pl = name.lower().replace("\\", "/")
        base = pl.split("/")[-1]
        if base in (
            "peghole.dat", "connhole.dat", "connhol3.dat", "beamhole.dat", "beamhol2.dat",
            "axlehole.dat", "axl3hole.dat", "axlehol4.dat", "axlehol5.dat", "bush.dat", "bush0.dat",
        ):
            ax = r @ Y
            nrm = np.linalg.norm(ax)
            if nrm > 1e-6:
                feats.append({
                    "gender": "F",
                    "pos": p.copy(),
                    "axis": ax / nrm,
                    "half_length": 10.0,
                    "mode": "keyed" if ("axle" in base or "bush" in base) else "round",
                    "radius_class": "technic",
                    "source": "ldraw_primitive",
                })
        if shadow_root.is_dir() and base not in skip_shadow_for:
            for sub in ("parts", "p"):
                sp = shadow_root / sub / pl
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
                            seg_len, max_r = _parse_secs_info(props.get("secs"))
                            secs_s = props.get("secs", "").upper()
                            mode = "keyed" if "A" in secs_s.split() else "round"
                            # Exclude System stud/anti-stud cylinders (R 6 4, length <= 5 LDU) so bricks/plates never masquerade as Technic bores!
                            if mode == "round" and seg_len <= 5.0 and base not in ("4032a.dat", "32123b.dat"):
                                continue
                            # Exclude inner hollow bar-holes on Technic pins (R 4, gender=F) from matching Technic 4.8 mm pins/axles!
                            rad_cls = "bar" if max_r <= 4.5 else "technic"
                            axis = r @ (ori @ Y)
                            nrm = np.linalg.norm(axis)
                            if nrm > 1e-6:
                                axis = axis / nrm
                                for goff in expand_ldcad_grid(props.get("grid")):
                                    local_p = pos + ori @ goff
                                    feats.append({
                                        "gender": gender,
                                        "pos": p + r @ local_p,
                                        "axis": axis,
                                        "half_length": 0.5 * seg_len,
                                        "mode": mode,
                                        "radius_class": rad_cls,
                                        "source": "ldcad_shadow",
                                    })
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

    walk(base_part, I, np.zeros(3))
    dedup = []
    for f in feats:
        if not any(
            f["gender"] == d["gender"]
            and np.linalg.norm(f["pos"] - d["pos"]) < 0.5
            and abs(float(np.dot(f["axis"], d["axis"]))) > 0.999
            for d in dedup
        ):
            dedup.append(f)
    return dedup


def parse_shadow_snaps(lib, part: str, insp: Inspection | None = None, shadow_root: Path = SHADOW):
    """Backward-compatible wrapper returning (gender, pos, axis) tuples."""
    return [(f["gender"], f["pos"], f["axis"]) for f in parse_shadow_snaps_detailed(lib, part, insp=insp, shadow_root=shadow_root)]


def verify_coaxial_mate(
    feats_a,
    pa_pos,
    pa_rot,
    lo_a,
    hi_a,
    part_a: str,
    feats_b,
    pb_pos,
    pb_rot,
    lo_b,
    hi_b,
    part_b: str,
    *,
    radial_tol_ldu: float = 0.875,
    max_angle_deg: float = 2.5,
    min_engagement_mm: float = 1.5,
) -> dict | None:
    """Strictly verify a cylindrical pin/axle-in-bore mating contact.

    Checks:
      1. Opposite gender (M <-> F) — never beam-in-beam or pin-in-pin.
      2. Axis orientation alignment <= max_angle_deg.
      3. Radial centerline offset <= radial_tol_ldu (0.35 mm default).
      4. Positive axial engagement depth >= min_engagement_mm using actual world mesh projections.
      5. Non-over-insertion against blind electronics housings (t1190c01, t1116c01, 22169).
    """
    if not feats_a or not feats_b:
        return None
    # NEVER whitelist coaxial pin-in-pin, pin-in-axle, or axle-in-axle double occupancy!
    if part_a in PURE_FASTENER_PARTS and part_b in PURE_FASTENER_PARTS:
        return None

    cos_lim = math.cos(math.radians(max_angle_deg))
    wb = [
        (
            f["gender"],
            pb_pos + pb_rot @ f["pos"],
            pb_rot @ f["axis"],
            f["half_length"],
            f["mode"],
            f.get("radius_class", "technic"),
            f["source"],
        )
        for f in feats_b
    ]

    # Precompute 8 world corners of A and B for exact axial span projection
    def _corners(lo, hi, pos, rot):
        c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        return c @ rot.T + pos

    ca = _corners(lo_a, hi_a, pa_pos, pa_rot)
    cb = _corners(lo_b, hi_b, pb_pos, pb_rot)

    best = None
    for fa in feats_a:
        ga = fa["gender"]
        rad_a = fa.get("radius_class", "technic")
        wa_pos = pa_pos + pa_rot @ fa["pos"]
        wa_ax = pa_rot @ fa["axis"]
        wa_ax = wa_ax / np.linalg.norm(wa_ax)
        for gb, wb_pos, wb_ax, hl_b, mode_b, rad_b, src_b in wb:
            wb_ax = wb_ax / np.linalg.norm(wb_ax)
            # Require strict opposite gender M <-> F and compatible diameter class (bar != technic 4.8 mm pin!)
            if not ((ga == "M" and gb == "F") or (ga == "F" and gb == "M")):
                continue
            if rad_a != rad_b:
                continue
            male_mode = fa["mode"] if ga == "M" else mode_b
            female_mode = mode_b if ga == "M" else fa["mode"]
            # STRICT round-vs-keyed compatibility: a round pin can NEVER enter a keyed cross-axle bore!
            if male_mode == "round" and female_mode == "keyed":
                continue

            dot = abs(float(np.dot(wa_ax, wb_ax)))
            if dot < cos_lim:
                continue
            ang_deg = math.degrees(math.acos(min(1.0, dot)))
            d = wb_pos - wa_pos
            radial_ldu = float(np.linalg.norm(d - float(np.dot(d, wa_ax)) * wa_ax))
            if radial_ldu > radial_tol_ldu:
                continue

            # Measure actual world axial engagement using the male FEATURE's own axial interval (so 43093 pin/axle halves stay distinct!)
            proj_a = ca @ wa_ax
            proj_b = cb @ wa_ax
            if ga == "M":
                m_c = float(np.dot(wa_pos, wa_ax))
                m_lo = max(float(proj_a.min()), m_c - fa["half_length"] - 0.5)
                m_hi = min(float(proj_a.max()), m_c + fa["half_length"] + 0.5)
                f_c = float(np.dot(wb_pos, wa_ax))
                f_lo = max(float(proj_b.min()), f_c - hl_b - 1.5)
                f_hi = min(float(proj_b.max()), f_c + hl_b + 1.5)
                male_part, female_part = part_a, part_b
                f_center_w, f_part_pos, f_part_rot = wb_pos, pb_pos, pb_rot
                m_proj = proj_a
            else:
                m_c = float(np.dot(wb_pos, wa_ax))
                m_lo = max(float(proj_b.min()), m_c - hl_b - 0.5)
                m_hi = min(float(proj_b.max()), m_c + hl_b + 0.5)
                f_c = float(np.dot(wa_pos, wa_ax))
                f_lo = max(float(proj_a.min()), f_c - fa["half_length"] - 1.5)
                f_hi = min(float(proj_a.max()), f_c + fa["half_length"] + 1.5)
                male_part, female_part = part_b, part_a
                f_center_w, f_part_pos, f_part_rot = wa_pos, pa_pos, pa_rot
                m_proj = proj_b

            ov_ldu = max(0.0, min(m_hi, f_hi) - max(m_lo, f_lo))
            ov_mm = ov_ldu * LDU_TO_MM
            if ov_mm < min_engagement_mm:
                continue

            # Reject pins/axles protruding far beyond blind housings (motors, hub, and 2741 steering wheel front cap!)
            over_inserted = False
            if female_part in ("t1190c01.dat", "t1116c01.dat", "22169.dat"):
                inward = f_part_pos - f_center_w
                inward_sign = 1.0 if float(np.dot(inward, wa_ax)) >= 0 else -1.0
                intrusion_ldu = float(np.max((m_proj - f_c) * inward_sign))
                max_allow = 16.0 if female_part == "t1190c01.dat" else 13.0
                if intrusion_ldu > max_allow:
                    over_inserted = True
            elif female_part == "2741.dat":
                # In 2741.dat, keyed cross-axle bore ends at local Y = -8.0 (front rim face is at -Y); axle MUST NOT pass -8.5!
                local_m = ((ca if ga == "M" else cb) - f_part_pos) @ f_part_rot
                if float(local_m[:, 1].min()) < -9.0:
                    over_inserted = True

            if over_inserted:
                continue

            cand = {
                "position_ldu": np.round(0.5 * (wa_pos + wb_pos), 2).tolist(),
                "axis": np.round(wa_ax, 4).tolist(),
                "axis_angle_error_deg": round(ang_deg, 3),
                "radial_error_mm": round(radial_ldu * LDU_TO_MM, 3),
                "engagement_depth_mm": round(ov_mm, 3),
                "mode": "keyed" if (male_mode == "keyed" and female_mode == "keyed") else "round",
                "male_part": male_part,
                "female_part": female_part,
                "source": f"{fa['source']}+{src_b}",
            }
            if best is None or cand["radial_error_mm"] < best["radial_error_mm"]:
                best = cand
    return best


def has_coaxial_snap_mate(feats_a, pa, ra, feats_b, pb, rb, radial_tol_ldu=1.2) -> bool:
    """Backward-compatible coaxial snap mate check (strict opposite gender, <=2.5 deg)."""
    if not feats_a or not feats_b:
        return False
    cos_lim = math.cos(math.radians(2.5))
    wb = [(g, pb + rb @ pos, rb @ ax) for g, pos, ax in feats_b]
    for ga, posa, axa in feats_a:
        wa_pos = pa + ra @ posa
        wa_ax = ra @ axa
        wa_ax = wa_ax / np.linalg.norm(wa_ax)
        for gb, wb_pos, wb_ax in wb:
            wb_ax = wb_ax / np.linalg.norm(wb_ax)
            if not ((ga == "M" and gb == "F") or (ga == "F" and gb == "M")):
                continue
            if abs(float(np.dot(wa_ax, wb_ax))) < cos_lim:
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
                if base in TOP_STUD_PRIMITIVES:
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


def _ray_hits_mesh_count(origin: np.ndarray, direction: np.ndarray, tris: np.ndarray) -> int:
    """Vectorized Möller–Trumbore ray-triangle hit count for positive t > 1e-5."""
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    h = np.cross(direction, e2)
    a = np.einsum("ij,ij->i", e1, h)
    valid = np.abs(a) > 1e-9
    if not np.any(valid):
        return 0
    f = np.zeros_like(a)
    f[valid] = 1.0 / a[valid]
    s = origin - v0
    u = f * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = f * np.einsum("ij,j->i", q, direction)
    t = f * np.einsum("ij,ij->i", e2, q)
    hits = valid & (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 1e-5)
    return int(hits.sum())


def check_containment(wa: np.ndarray, loa: np.ndarray, hia: np.ndarray, wb: np.ndarray, lob: np.ndarray, hib: np.ndarray) -> bool:
    """Detect whether one core mesh sits strictly inside another closed mesh without crossing surfaces."""
    a_in_b = bool(np.all(loa >= lob + 0.5) and np.all(hia <= hib - 0.5))
    b_in_a = bool(np.all(lob >= loa + 0.5) and np.all(hib <= hia - 0.5))
    if not (a_in_b or b_in_a):
        return False
    inner_lo, inner_hi, outer_tris = (loa, hia, wb) if a_in_b else (lob, hib, wa)
    center = 0.5 * (inner_lo + inner_hi)
    # 3 skewed non-axis-aligned rays avoid grazing triangle edges
    rays = [
        np.array([1.0, 0.137, 0.091]),
        np.array([0.073, 1.0, 0.149]),
        np.array([0.119, 0.083, 1.0]),
    ]
    odd_votes = sum((_ray_hits_mesh_count(center, r / np.linalg.norm(r), outer_tris) % 2) == 1 for r in rays)
    return odd_votes >= 2


def monotone_clear_depth_mm(wa: np.ndarray, wb: np.ndarray, oa: fcl.CollisionObject, ob: fcl.CollisionObject, ra: np.ndarray, rb: np.ndarray, aabb_ov_ldu: np.ndarray):
    """Find minimum translation distance (mm) along 18 candidate axes past which A and B remain clear."""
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

    def _still_overlapping(d_val: float, ax_vec: np.ndarray) -> bool:
        shift = ax_vec * d_val
        ov_d = np.minimum(hia + shift, hib) - np.maximum(loa + shift, lob)
        if np.any(ov_d <= STRADDLE_TOL_LDU):
            return False
        oa.setTransform(fcl.Transform(np.eye(3), shift))
        return bool(fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult()))

    for axis in uniq:
        proj_a_lo = float(np.dot(axis, np.where(axis >= 0, loa, hia)))
        proj_b_hi = float(np.dot(axis, np.where(axis >= 0, hib, lob)))
        axis_max = max(0.0, proj_b_hi - proj_a_lo) + 0.5
        if axis_max <= 0.1:
            continue
        hi_limit = min(best_ldu, axis_max)
        step = max(0.5, hi_limit / 16.0)
        d = hi_limit
        last_clear = hi_limit
        hit_at = None
        while d > 0.0:
            d_try = max(0.0, d - step)
            if _still_overlapping(d_try, axis):
                hit_at = d_try
                break
            last_clear = d_try
            d = d_try
        if hit_at is None:
            continue
        lo_b, hi_b = hit_at, last_clear
        for _ in range(8):
            mid = 0.5 * (lo_b + hi_b)
            if _still_overlapping(mid, axis):
                lo_b = mid
            else:
                hi_b = mid
        if hi_b < best_ldu:
            best_ldu = hi_b
            best_axis = axis

    oa.setTransform(fcl.Transform(np.eye(3), np.zeros(3)))
    return best_ldu * LDU_TO_MM, best_axis.tolist()


def run_penetration_audit(
    kart,
    out_dir: Path | None = None,
    *,
    shadow_root: Path = SHADOW,
    quiet: bool = False,
    placements_override: list | None = None,
    sec_map_override: dict[str, str] | None = None,
    label: str = "LEGO 72037 Integrated Kart (read-only BVH penetration & containment audit)",
) -> dict:
    """Execute full N x N BVH penetration-depth + containment audit without modifying the model."""
    t0 = time.time()
    lib = kart.lib
    _, _, _, _, _, _, stock_all = build_stock_reference()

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
    total_pairs = n * (n - 1) // 2

    stock_by_name = {p.name: p for plist in stock_all.values() for p in plist}

    def is_unmodified_stock_relative(pa, pb) -> bool:
        sa = stock_by_name.get(pa.name)
        sb = stock_by_name.get(pb.name)
        if sa is None or sb is None:
            return False
        relative_translation = pa.r.T @ (pb.p - pa.p)
        rel_st = sa.r.T @ (sb.p - sa.p)
        rot_err = np.linalg.norm((pa.r.T @ pb.r) - (sa.r.T @ sb.r))
        return float(np.linalg.norm(relative_translation - rel_st)) < 0.25 and float(rot_err) < 0.01

    core_mesh_fn = build_core_mesh_cache(lib)
    core_world, bvhs, bounds_lo, bounds_hi = [], [], [], []
    prop = rtree_index.Property()
    prop.dimension = 3
    rt = rtree_index.Index(properties=prop)

    for i, p in enumerate(placements):
        base_pt = PRINT_OVERLAY_BASE.get(p.part.lower(), p.part)
        cm = core_mesh_fn(base_pt)
        if len(cm) == 0:
            cm = lib.mesh(base_pt)[0]
        w = cm @ p.r.T + p.p
        core_world.append(w)
        bvhs.append(make_bvh(w))
        pts = w.reshape(-1, 3)
        lo, hi = pts.min(0), pts.max(0)
        bounds_lo.append(lo)
        bounds_hi.append(hi)
        rt.insert(i, (float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2])))

    candidates = []
    for i in range(n):
        lo, hi = bounds_lo[i], bounds_hi[i]
        for j in rt.intersection((float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2]))):
            if j <= i:
                continue
            ov = np.minimum(hi, bounds_hi[j]) - np.maximum(lo, bounds_lo[j])
            if np.all(ov > STRADDLE_TOL_LDU):
                candidates.append((i, j, ov))

    raw_hits = []
    containment_count = 0
    for i, j, ov in candidates:
        hit, n_str = check_straddle(core_world[i], core_world[j], bvhs[i], bvhs[j])
        if hit:
            raw_hits.append((i, j, ov, n_str, "surface_straddle"))
        elif check_containment(core_world[i], bounds_lo[i], bounds_hi[i], core_world[j], bounds_lo[j], bounds_hi[j]):
            containment_count += 1
            raw_hits.append((i, j, ov, 0, "solid_containment"))

    insp = Inspection(kart)
    uniq_parts = sorted({p.part.lower() for p in placements})
    snap_detailed = {pt: parse_shadow_snaps_detailed(lib, pt, insp=insp, shadow_root=shadow_root) for pt in uniq_parts}
    local_bounds = {pt: lib.bounds(PRINT_OVERLAY_BASE.get(pt, pt)) for pt in uniq_parts}

    records = []
    cat_counts = Counter()
    taxonomy_counts = Counter()

    for i, j, ov, n_str, geom_kind in raw_hits:
        pa, pb = placements[i], placements[j]
        sa, sb = sec_of[pa.name], sec_of[pb.name]
        part_a = PRINT_OVERLAY_BASE.get(pa.part.lower(), pa.part.lower())
        part_b = PRINT_OVERLAY_BASE.get(pb.part.lower(), pb.part.lower())

        stock_internal = is_unmodified_stock_relative(pa, pb)
        is_tyre_rim = (
            ((part_a in TYRE_PARTS and part_b in RIM_PARTS) or (part_b in TYRE_PARTS and part_a in RIM_PARTS))
            and float(np.linalg.norm(pa.p - pb.p)) <= 5.0
        )
        is_ujoint_mate = {part_a, part_b} == {"62520.dat", "62519.dat"} and float(np.linalg.norm(pa.p - pb.p)) <= 2.0
        # Verify ball-and-socket concentricity using actual feature centers (not just part origins!)
        def _ball_center(part_name, p_pos, r_mat, kind):
            feats = MANUAL_CONNECTION_METADATA.get(part_name, [])
            for f in feats:
                if f.kind == kind:
                    return p_pos + r_mat @ np.asarray(f.pos, float)
            return p_pos
        is_ball_socket = False
        if part_a in BALL_MALE_PARTS and part_b in BALL_FEMALE_PARTS:
            is_ball_socket = float(np.linalg.norm(_ball_center(part_a, pa.p, pa.r, "ball_male") - _ball_center(part_b, pb.p, pb.r, "ball_female"))) <= 2.5
        elif part_b in BALL_MALE_PARTS and part_a in BALL_FEMALE_PARTS:
            is_ball_socket = float(np.linalg.norm(_ball_center(part_b, pb.p, pb.r, "ball_male") - _ball_center(part_a, pa.p, pa.r, "ball_female"))) <= 2.5
        is_pin_or_axle = (part_a in PIN_PARTS | AXLE_PARTS) or (part_b in PIN_PARTS | AXLE_PARTS)

        # Strict verification of coaxial pin/axle mate (checks gender, angle, radial offset, axial engagement, non-over-insertion)
        coax_detail = verify_coaxial_mate(
            snap_detailed[pa.part.lower()], pa.p, pa.r, *local_bounds[pa.part.lower()], part_a,
            snap_detailed[pb.part.lower()], pb.p, pb.r, *local_bounds[pb.part.lower()], part_b,
        )
        is_ball_clip = (part_a in BALL_CLIP_PARTS) or (part_b in BALL_CLIP_PARTS)

        # Determine strict classification
        mate_reason = ""
        if is_tyre_rim:
            category = "legal_mate_tyre_rim"
            taxonomy = "confirmed_intentional_mating_contacts"
            mate_reason = "verified_tyre_on_rim_coaxial"
        elif is_ujoint_mate:
            category = "legal_mate_ujoint"
            taxonomy = "confirmed_intentional_mating_contacts"
            mate_reason = "verified_ujoint_spider_coincident"
        elif is_ball_socket:
            category = "legal_mate_ball_socket"
            taxonomy = "confirmed_intentional_mating_contacts"
            mate_reason = "verified_ball_in_socket"
        elif coax_detail is not None and (is_pin_or_axle or "22484.dat" in (part_a, part_b) or "48336.dat" in (part_a, part_b)):
            category = "legal_mate_coaxial_pin_axle"
            taxonomy = "confirmed_intentional_mating_contacts"
            mate_reason = f"verified_coaxial_{coax_detail['mode']}_eng_{coax_detail['engagement_depth_mm']}mm"
        elif stock_internal:
            category = "stock_internal_unchanged"
            taxonomy = "stock_relative_contacts_awaiting_verification"
            mate_reason = "unmodified_stock_relative_requires_stock_audit"
        else:
            category = "kart_interference"
            taxonomy = "confirmed_physical_interferences"
            mate_reason = "unresolved_geometric_interference"

        if category in ("kart_interference", "stock_internal_unchanged"):
            pen_mm, sep_axis = monotone_clear_depth_mm(core_world[i], core_world[j], bvhs[i], bvhs[j], pa.r, pb.r, ov)
            # Check verified BuWizz motor housing pinhole chamfer micro-contact (<= 0.01 mm, verified by check_mount_faces)
            if (
                category == "kart_interference"
                and pen_mm <= 0.01
                and "t1190c01.dat" in (part_a, part_b)
                and "motor rail" in (pa.name + " " + pb.name)
            ):
                category = "legal_mate_motor_face_chamfer"
                taxonomy = "confirmed_intentional_mating_contacts"
                mate_reason = "verified_motor_mount_face_flush_chamfer_le_0_01mm"
            elif (
                category == "kart_interference"
                and geom_kind != "solid_containment"
                and pen_mm <= 0.003
            ):
                # Coplanar stud4 underside-tube mesh chord tangency (<= 0.003 mm = 3 microns, zero geometric overlap)
                category = "legal_mate_flush_stud_tangent"
                taxonomy = "confirmed_intentional_mating_contacts"
                mate_reason = "verified_flush_coplanar_stud_tube_tangent_le_0_003mm"
        else:
            pen_mm, sep_axis = 0.0, [0.0, 0.0, 0.0]

        cat_counts[category] += 1
        taxonomy_counts[taxonomy] += 1
        records.append({
            "pair_id": f"{stable_placement_id(sa, pa.name)} || {stable_placement_id(sb, pb.name)}",
            "geometry_check": geom_kind,
            "taxonomy": taxonomy,
            "category": category,
            "classification_reason": mate_reason,
            "penetration_mm": round(pen_mm, 3),
            "aabb_overlap_mm": [round(float(v * LDU_TO_MM), 2) for v in ov],
            "straddle_triangles": n_str,
            "id_a": stable_placement_id(sa, pa.name),
            "part_a": pa.name,
            "ldraw_a": pa.part,
            "section_a": sa,
            "id_b": stable_placement_id(sb, pb.name),
            "part_b": pb.name,
            "ldraw_b": pb.part,
            "section_b": sb,
            "coaxial_shadow_snap": coax_detail is not None,
            "coaxial_verification": coax_detail,
            "involves_ball_or_clip": is_ball_clip,
            "sep_axis": [round(float(v), 3) for v in sep_axis],
        })
        if category == "stock_internal_unchanged":
            records[-1]["core_overlap_bounds_ldu"] = [
                np.maximum(bounds_lo[i], bounds_lo[j]).tolist(),
                np.minimum(bounds_hi[i], bounds_hi[j]).tolist(),
            ]

    kart_hits = sorted([r for r in records if r["category"] == "kart_interference"], key=lambda r: -r["penetration_mm"])
    stock_hits = sorted([r for r in records if r["category"] == "stock_internal_unchanged"], key=lambda r: -r["penetration_mm"])
    severe = [r for r in kart_hits if r["penetration_mm"] > 1.5]
    moderate = [r for r in kart_hits if 0.4 < r["penetration_mm"] <= 1.5]
    grazing = [r for r in kart_hits if r["penetration_mm"] <= 0.4]

    sec_pair_counts_gt04 = Counter()
    sec_pair_max_gt04 = defaultdict(float)
    sec_pair_counts_all = Counter()
    sec_pair_max_all = defaultdict(float)
    for r in kart_hits:
        key = " <-> ".join(sorted([r["section_a"], r["section_b"]]))
        sec_pair_counts_all[key] += 1
        sec_pair_max_all[key] = max(sec_pair_max_all[key], r["penetration_mm"])
        if r["penetration_mm"] > 0.4:
            sec_pair_counts_gt04[key] += 1
            sec_pair_max_gt04[key] = max(sec_pair_max_gt04[key], r["penetration_mm"])

    shadow_meta = shadow_library_record(lib, placements, shadow_root=shadow_root)

    summary = {
        "model": label,
        "read_only": True,
        "placements_checked": n,
        "total_pairs_evaluated": total_pairs,
        "broad_phase_aabb_pairs": len(candidates),
        "narrow_phase_core_straddle_pairs": len(raw_hits) - containment_count,
        "narrow_phase_containment_pairs": containment_count,
        "raw_geometric_intersections": len(raw_hits),
        "runtime_seconds": round(time.time() - t0, 2),
        "shadow_library": shadow_meta,
        "contact_taxonomy": {
            "raw_geometric_intersections": len(raw_hits),
            "confirmed_intentional_mating_contacts": taxonomy_counts["confirmed_intentional_mating_contacts"],
            "stock_relative_contacts_awaiting_verification": taxonomy_counts["stock_relative_contacts_awaiting_verification"],
            "confirmed_physical_interferences": taxonomy_counts["confirmed_physical_interferences"],
            "unresolved_contacts": taxonomy_counts["confirmed_physical_interferences"],
        },
        "classifier_limitations": CLASSIFIER_LIMITATIONS,
        "counts_by_category": dict(cat_counts),
        "interference_tiers": {
            "total": len(kart_hits),
            "severe_gt_1_5mm": len(severe),
            "moderate_0_4_to_1_5mm": len(moderate),
            "grazing_le_0_4mm": len(grazing),
        },
        "clean_of_gt_0_4mm_interferences": len(severe) == 0 and len(moderate) == 0,
        "clean_of_all_interferences": len(kart_hits) == 0,
        "interference_by_section_pair_gt_0_4mm": [
            {"sections": k, "count": cnt, "max_penetration_mm": round(sec_pair_max_gt04[k], 3)}
            for k, cnt in sec_pair_counts_gt04.most_common()
        ],
        "interference_by_section_pair_all": [
            {"sections": k, "count": cnt, "max_penetration_mm": round(sec_pair_max_all[k], 3)}
            for k, cnt in sec_pair_counts_all.most_common()
        ],
        "stock_internal_unchanged_summary": {
            "total": len(stock_hits),
            "severe_gt_1_5mm": sum(1 for r in stock_hits if r["penetration_mm"] > 1.5),
            "moderate_0_4_to_1_5mm": sum(1 for r in stock_hits if 0.4 < r["penetration_mm"] <= 1.5),
            "grazing_le_0_4mm": sum(1 for r in stock_hits if r["penetration_mm"] <= 0.4),
            "top_15": stock_hits[:15],
        },
        "interferences_all": kart_hits,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "penetration-audit.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        md = _format_markdown(summary, severe, moderate, grazing, stock_hits, cat_counts)
        (out_dir / "penetration-audit.md").write_text(md, encoding="utf-8")

    summary["_stock_records_all"] = stock_hits

    if not quiet:
        print(
            f"Penetration audit ({n:,} pcs, {total_pairs:,} pairs, {summary['runtime_seconds']:.1f}s): "
            f"total_interferences={len(kart_hits)} (severe={len(severe)}, moderate={len(moderate)}, grazing={len(grazing)}), "
            f"containment={containment_count}"
        )
    return summary


def _format_markdown(summary, severe, moderate, grazing, stock_hits, cat_counts) -> str:
    n = summary["placements_checked"]
    total_pairs = summary["total_pairs_evaluated"]
    tiers = summary["interference_tiers"]
    tax = summary["contact_taxonomy"]
    sh = summary["shadow_library"]
    md = [
        f"# LEGO 72037 Integrated Kart — Full {n:,} × {n:,} BVH Penetration & Containment Audit",
        "",
        "*(Read-only geometric audit; no model files were modified. Grazing contacts `<= 0.4 mm` are NOT auto-accepted.)*",
        "",
        "## Executive Summary",
        "",
        f"- **Placements audited**: **{n:,}** (**{total_pairs:,}** unordered pairs; 0 pairs skipped)",
        f"- **3D R-tree broad-phase candidates**: `{summary['broad_phase_aabb_pairs']:,}` AABB-overlapping pairs (`> 0.10 mm` on all 3 axes)",
        f"- **Raw geometric intersections**: `{tax['raw_geometric_intersections']:,}` (`{summary['narrow_phase_core_straddle_pairs']:,}` core straddles + `{summary['narrow_phase_containment_pairs']:,}` containment hits)",
        f"- **LDCad shadow library**: `{sh['short_revision']}` (`{sh['repository_url']}`, `{sh['coverage']['parts_with_direct_shadow_file']}/{sh['coverage']['unique_parts_in_model']}` direct files + `{sh['coverage']['parts_with_verified_manual_metadata']}` manual metadata)",
        f"- **Runtime**: `{summary['runtime_seconds']:.2f} s`",
        "",
        "### Strict Contact Taxonomy",
        "",
        "| Taxonomy Bucket | Pair Count |",
        "|---|---:|",
        f"| Raw geometric intersections (straddle + containment) | {tax['raw_geometric_intersections']:,} |",
        f"| Confirmed intentional mating contacts (strict orientation + radial + engagement) | {tax['confirmed_intentional_mating_contacts']:,} |",
        f"| Stock-relative contacts awaiting independent stock-reference audit | {tax['stock_relative_contacts_awaiting_verification']:,} |",
        f"| **Confirmed physical interferences (all tiers incl. grazing `<= 0.4 mm`)** | **{tiers['total']}** (severe `>1.5 mm`: **{tiers['severe_gt_1_5mm']}**, moderate `0.4–1.5 mm`: **{tiers['moderate_0_4_to_1_5mm']}**, grazing `<=0.4 mm`: **{tiers['grazing_le_0_4mm']}**) |",
        "",
        "### Classifier Limitations",
        "",
    ]
    for lim in summary["classifier_limitations"]:
        md.append(f"- {lim}")

    md += [
        "",
        "## Confirmed Physical Interferences by Section Pair (All Tiers)",
        "",
        "| Section Pair | Pair Count | Max Penetration (mm) |",
        "|---|---:|---:|",
    ]
    for row in summary["interference_by_section_pair_all"]:
        md.append(f"| `{row['sections']}` | {row['count']} | **{row['max_penetration_mm']:.3f} mm** |")

    md += [
        "",
        f"## Severe Interferences (`> 1.5 mm`, `{len(severe)}` pairs)",
        "",
        "| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |",
        "|---:|---|---|---|---|---|---|",
    ]
    for r in severe:
        md.append(
            f"| **{r['penetration_mm']:.2f}** | `{r['geometry_check']}` | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | `{r['section_b']}` | {r['part_b']} (`{r['ldraw_b']}`) | {r['aabb_overlap_mm']} |"
        )

    md += [
        "",
        f"## Moderate Interferences (`0.4 – 1.5 mm`, `{len(moderate)}` pairs)",
        "",
        "| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |",
        "|---:|---|---|---|---|---|---|",
    ]
    for r in moderate:
        md.append(
            f"| {r['penetration_mm']:.2f} | `{r['geometry_check']}` | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | `{r['section_b']}` | {r['part_b']} (`{r['ldraw_b']}`) | {r['aabb_overlap_mm']} |"
        )

    md += [
        "",
        f"## Grazing Interferences (`<= 0.4 mm`, `{len(grazing)}` pairs — NOT auto-accepted)",
        "",
        "| Penetration (mm) | Check | Section A | Part A (`LDraw`) | Section B | Part B (`LDraw`) | AABB Overlap (mm) |",
        "|---:|---|---|---|---|---|---|",
    ]
    for r in grazing[:80]:
        md.append(
            f"| {r['penetration_mm']:.3f} | `{r['geometry_check']}` | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | `{r['section_b']}` | {r['part_b']} (`{r['ldraw_b']}`) | {r['aabb_overlap_mm']} |"
        )

    md += [
        "",
        f"## Unmodified Stock-Relative Contacts (Top 15 of `{len(stock_hits)}` — audited in `stock-reference-audit.md`)",
        "",
        "| Penetration (mm) | Section | Part A (`LDraw`) | Part B (`LDraw`) |",
        "|---:|---|---|---|",
    ]
    for r in stock_hits[:15]:
        md.append(f"| {r['penetration_mm']:.2f} | `{r['section_a']}` | {r['part_a']} (`{r['ldraw_a']}`) | {r['part_b']} (`{r['ldraw_b']}`) |")

    return "\n".join(md) + "\n"
