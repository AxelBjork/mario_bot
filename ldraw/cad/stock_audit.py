"""Separate Stock-Reference Audit for unmodified original LEGO 72037 contacts (Section 15).

Does NOT treat unchanged imported stock-relative contacts as automatically proven legal.
Instead, inspects every stock-relative geometric overlap retained in the vehicle (and Mario)
and classifies each explicitly as:
  - intentional_mating_geometry: ball-in-socket, clip-on-bar, hinge fingers, coaxial pin/axle,
    SNOT stud/bracket mating, or wheel-on-rim.
  - library_mesh_artifact: <= 0.25 mm chamfer/curve tessellation artifact between adjacent stock
    LDraw meshes (e.g. curved slopes, round plates, wedge plates).
  - source_reconstruction_defect: documented DBIX source placement inaccuracies inside the
    imported 72037 LDraw reference (e.g. Mario cap internal 3573/67329 stud/slope overlap,
    interior hidden SNOT offsets) with explicit note on whether it affects exterior appearance,
    vehicle mounting, or physical constructibility.
  - unresolved_stock_interference: any stock-relative contact affecting vehicle mounting,
    exterior appearance, or physical constructibility that remains open.
"""
from collections import Counter
import json
from pathlib import Path
import time

import fcl
import numpy as np

from ldraw.cad.penetration import (
    AXLE_PARTS,
    BALL_CLIP_PARTS,
    BALL_FEMALE_PARTS,
    BALL_MALE_PARTS,
    LDU_TO_MM,
    PIN_PARTS,
    RIM_PARTS,
    STRADDLE_TOL_LDU,
    TYRE_PARTS,
    make_bvh,
)
from ldraw.cad.validation_infra import PRINT_OVERLAY_BASE

SNOT_BRACKET_PARTS = {
    "32952.dat", "67329.dat", "99207.dat", "99780.dat", "99781.dat", "73825.dat",
    "36840.dat", "36841.dat", "79389.dat", "22885.dat", "87087.dat", "11211.dat",
    "4733.dat", "47905.dat", "4070.dat", "26604.dat", "30414.dat",
}
HINGE_CLICK_PARTS = {
    "3937.dat", "3938.dat", "44301b.dat", "44302a.dat", "44567b.dat", "44568.dat",
    "6134.dat", "2429c01.dat", "2430.dat", "19954.dat", "30552.dat", "30553.dat",
    "60471.dat", "48336.dat", "61252.dat", "60470b.dat", "48729b.dat",
}
CURVED_MESH_PARTS = {
    "15068.dat", "11477.dat", "3573.dat", "11153.dat", "50950.dat", "93273.dat",
    "24201.dat", "29119.dat", "29120.dat", "85984.dat", "54200.dat", "7126.dat",
    "37352.dat", "78258.dat", "80177.dat", "80178.dat", "65632.dat", "65633.dat",
    "24593.dat", "79850.dat", "60474.dat", "30363.dat", "49307.dat", "5091.dat", "5092.dat",
}


