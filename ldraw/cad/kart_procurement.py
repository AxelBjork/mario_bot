"""Consolidated prototype-release procurement BOM, placement ledger, M3-to-M3.1 delta, and BrickLink XML."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from ldraw.cad.inventory import ELECTRONICS, PALETTE, catalog
from ldraw.cad.reference_data import BASE, inventory
from ldraw.cad.stock import build_stock_reference

PROCUREMENT_BASELINE_PATH = BASE / "procurement-baseline.json"


EXTRAS_COLOR_MAP = {
    **PALETTE,
    2: ("Dark Green", 6),
    25: ("Bright Orange", 4),
    27: ("Bright Yellowish Green", 34),
    31: ("Light Purple", 154),
    57: ("Transparent Bright Orange", 18),
    78: ("Light Nougat", 90),
    70: ("Reddish Brown", 88),
}

OVERLAY_BASE = {
    "e6523148_print.dat": "35394.dat",
    "e6523149_print.dat": "44375b.dat",
    "e6523150_print.dat": "6957.dat",
    "e6523152_print.dat": "87079.dat",
    "e6523153_print.dat": "87079.dat",
    "e6559604_print.dat": "24593.dat",
}

WHEEL_SOURCE_LINE = {
    "left original rim": 776,
    "left original tyre": 777,
    "left original yellow hubcap": 778,
    "right original rim": 1969,
    "right original tyre": 1972,
    "right original yellow hubcap": 1973,
    "drive-left rim": 807,
    "drive-left tyre": 803,
    "drive-left stock rear hubcap (plain CAD geometry)": 801,
    "drive-right rim": 802,
    "drive-right tyre": 812,
    "drive-right stock rear hubcap (plain CAD geometry)": 811,
}

# Visible exterior/cockpit sections requiring exact visible colors; hidden chassis/drivetrain/steering sections allow flexible colors
VISIBLE_SECTIONS = {
    "front-hood",
    "front-bumper-shoulders",
    "left-pod",
    "right-pod",
    "cockpit",
    "rear-engine",
    "exhaust-assemblies",
    "steering-wheel-linkage",
}

OPTIONAL_SPARES = [
    ("10928.dat", 72, 2, "Steering & drivetrain 8T reinforced spur pinion spare"),
    ("3743.dat", 0, 1, "Steering 1x4 linear gear rack spare"),
    ("3648b.dat", 72, 2, "Rear 3:1 driven 24T spur gear spare"),
    ("32063.dat", 71, 2, "Steering articulated 6M thin tie-rod spare"),
    ("3738.dat", 0, 1, "Steering 2x8 Technic rack carrier plate spare"),
    ("61332.dat", 0, 10, "Standard 2L friction pin spares"),
    ("42924.dat", 1, 6, "3L long friction pin spares"),
    ("3673.dat", 71, 4, "Frictionless steering pivot pin spares"),
    ("32002.dat", 71, 4, "3/4 frictionless knuckle tie-rod pivot pin spares"),
    ("32123b.dat", 71, 6, "Half-bush thrust collar spares"),
    ("3713.dat", 71, 4, "Full-bush spacer spares"),
    ("44294.dat", 0, 2, "7L steering shaft axle spares"),
    ("3706.dat", 0, 2, "6L kingpin / drive input axle spares"),
    ("32209.dat", 72, 2, "5.5L axle-with-stop front wheel spindle spares"),
    ("3707.dat", 0, 2, "8L rear wheel drive axle spares"),
    ("87083.dat", 72, 2, "4L axle-with-stop rack guide spares"),
    ("43093.dat", 1, 2, "Axle-pin with friction outrigger spares"),
]


def _source_id(name: str) -> int | None:
    if "(#" in name and name.endswith(")"):
        try:
            return int(name.rsplit("(#", 1)[1][:-1])
        except ValueError:
            return None
    return None


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _requires_exact_color(section, placement):
    if placement.part == "89678.dat" and section in {"cockpit", "left-pod", "right-pod", "rear-engine"}:
        return False  # Half-pins sit inside the seat pedestals, side pods, and engine mounts.
    if placement.name == "steering column dash collar":
        return False
    return section in VISIBLE_SECTIONS


def allocate_kart_parts(kart):
    """Reserve explicit donor pieces first, then allocate exact-color and hidden parts."""
    _, _, _, records, _, _, _ = build_stock_reference()
    stock = inventory(BASE / "stock-inventory.csv")
    remaining = Counter({eid: r["qty"] for eid, r in stock.items()})

    seen_source_lines = set()
    rows = []
    double_allocations = []
    ordered = [(sec, p) for sec, plist in kart.sections.items() for p in plist]

    def _explicit_line(p):
        sid = _source_id(p.name)
        return sid if sid is not None else WHEEL_SOURCE_LINE.get(p.name)

    # Allocate explicit donor parts first, then exact-color visible parts, then flexible hidden structural parts
    ordered_sorted = sorted(
        ordered,
        key=lambda x: (
            _explicit_line(x[1]) is None,
            not _requires_exact_color(x[0], x[1]),
            x[0],
            x[1].name,
        ),
    )

    for sec, p in ordered_sorted:
        base_part = OVERLAY_BASE.get(p.part, p.part)
        sid = _explicit_line(p)
        eid = ""
        source = "additional_lego"
        bl_num, alts = catalog(base_part)
        col_name, bl_color = EXTRAS_COLOR_MAP.get(p.color, ("Other", 0))
        is_visible = _requires_exact_color(sec, p)

        if sid is not None:
            if sid in seen_source_lines:
                double_allocations.append({"placement": p.name, "source_line": sid})
            seen_source_lines.add(sid)
            if sid in records:
                eid = records[sid]["element_id"]
                if remaining[eid] <= 0:
                    double_allocations.append({"placement": p.name, "element_id": eid})
                else:
                    remaining[eid] -= 1
                source = "donor_72037"
        elif base_part in ELECTRONICS:
            source = "rc_electronics"
        else:
            candidates = sorted(
                (r["lego_color"] != col_name, -remaining[e], e)
                for e, r in stock.items()
                if remaining[e] > 0
                and (r["lego_design"] in alts or e in alts)
                and (not is_visible or r["lego_color"] == col_name)
            )
            if candidates:
                eid = candidates[0][2]
                remaining[eid] -= 1
                source = "donor_72037_repurposed"

        rows.append({
            "placement": p.name,
            "section": sec,
            "ldraw_part": p.part,
            "base_part": base_part,
            "bricklink_id": bl_num,
            "ldraw_color": p.color,
            "color_name": col_name,
            "bricklink_color_id": bl_color,
            "visible_exact_color_required": is_visible,
            "source": source,
            "element_id": eid,
            "source_line": sid,
        })

    return rows, stock, remaining, double_allocations


def export_provisional_procurement(kart, out_dir: Path) -> dict:
    """Export the donor ledger, purchase lists, procurement delta, and BrickLink XML."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, stock, remaining, double_allocations = allocate_kart_parts(kart)

    # Partition additional LEGO pieces into Mechanical (flexible color allowed) vs Cosmetic (exact color required)
    mech_counter = Counter()
    cosmetic_counter = Counter()
    mech_sections = defaultdict(set)
    cosmetic_sections = defaultdict(set)

    for r in rows:
        if r["source"] != "additional_lego":
            continue
        if r["visible_exact_color_required"]:
            key = (r["bricklink_id"], r["base_part"], r["color_name"], r["bricklink_color_id"])
            cosmetic_counter[key] += 1
            cosmetic_sections[key].add(r["section"])
        else:
            # Hidden mechanical part -> flexible color allowed (note nominal CAD color for reference)
            key = (r["bricklink_id"], r["base_part"], r["color_name"])
            mech_counter[key] += 1
            mech_sections[key].add(r["section"])

    mech_rows = [
        {
            "procurement_stage": "PROVISIONAL_M3_1",
            "category": "additional_mechanical",
            "bricklink_id": bl_id,
            "ldraw_part": base_pt,
            "qty": qty,
            "color_requirement": "Flexible (hidden structural/drivetrain)",
            "nominal_cad_color": nom_col,
            "bricklink_color_id": "",
            "sections": "; ".join(sorted(mech_sections[(bl_id, base_pt, nom_col)])),
        }
        for (bl_id, base_pt, nom_col), qty in sorted(mech_counter.items(), key=lambda kv: (-kv[1], kv[0][0]))
    ]
    cosmetic_rows = [
        {
            "procurement_stage": "PROVISIONAL_M3_1",
            "category": "additional_cosmetic",
            "bricklink_id": bl_id,
            "ldraw_part": base_pt,
            "qty": qty,
            "color_requirement": "Exact visible color required",
            "color_name": col_name,
            "bricklink_color_id": bl_col,
            "sections": "; ".join(sorted(cosmetic_sections[(bl_id, base_pt, col_name, bl_col)])),
        }
        for (bl_id, base_pt, col_name, bl_col), qty in sorted(cosmetic_counter.items(), key=lambda kv: (-kv[1], kv[0][0]))
    ]
    all_bom_rows = [
        {
            "procurement_stage": r["procurement_stage"],
            "category": r["category"],
            "bricklink_id": r["bricklink_id"],
            "ldraw_part": r["ldraw_part"],
            "qty": r["qty"],
            "color_requirement": r["color_requirement"],
            "color_name": r["nominal_cad_color"],
            "bricklink_color_id": r["bricklink_color_id"],
            "sections": r["sections"],
        }
        for r in mech_rows
    ] + [
        {
            "procurement_stage": r["procurement_stage"],
            "category": r["category"],
            "bricklink_id": r["bricklink_id"],
            "ldraw_part": r["ldraw_part"],
            "qty": r["qty"],
            "color_requirement": r["color_requirement"],
            "color_name": r["color_name"],
            "bricklink_color_id": r["bricklink_color_id"],
            "sections": r["sections"],
        }
        for r in cosmetic_rows
    ]

    # Separate Electronics Inventory (explicitly recording already-ordered items per Section 19!)
    elec_counts = Counter(r["base_part"] for r in rows if r["source"] == "rc_electronics")
    electronics_rows = [
        {
            "item": "LEGO Mario & Standard Kart 72037 (Donor Set, 1,972 pcs)",
            "ldraw_part": "set-72037-1",
            "qty": 1,
            "owner_order_status": "Already ordered by owner",
            "action_required": "Receive and keep intact as Assembly State Zero for conversion",
        },
        {
            "item": "BuWizz 3.0 Pro",
            "ldraw_part": "t1116c01.dat",
            "qty": elec_counts.get("t1116c01.dat", 1),
            "owner_order_status": "Already ordered by owner",
            "action_required": "Bench-verify firmware, USB-C charging, BLE watchdog, and port mapping",
        },
        {
            "item": "BuWizz Motor (PF rear drive motors)",
            "ldraw_part": "t1190c01.dat",
            "qty": elec_counts.get("t1190c01.dat", 2),
            "owner_order_status": "Already ordered by owner",
            "action_required": "Bench-verify slower output socket orientation on actual units",
        },
        {
            "item": "LEGO Technic Large Motor 88013 (Powered Up steering actuator)",
            "ldraw_part": "22169.dat",
            "qty": elec_counts.get("22169.dat", 1),
            "owner_order_status": "To be sourced (not yet ordered)",
            "action_required": "Source 1x genuine LEGO 88013 (BrickLink 22169c01 / LEGO 88013)",
        },
    ]

    # Optional steering-fixture & drivetrain spares
    spares_rows = []
    for base_pt, col_code, qty, note in OPTIONAL_SPARES:
        bl_id, _ = catalog(base_pt)
        col_name, bl_col = EXTRAS_COLOR_MAP.get(col_code, ("Any", 0))
        spares_rows.append({
            "procurement_stage": "OPTIONAL_SPARES_M3_1",
            "bricklink_id": bl_id,
            "ldraw_part": base_pt,
            "qty": qty,
            "color_requirement": "Flexible",
            "nominal_color": col_name,
            "purpose": note,
        })

    # Unused donor 72037 parts remaining after M3.1 allocation
    unused_rows = []
    for eid, qty_rem in sorted(remaining.items(), key=lambda kv: (-kv[1], kv[0])):
        if qty_rem <= 0:
            continue
        info = stock[eid]
        unused_rows.append({
            "element_id": eid,
            "lego_design": info["lego_design"],
            "lego_color": info["lego_color"],
            "unused_qty": qty_rem,
            "original_donor_qty": info["qty"],
        })

    # Exact placement-level donor & procurement allocation ledger (all placements in deterministic section/name order)
    ledger_rows = sorted(rows, key=lambda r: (r["section"], r["placement"]))

    # Compute M3-to-M3.1 procurement delta against stored M3 baseline
    delta_rows = []
    delta_summary = {}
    if PROCUREMENT_BASELINE_PATH.is_file():
        baseline = json.loads(PROCUREMENT_BASELINE_PATH.read_text(encoding="utf-8"))
        # Aggregate mechanical strictly by (bricklink_id, ldraw_part) because hidden colors are flexible;
        # aggregate cosmetic by (bricklink_id, ldraw_part, color_name, bricklink_color_id) because color is exact.
        m3_lots = Counter()
        m31_lots = Counter()
        for r in baseline["mechanical_lots"]:
            m3_lots[("additional_mechanical", str(r["bricklink_id"]), r["ldraw_part"], "Flexible", "")] += int(r["qty"])
        for r in baseline["cosmetic_lots"]:
            m3_lots[("additional_cosmetic", str(r["bricklink_id"]), r["ldraw_part"], r["color_name"], str(r["bricklink_color_id"]))] += int(r["qty"])
        for r in mech_rows:
            m31_lots[("additional_mechanical", str(r["bricklink_id"]), r["ldraw_part"], "Flexible", "")] += int(r["qty"])
        for r in cosmetic_rows:
            m31_lots[("additional_cosmetic", str(r["bricklink_id"]), r["ldraw_part"], r["color_name"], str(r["bricklink_color_id"]))] += int(r["qty"])

        for key in sorted(set(m3_lots) | set(m31_lots)):
            q0 = m3_lots.get(key, 0)
            q1 = m31_lots.get(key, 0)
            if q0 == q1:
                continue
            cat, bl_id, ldraw_pt, col_nm, bl_col = key
            diff = q1 - q0
            change = "ADDED" if q0 == 0 else ("REMOVED" if q1 == 0 else ("INCREASED" if diff > 0 else "DECREASED"))
            delta_rows.append({
                "change": change,
                "category": cat,
                "bricklink_id": bl_id,
                "ldraw_part": ldraw_pt,
                "color_name": col_nm,
                "bricklink_color_id": bl_col,
                "m3_qty": q0,
                "m3_1_qty": q1,
                "delta_qty": diff,
            })
        delta_rows.sort(key=lambda r: (r["category"], -abs(r["delta_qty"]), r["bricklink_id"], r["color_name"]))
        delta_summary = {
            "baseline_milestone": baseline["baseline_milestone"],
            "current_milestone": "M3.1",
            "m3_total_placements": baseline["total_model_placements"],
            "m3_1_total_placements": len(rows),
            "delta_total_placements": len(rows) - baseline["total_model_placements"],
            "m3_donor_total_used": baseline["donor_72037_total_used"],
            "m3_1_donor_total_used": sum(1 for r in rows if r["source"].startswith("donor_72037")),
            "delta_donor_total_used": sum(1 for r in rows if r["source"].startswith("donor_72037")) - baseline["donor_72037_total_used"],
            "m3_additional_total_pieces": baseline["additional_lego_total_pieces"],
            "m3_1_additional_total_pieces": sum(r["qty"] for r in all_bom_rows),
            "delta_additional_total_pieces": sum(r["qty"] for r in all_bom_rows) - baseline["additional_lego_total_pieces"],
            "m3_additional_mechanical_pieces": baseline["additional_mechanical_pieces"],
            "m3_1_additional_mechanical_pieces": sum(r["qty"] for r in mech_rows),
            "delta_additional_mechanical_pieces": sum(r["qty"] for r in mech_rows) - baseline["additional_mechanical_pieces"],
            "m3_additional_cosmetic_pieces": baseline["additional_cosmetic_pieces"],
            "m3_1_additional_cosmetic_pieces": sum(r["qty"] for r in cosmetic_rows),
            "delta_additional_cosmetic_pieces": sum(r["qty"] for r in cosmetic_rows) - baseline["additional_cosmetic_pieces"],
            "added_pieces_gross": sum(r["delta_qty"] for r in delta_rows if r["delta_qty"] > 0),
            "removed_pieces_gross": sum(-r["delta_qty"] for r in delta_rows if r["delta_qty"] < 0),
            "changed_lot_count": len(delta_rows),
            "lots": delta_rows,
        }

    # Write CSV exports
    _write_csv(
        out_dir / "provisional-bom-all.csv",
        ["procurement_stage", "category", "bricklink_id", "ldraw_part", "qty", "color_requirement", "color_name", "bricklink_color_id", "sections"],
        all_bom_rows,
    )
    _write_csv(
        out_dir / "provisional-bom-mechanical.csv",
        ["procurement_stage", "category", "bricklink_id", "ldraw_part", "qty", "color_requirement", "nominal_cad_color", "bricklink_color_id", "sections"],
        mech_rows,
    )
    _write_csv(
        out_dir / "provisional-bom-cosmetic.csv",
        ["procurement_stage", "category", "bricklink_id", "ldraw_part", "qty", "color_requirement", "color_name", "bricklink_color_id", "sections"],
        cosmetic_rows,
    )
    _write_csv(
        out_dir / "provisional-electronics.csv",
        ["item", "ldraw_part", "qty", "owner_order_status", "action_required"],
        electronics_rows,
    )
    _write_csv(
        out_dir / "provisional-optional-spares.csv",
        ["procurement_stage", "bricklink_id", "ldraw_part", "qty", "color_requirement", "nominal_color", "purpose"],
        spares_rows,
    )
    _write_csv(
        out_dir / "unused-donor-parts.csv",
        ["element_id", "lego_design", "lego_color", "unused_qty", "original_donor_qty"],
        unused_rows,
    )
    _write_csv(
        out_dir / "donor-allocation-ledger.csv",
        [
            "placement", "section", "ldraw_part", "base_part", "bricklink_id",
            "ldraw_color", "color_name", "bricklink_color_id",
            "visible_exact_color_required", "source", "element_id", "source_line",
        ],
        ledger_rows,
    )
    if delta_summary:
        _write_csv(
            out_dir / "procurement-delta.csv",
            ["change", "category", "bricklink_id", "ldraw_part", "color_name", "bricklink_color_id", "m3_qty", "m3_1_qty", "delta_qty"],
            delta_rows,
        )
        (out_dir / "procurement-delta.json").write_text(json.dumps(delta_summary, indent=2) + "\n", encoding="utf-8")

    # Generate importable BrickLink XML Wanted List (exact colors for visible cosmetic parts, flexible color omitted for hidden mechanical parts!)
    # Aggregate hidden mechanical lots strictly by BrickLink part ID so BrickLink can optimize cheapest color across vendors.
    bl_mech_agg = Counter()
    for r in mech_rows:
        bl_mech_agg[r["bricklink_id"]] += r["qty"]

    inv_el = ET.Element("INVENTORY")
    for bl_id, qty in sorted(bl_mech_agg.items()):
        item = ET.SubElement(inv_el, "ITEM")
        ET.SubElement(item, "ITEMTYPE").text = "P"
        ET.SubElement(item, "ITEMID").text = str(bl_id)
        ET.SubElement(item, "MINQTY").text = str(qty)
        ET.SubElement(item, "CONDITION").text = "N"
        ET.SubElement(item, "REMARKS").text = "PROVISIONAL M3.1 Mechanical (hidden - flexible color)"
    for r in cosmetic_rows:
        item = ET.SubElement(inv_el, "ITEM")
        ET.SubElement(item, "ITEMTYPE").text = "P"
        ET.SubElement(item, "ITEMID").text = str(r["bricklink_id"])
        if r["bricklink_color_id"]:
            ET.SubElement(item, "COLOR").text = str(r["bricklink_color_id"])
        ET.SubElement(item, "MINQTY").text = str(r["qty"])
        ET.SubElement(item, "CONDITION").text = "N"
        ET.SubElement(item, "REMARKS").text = f"PROVISIONAL M3.1 Cosmetic ({r['color_name']} - exact color)"

    ET.indent(inv_el, space="  ")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(inv_el, encoding="unicode") + "\n"
    (out_dir / "bricklink-wanted-provisional.xml").write_text(xml_text, encoding="utf-8")

    counts_by_source = Counter(r["source"] for r in rows)
    summary = {
        "procurement_status": "Provisional prototype parts list. See the review and commissioning checklist for release gates.",
        "previous_mechanical_boms_assumed_purchased": False,
        "owner_already_ordered": ["LEGO 72037 Donor Set", "BuWizz 3.0 Pro", "2x BuWizz Motors"],
        "electronics_still_to_source": ["1x LEGO Technic Large Motor 88013 (22169.dat)"],
        "total_model_placements": len(rows),
        "zero_double_allocations": len(double_allocations) == 0,
        "double_allocations": double_allocations,
        "donor_72037_total_stock": sum(r["qty"] for r in stock.values()),
        "donor_72037_used_explicit": counts_by_source["donor_72037"],
        "donor_72037_used_repurposed": counts_by_source["donor_72037_repurposed"],
        "donor_72037_total_used": counts_by_source["donor_72037"] + counts_by_source["donor_72037_repurposed"],
        "donor_72037_unused_remaining": sum(remaining.values()),
        "rc_electronics_placements": counts_by_source["rc_electronics"],
        "additional_lego_total_pieces": counts_by_source["additional_lego"],
        "additional_mechanical_pieces": sum(r["qty"] for r in mech_rows),
        "additional_mechanical_unique_bl_ids": len(bl_mech_agg),
        "additional_cosmetic_pieces": sum(r["qty"] for r in cosmetic_rows),
        "additional_cosmetic_unique_lots": len(cosmetic_rows),
        "optional_spares_total_pieces": sum(r["qty"] for r in spares_rows),
        "bricklink_xml_items": len(bl_mech_agg) + len(cosmetic_rows),
        "m3_to_m3_1_delta": {
            "delta_total_placements": delta_summary.get("delta_total_placements"),
            "delta_donor_total_used": delta_summary.get("delta_donor_total_used"),
            "delta_additional_total_pieces": delta_summary.get("delta_additional_total_pieces"),
            "delta_additional_mechanical_pieces": delta_summary.get("delta_additional_mechanical_pieces"),
            "delta_additional_cosmetic_pieces": delta_summary.get("delta_additional_cosmetic_pieces"),
            "added_pieces_gross": delta_summary.get("added_pieces_gross"),
            "removed_pieces_gross": delta_summary.get("removed_pieces_gross"),
            "changed_lot_count": delta_summary.get("changed_lot_count"),
        } if delta_summary else None,
        "files": {
            "all_additional_csv": "provisional-bom-all.csv",
            "mechanical_csv": "provisional-bom-mechanical.csv",
            "cosmetic_csv": "provisional-bom-cosmetic.csv",
            "electronics_csv": "provisional-electronics.csv",
            "spares_csv": "provisional-optional-spares.csv",
            "unused_donor_csv": "unused-donor-parts.csv",
            "donor_allocation_ledger_csv": "donor-allocation-ledger.csv",
            "procurement_delta_csv": "procurement-delta.csv",
            "procurement_delta_json": "procurement-delta.json",
            "bricklink_xml": "bricklink-wanted-provisional.xml",
            "standalone_fixture_bom_csv": "steering-fixture/fixture-bom.csv",
            "standalone_fixture_bricklink_xml": "steering-fixture/fixture-bricklink-wanted.xml",
        },
    }
    (out_dir / "provisional-procurement-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary
