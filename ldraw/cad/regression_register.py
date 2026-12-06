"""Stage-by-stage unresolved-contact regression register (M2 Baseline -> Stage A..E -> M3 Final)."""
import json
from pathlib import Path

# Recorded audit summaries keep report generation independent of local build artifacts.
HISTORICAL_STAGES = [
    {
        "stage_id": "m2_baseline",
        "label": "M2 Baseline (Unmodified Pre-M3 Archive)",
        "placements": 1936,
        "pairs_evaluated": 1873080,
        "raw_intersections": 3008,
        "containment_pairs": 0,
        "severe_gt_1_5mm": 671,
        "moderate_0_4_to_1_5mm": 269,
        "grazing_le_0_4mm": 124,
        "total_interferences": 1064,
        "section_clusters": 41,
        "physical_components": 22,
        "floating_parts": 14,
        "bad_pins": 116,
        "bad_axles": 12,
        "bad_dofs": 6,
        "bearings": "24/28",
        "gears": "3/4",
        "notes": "Archived penetration and connection audit before the later chassis and bodywork revisions.",
    },
    {
        "stage_id": "stage_ab",
        "label": "Stage A+B (Stacked Chassis, BuWizz Cradle & Dual 3:1 Rear Gearboxes)",
        "placements": 207,
        "pairs_evaluated": 21321,
        "raw_intersections": 264,
        "containment_pairs": 0,
        "severe_gt_1_5mm": 0,
        "moderate_0_4_to_1_5mm": 0,
        "grazing_le_0_4mm": 0,
        "total_interferences": 0,
        "section_clusters": 0,
        "physical_components": 1,
        "floating_parts": 0,
        "bad_pins": 0,
        "bad_axles": 0,
        "bad_dofs": 0,
        "bearings": "16/16",
        "gears": "2/2",
        "notes": "Eliminated all rear motor/rail clashes, co-planar beams, and overlapping pins via legal stacked Technic construction.",
    },
    {
        "stage_id": "stage_c_fixture",
        "label": "Stage C Standalone Powered Steering Fixture (Option C + 45-deg Column)",
        "placements": 148,
        "pairs_evaluated": 10878,
        "raw_intersections": 140,
        "containment_pairs": 0,
        "severe_gt_1_5mm": 0,
        "moderate_0_4_to_1_5mm": 0,
        "grazing_le_0_4mm": 0,
        "total_interferences": 0,
        "section_clusters": 0,
        "physical_components": 1,
        "floating_parts": 0,
        "bad_pins": 0,
        "bad_axles": 0,
        "bad_dofs": 0,
        "bearings": "10/10",
        "gears": "1/1",
        "notes": "Removed decorative reversing gears/U-joint; achieved +1.772 mm positive 8T:3743 tooth overlap, 0 dynamic clashes across +-29.13 deg.",
    },
    {
        "stage_id": "stage_abc",
        "label": "Stage A+B+C Integrated Rolling Chassis",
        "placements": 343,
        "pairs_evaluated": 58653,
        "raw_intersections": 393,
        "containment_pairs": 0,
        "severe_gt_1_5mm": 0,
        "moderate_0_4_to_1_5mm": 0,
        "grazing_le_0_4mm": 0,
        "total_interferences": 0,
        "section_clusters": 0,
        "physical_components": 1,
        "floating_parts": 0,
        "bad_pins": 0,
        "bad_axles": 0,
        "bad_dofs": 0,
        "bearings": "26/26",
        "gears": "3/3",
        "notes": "Complete rolling chassis + electronics + dual 3:1 drives + Option C steering + nose bumper carrier verified at 0 interferences.",
    },
    {
        "stage_id": "m3_baseline",
        "label": "M3 Integrated Vehicle (Prior to M3.1 Prototype Release Corrections)",
        "placements": 1996,
        "pairs_evaluated": 1991010,
        "raw_intersections": 2652,
        "containment_pairs": 0,
        "severe_gt_1_5mm": 0,
        "moderate_0_4_to_1_5mm": 0,
        "grazing_le_0_4mm": 0,
        "total_interferences": 0,
        "section_clusters": 0,
        "physical_components": 1,
        "floating_parts": 0,
        "bad_pins": 0,
        "bad_axles": 0,
        "bad_dofs": 0,
        "bearings": "26/26",
        "gears": "3/3",
        "notes": "Zero static interferences; 51 snap components & unattached decorative wing tips closed in M3.1.",
    },
]