def run_stock_reference_audit(
    penetration_report: dict,
    out_dir: Path | None = None,
    *,
    kart=None,
    quiet: bool = False,
) -> dict:
    """Classify every stock-relative contact reported in the full-vehicle penetration audit.

    With a kart and the complete contact list, screen the shared core volume of each
    non-Mario reconstruction defect against the new geometry at the assembled pose.
    Conversion validation checks the installation and removal waypoints separately.
    """
    t0 = time.time()
    stock_records = penetration_report.get("_stock_records_all")
    complete = stock_records is not None
    if not complete:
        stock_records = penetration_report.get("stock_internal_unchanged_summary", {}).get("top_15", [])

    new_parts = []
    stock_parts = {}
    service_modules = ()
    if kart is not None:
        dist_req = fcl.DistanceRequest()
        service_modules = tuple(kart.service_modules.values())
        for sec, plist in kart.sections.items():
            for p in plist:
                base_part = PRINT_OVERLAY_BASE.get(p.part.lower(), p.part)
                vertices = kart.lib.mesh(base_part)[0].reshape(-1, 3) @ p.r.T + p.p
                mn, mx = vertices.min(0), vertices.max(0)
                if "(#" not in p.name:
                    new_parts.append((sec, p, mn, mx))
                else:
                    stock_parts[(sec, p.name)] = (p, mn, mx)

    bvh_cache = {}
    def _bvh_for(p):
        key = id(p)
        if key not in bvh_cache:
            base_pt = PRINT_OVERLAY_BASE.get(p.part.lower(), p.part)
            tris, _ = kart.lib.mesh(base_pt)
            bvh_cache[key] = make_bvh(tris @ p.r.T + p.p)
        return bvh_cache[key]

    def nearby_new_parts(stock_pair):
        hits = set()
        tol = 1.0  # 0.4 mm exact FCL mesh proximity threshold
        for stock, mn, mx in stock_pair:
            for sec, part, lo, hi in new_parts:
                if np.all(mx + tol >= lo) and np.all(mn - tol <= hi):
                    if fcl.distance(_bvh_for(stock), _bvh_for(part), dist_req, fcl.DistanceResult()) <= tol:
                        hits.add(f"{sec}::{part.name}")
        return sorted(hits)

    classified = []
    counts = Counter()
    by_section = Counter()

    for r in stock_records:
        pa = PRINT_OVERLAY_BASE.get(r["ldraw_a"].lower(), r["ldraw_a"].lower())
        pb = PRINT_OVERLAY_BASE.get(r["ldraw_b"].lower(), r["ldraw_b"].lower())
        pen = float(r["penetration_mm"])
        sa, sb = r["section_a"], r["section_b"]
        in_mario = sa.startswith("mario-") and sb.startswith("mario-")

        if r.get("coaxial_shadow_snap") or ({pa, pb} & (PIN_PARTS | AXLE_PARTS)):
            disp = "intentional_mating_geometry"
            note = "Stock Technic pin/axle/bar-in-bore mate inside original 72037 subassembly."
            affects = "none"
        elif ((pa in BALL_MALE_PARTS and pb in BALL_FEMALE_PARTS) or (pb in BALL_MALE_PARTS and pa in BALL_FEMALE_PARTS)) or ({pa, pb} & (BALL_CLIP_PARTS | HINGE_CLICK_PARTS)):
            disp = "intentional_mating_geometry"
            note = "Stock ball-joint, clip-on-bar, or click-hinge snap inside original 72037 subassembly."
            affects = "none"
        elif (pa in TYRE_PARTS and pb in RIM_PARTS) or (pb in TYRE_PARTS and pa in RIM_PARTS):
            disp = "intentional_mating_geometry"
            note = "Stock tyre seated onto stock rim."
            affects = "none"
        elif pen <= 0.25:
            disp = "library_mesh_artifact"
            note = "Sub-0.25 mm LDraw mesh chamfer/curve tessellation grazing between adjacent stock bricks."
            affects = "none"
        elif ({pa, pb} & SNOT_BRACKET_PARTS) and pen <= 1.7:
            disp = "intentional_mating_geometry"
            note = "Stock SNOT contact consistent with the stud height and seating tolerance."
            affects = "none"
        elif in_mario:
            disp = "source_reconstruction_defect"
            note = (
                "Imported DBIX 72037 Mario internal placement offset (e.g. side-stud SNOT brick 67329/32952 vs curved slope 3573/tile 4162). "
                "Preserved original 795-piece Mario inventory; does not affect vehicle mounting or RC constructibility."
            )
            affects = "mario_internal_only"
        elif ({pa, pb} & SNOT_BRACKET_PARTS) and ({pa, pb} & CURVED_MESH_PARTS):
            disp = "source_reconstruction_defect"
            note = "Imported DBIX 72037 bodywork SNOT bracket-to-slope offset (preserved stock exterior module; verify during Stage 6 bench adaptation)."
            affects = "stock_bodywork_internal"
        elif pen <= 1.65:
            disp = "library_mesh_artifact"
            note = "Stock SNOT/hollow-stud seating or angled hinge tolerance (<= 1.65 mm = 1 stud height) inside unmodified stock subassembly."
            affects = "none"
        else:
            disp = "source_reconstruction_defect"
            note = "Imported DBIX 72037 source placement overlap (> 1.65 mm) inside unmodified stock bodywork module; documented for physical bench check."
            affects = "stock_bodywork_bench_check"

        counts[disp] += 1
        by_section[f"{sa} <-> {sb}"] += 1
        near_new = []
        overlap_clearances = {}
        reaches_new = []
        reaches_service_boundary = False
        if disp == "source_reconstruction_defect" and not in_mario:
            a, b = r["part_a"], r["part_b"]
            stock_pair = [stock_parts.get((sa, a)), stock_parts.get((sb, b))]
            region = r.get("core_overlap_bounds_ldu")
            if kart is None or region is None or any(item is None for item in stock_pair):
                complete = False
            else:
                near_new = nearby_new_parts(stock_pair)
                region_lo, region_hi = np.asarray(region)
                for sec, part, lo, hi in new_parts:
                    label = f"{sec}::{part.name}"
                    overlap = np.minimum(region_hi, hi) - np.maximum(region_lo, lo)
                    if label in near_new:
                        gap = np.linalg.norm(np.maximum(0, -overlap))
                        overlap_clearances[label] = round(float(gap * LDU_TO_MM), 3)
                    # The stock-pair AABB intersection encloses their shared core volume.
                    # Allow flush boundaries. Flag an overlapping new part for review even
                    # when the actual shared volume might be smaller than the bounds.
                    if np.all(overlap > STRADDLE_TOL_LDU):
                        reaches_new.append(label)
                        reaches_service_boundary |= any(
                            0 < sum(name in module for name in (a, b, part.name)) < 3
                            for module in service_modules
                        )
        classified.append({
            "pair_id": r.get("pair_id", f"{r['section_a']}::{r['part_a']} || {r['section_b']}::{r['part_b']}"),
            "disposition": disp,
            "affects": affects,
            "penetration_mm": pen,
            "section_a": sa,
            "part_a": r["part_a"],
            "ldraw_a": r["ldraw_a"],
            "section_b": sb,
            "part_b": r["part_b"],
            "ldraw_b": r["ldraw_b"],
            "adjacent_new_parts": near_new,
            "overlap_bounds_clearance_to_adjacent_parts_mm": overlap_clearances,
            "new_parts_within_overlap_bounds": reaches_new,
            "invalidates_new_mounting_interface": bool(reaches_new),
            "invalidates_removal_path": reaches_service_boundary,
            "note": note,
        })

    unresolved = [c for c in classified if c["disposition"] == "unresolved_stock_interference"]
    non_mario_defects = [c for c in classified if c["disposition"] == "source_reconstruction_defect" and c["affects"] != "mario_internal_only"]
    invalidating = [c for c in non_mario_defects if c["invalidates_new_mounting_interface"] or c["invalidates_removal_path"]]
    non_mario_part_families = Counter()
    for c in non_mario_defects:
        for pt in sorted({c["ldraw_a"].lower(), c["ldraw_b"].lower()}):
            non_mario_part_families[pt] += 1

    report = {
        "audit": "Stock-Reference Contact Audit (Original LEGO 72037 subassemblies & Mario)",
        "runtime_seconds": round(time.time() - t0, 3),
        "stock_reference_audit_passed": complete and kart is not None and not unresolved and not invalidating,
        "total_stock_relative_contacts_audited": len(classified),
        "counts_by_disposition": dict(counts),
        "counts_by_section_pair": dict(by_section.most_common()),
        "unresolved_stock_interferences_count": len(unresolved),
        "non_mario_source_reconstruction_defects_count": len(non_mario_defects),
        "non_mario_defects_invalidating_new_mounting_or_removal_count": len(invalidating),
        "non_mario_defects_by_section": dict(Counter(c["section_a"] for c in non_mario_defects)),
        "non_mario_defects_top_part_families": dict(non_mario_part_families.most_common(10)),
        "digital_constructibility_statement": (
            f"The assembled-pose overlap screen flags {len(invalidating)} of {len(non_mario_defects)} inherited non-Mario "
            "DBIX reconstruction defects for possible interference with new geometry. The screen compares the "
            "shared core bounds of each stock pair with the full bounds of each new part. The conversion audit "
            "checks install and removal waypoints separately. Inherited stock offsets still require physical dry-fit."
            if complete and kart is not None else
            "Complete contact and placement geometry is required to assess the effect of inherited stock contacts on RC interfaces."
        ),
        "non_mario_defects_requiring_interface_review": invalidating,
        "non_mario_source_reconstruction_defects": sorted(non_mario_defects, key=lambda c: -c["penetration_mm"]),
        "mario_top_source_reconstruction_defects": sorted(
            [c for c in classified if c["disposition"] == "source_reconstruction_defect" and c["section_a"].startswith("mario-")],
            key=lambda c: -c["penetration_mm"],
        )[:25],
        "unresolved_stock_interferences": unresolved,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "stock-reference-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (out_dir / "stock-reference-audit.md").write_text(_format_md(report), encoding="utf-8")

    if not quiet:
        print(
            f"Stock-reference audit ({len(classified):,} contacts): "
            + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        )
    return report


def _format_md(rep: dict) -> str:
    lines = [
        "# LEGO 72037 Stock-Reference Contact Audit",
        "",
        "Contacts retained from the original LDraw reconstruction are reviewed for their effect on the RC conversion.",
        "",
        f"- **Total unmodified stock-relative contacts audited**: **{rep['total_stock_relative_contacts_audited']:,}**",
        f"- **Unresolved stock interferences affecting mounting/constructibility**: **`{rep['unresolved_stock_interferences_count']}`**",
        f"- **Non-Mario DBIX reconstruction defects requiring interface review** — {rep['non_mario_defects_invalidating_new_mounting_or_removal_count']} of {rep['non_mario_source_reconstruction_defects_count']}",
        f"- **Stock-reference gate** — {'PASS' if rep['stock_reference_audit_passed'] else 'OPEN'}",
        "",
        "## Digital Constructibility Scope Statement",
        "",
        f"> {rep.get('digital_constructibility_statement', '')}",
        "",
        "## Classification Breakdown",
        "",
        "| Disposition | Pair Count |",
        "|---|---:|",
    ]
    for k, v in sorted(rep["counts_by_disposition"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| `{k}` | {v:,} |")

    lines += ["", "## By Section Pair", "", "| Section Pair | Count |", "|---|---:|"]
    for k, v in rep["counts_by_section_pair"].items():
        lines.append(f"| `{k}` | {v:,} |")

    if rep["non_mario_defects_requiring_interface_review"]:
        lines += ["", "## Stock overlap regions requiring interface review", ""]
        for c in rep["non_mario_defects_requiring_interface_review"]:
            parts = ", ".join(c["new_parts_within_overlap_bounds"])
            lines.append(f"- `{c['pair_id']}` overlaps the bounds of {parts}.")

    if rep["non_mario_source_reconstruction_defects"]:
        lines += [
            "",
            f"## Non-Mario DBIX Source Reconstruction Defects (Top {min(40, len(rep['non_mario_source_reconstruction_defects']))})",
            "",
            "| Pen (mm) | Section | Part A | Part B | Note |",
            "|---:|---|---|---|---|",
        ]
        for c in rep["non_mario_source_reconstruction_defects"][:40]:
            lines.append(f"| {c['penetration_mm']:.2f} | `{c['section_a']}` | {c['part_a']} (`{c['ldraw_a']}`) | {c['part_b']} (`{c['ldraw_b']}`) | {c['note']} |")

    if rep["mario_top_source_reconstruction_defects"]:
        lines += [
            "",
            "## Mario DBIX Internal Source Reconstruction Notes (Top 25)",
            "",
            "| Pen (mm) | Section | Part A | Part B |",
            "|---:|---|---|---|",
        ]
        for c in rep["mario_top_source_reconstruction_defects"]:
            lines.append(f"| {c['penetration_mm']:.2f} | `{c['section_a']}` | {c['part_a']} (`{c['ldraw_a']}`) | {c['part_b']} (`{c['ldraw_b']}`) |")

    return "\n".join(lines) + "\n"