BASELINE_CONTACTS = json.loads(
    (Path(__file__).parent / "data/regression-baseline.json").read_text(encoding="utf-8")
)["clusters"]


def write_unresolved_contact_register(
    out_dir: Path,
    current_pen: dict,
    current_conn: dict,
    current_mech: dict,
    current_stock_audit: dict,
) -> dict:
    """Write machine-readable and Markdown stage-by-stage contact regression register (Sections 6, 15, 16)."""
    progression = [dict(stage) for stage in HISTORICAL_STAGES]

    # Live Stage D+E M3 Final entry
    t = current_pen["interference_tiers"]
    pg = current_conn["physical_contact_graph"]
    defects = current_conn["mechanical_connectivity_defects"]
    classification = current_conn["connectivity_classification"]
    sb, ge = current_mech["shaft_bearings"], current_mech["gear_engagement"]
    m3_row = {
        "stage_id": "m3_1_prototype_release",
        "label": "M3.1 Prototype Release (Complete Verified Vehicle)",
        "placements": current_pen["placements_checked"],
        "pairs_evaluated": current_pen["total_pairs_evaluated"],
        "raw_intersections": current_pen["raw_geometric_intersections"],
        "containment_pairs": current_pen.get("narrow_phase_containment_pairs", 0),
        "severe_gt_1_5mm": t["severe_gt_1_5mm"],
        "moderate_0_4_to_1_5mm": t["moderate_0_4_to_1_5mm"],
        "grazing_le_0_4mm": t["grazing_le_0_4mm"],
        "total_interferences": t["total"],
        "section_clusters": len(current_pen.get("interference_by_section_pair_all", [])),
        "physical_components": pg["component_count"],
        "floating_parts": pg["floating_brick_count"],
        "bad_pins": defects["incorrectly_oriented_pins_count"],
        "bad_axles": defects["axles_outside_intended_bores_count"],
        "bad_dofs": defects["unintended_degrees_of_freedom_count"],
        "bearings": f"{sb['passed_checks']}/{sb['total_checks']}",
        "gears": f"{ge['passed_checks']}/{ge['total_checks']}",
        "notes": (
            f"{classification['category_d_new_part_defects_count']} Category D defects, "
            f"{classification['category_c_interfaces_verified']} verified body-to-chassis interfaces, "
            f"{current_stock_audit['non_mario_defects_invalidating_new_mounting_or_removal_count']}/"
            f"{current_stock_audit['non_mario_source_reconstruction_defects_count']} non-Mario stock overlaps requiring interface review."
        ),
    }
    progression.append(m3_row)

    # Compare the recorded baseline interference clusters against the current model.
    m3_cluster_map = {
        c["sections"]: c["count"] for c in current_pen.get("interference_by_section_pair_all", [])
    }
    cluster_resolution = []
    for c in BASELINE_CONTACTS:
        sec_pair = c["section_pair"]
        now_cnt = m3_cluster_map.get(sec_pair, 0)
        cluster_resolution.append({
            "section_pair": sec_pair,
            "m2_baseline_count": c["count"],
            "m2_max_penetration_mm": c["max_penetration_mm"],
            "m3_final_count": now_cnt,
            "status": "RESOLVED" if now_cnt == 0 else "OPEN",
        })

    unresolved_contacts = [
        {
            "pair_id": r["pair_id"],
            "section_a": r["section_a"],
            "part_a": r["part_a"],
            "section_b": r["section_b"],
            "part_b": r["part_b"],
            "penetration_mm": r["penetration_mm"],
            "category": r["category"],
            "reason": r.get("classification_reason", ""),
        }
        for r in current_pen.get("interferences_all", [])
    ]

    tax = current_pen["contact_taxonomy"]
    register = {
        "register": "LEGO 72037 RC V5 Milestone 3 Unresolved-Contact & Regression Register",
        "zero_unresolved_interferences": len(unresolved_contacts) == 0 and m3_row["containment_pairs"] == 0,
        "fully_physically_connected": pg["fully_physically_connected"],
        "mechanical_audit_passed": current_mech["mechanical_audit_passed"],
        "stage_progression": progression,
        "m3_final_contact_accounting": {
            "total_raw_geometric_intersections": tax["raw_geometric_intersections"],
            "confirmed_intentional_mating_contacts": tax["confirmed_intentional_mating_contacts"],
            "stock_relative_contacts_audited_separately": tax["stock_relative_contacts_awaiting_verification"],
            "stock_reference_audit_dispositions": current_stock_audit["counts_by_disposition"],
            "stock_reference_unresolved_interferences": current_stock_audit["unresolved_stock_interferences_count"],
            "confirmed_physical_interferences": tax["confirmed_physical_interferences"],
            "unresolved_contacts_remaining": len(unresolved_contacts),
            "every_raw_contact_explained": (
                tax["confirmed_physical_interferences"] == 0
                and current_stock_audit["stock_reference_audit_passed"]
                and (
                    tax["confirmed_intentional_mating_contacts"]
                    + current_stock_audit["total_stock_relative_contacts_audited"]
                    + tax["confirmed_physical_interferences"]
                    == tax["raw_geometric_intersections"]
                )
            ),
        },
        "m2_baseline_cluster_resolution": cluster_resolution,
        "unresolved_contacts": unresolved_contacts,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "unresolved-contact-register.json").write_text(json.dumps(register, indent=2) + "\n", encoding="utf-8")

    # Render Markdown register
    md = [
        "# LEGO 72037 RC V5 Milestone 3 - Unresolved-Contact & Regression Register",
        "",
        "Tracks every static physical interference, containment defect, floating part, and mechanical audit gate",
        "from the unmodified **M2 Baseline** through **Stages A, B, C, D, and E** to **M3 Final**.",
        "Grazing contacts `<= 0.4 mm` are **never** auto-accepted.",
        "",
        "## 1. Stage-by-Stage Regression Summary",
        "",
        "| Stage | Pcs | Pairs Evaluated | Severe (>1.5mm) | Moderate (0.4-1.5mm) | Grazing (<=0.4mm) | Contain | Total Interf. | Phys Comps | Floating | Bearings | Gears |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |",
    ]
    for s in progression:
        md.append(
            f"| {s['label']} | {s['placements']:,} | {s['pairs_evaluated']:,} | **{s['severe_gt_1_5mm']}** | **{s['moderate_0_4_to_1_5mm']}** | **{s['grazing_le_0_4mm']}** | {s['containment_pairs']} | **{s['total_interferences']}** | {s.get('physical_components', '-')} | {s.get('floating_parts', '-')} | {s.get('bearings', '-')} | {s.get('gears', '-')} |"
        )

    acct = register["m3_final_contact_accounting"]
    md += [
        "",
        "## 2. Complete Accounting of Every Raw Geometric Contact in M3 Final",
        "",
        "| Contact Class | Pair Count | Audit Basis |",
        "| --- | ---: | --- |",
        f"| Raw geometric core intersections (`N x N` BVH + containment) | **{acct['total_raw_geometric_intersections']:,}** | Read-only FCL straddle + ray-parity containment |",
        f"| Confirmed intentional LEGO mating contacts | **{acct['confirmed_intentional_mating_contacts']:,}** | Verified coaxial pins/axles/studs/balls/wheels/gears (`penetration.py`) |",
        f"| Stock-relative contacts audited independently (`stock-reference-audit.md`) | **{acct['stock_relative_contacts_audited_separately']:,}** | " + ", ".join(f"`{k}`={v}" for k, v in sorted(acct["stock_reference_audit_dispositions"].items())) + " |",
        f"| Confirmed physical interferences (all tiers incl. `<= 0.4 mm`) | **{acct['confirmed_physical_interferences']}** | **`unresolved_contacts_remaining = {acct['unresolved_contacts_remaining']}`** |",
        "",
        f"- **Every raw geometric contact explained**: `{acct['every_raw_contact_explained']}`",
        "",
    ]

    if cluster_resolution:
        md += [
            f"## 3. M2 Baseline Interference Cluster Closure ({len(cluster_resolution)} Section-Pair Clusters)",
            "",
            "| Section Pair Cluster | M2 Baseline Pairs | M2 Max Depth (mm) | M3 Final Pairs | Status |",
            "| --- | ---: | ---: | ---: | :---: |",
        ]
        for c in cluster_resolution:
            md.append(
                f"| `{c['section_pair']}` | {c['m2_baseline_count']} | {c['m2_max_penetration_mm']:.2f} | **{c['m3_final_count']}** | **{c['status']}** |"
            )

    md += ["", "## 4. Open Unresolved Contacts", ""]
    if not unresolved_contacts:
        md.append("**Zero (`0`) unresolved physical interferences remain across all tiers (severe, moderate, grazing `<= 0.4 mm`, and containment).**")
    else:
        for u in unresolved_contacts:
            md.append(f"- `{u['pair_id']}`: {u['penetration_mm']} mm (`{u['reason']}`)")

    (out_dir / "unresolved-contact-register.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return register
