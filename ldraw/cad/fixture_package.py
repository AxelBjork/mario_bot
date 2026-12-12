"""Standalone Steering Fixture Release Package (M3.1 Section 2).

The 213-piece Option C steering fixture has:
  - Equivalent steering: +-25.00 deg
  - Motor operating endpoints: approximately +-92.22 deg
  - Shaft-keyed hard stops: approximately +-97.75 motor deg at FCL contact
  - Positive rack & pinion radial tooth overlap: +1.772 mm (10928 8T + 3743 1x4 at 14.0 LDU pitch)
  - Symmetric articulated 6M (32063) tie rods (0.000 mm rack Z-drift)

Exports to `<out_dir>/steering-fixture/`:
  - steering-fixture.mpd (editable LDraw MPD)
  - fixture-bom.csv (exact aggregated fixture BOM)
  - fixture-donor-allocation.csv (placement-level donor and additional allocation ledger)
  - fixture-electronics.csv (bench electronics required: 88013 + BuWizz 3.0 Pro)
  - fixture-bricklink-wanted.xml (standalone BrickLink wanted list for additional parts only)
  - steering-fixture-assembly.pdf (illustrated A4 fixture-only construction & commissioning booklet)
  - fixture-commissioning.md (standalone bench commissioning procedure)
  - fixture-commissioning-record.template.json (machine-readable test record template)
"""
from collections import Counter, defaultdict
from dataclasses import replace
from types import SimpleNamespace
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import pymupdf as pdf

from ldraw.cad.inventory import ELECTRONICS, catalog
from ldraw.cad.kart_instructions import (
    detail_images,
    rack_pivot_comparison,
    InstructionRenderer,
    KartGuide,
    PART_NAMES,
    part_cards_for_step,
)
from ldraw.cad.kart_procurement import EXTRAS_COLOR_MAP, OVERLAY_BASE, WHEEL_SOURCE_LINE
from ldraw.cad.kart_steps import C, CHAPTERS, COL, F, FRONT_UP, S, TOP, build_plan, op, parts
from ldraw.cad.pdf import ACCENT, INK, LINE, PANEL, SECONDARY
from ldraw.cad.reference_data import BASE, inventory
from ldraw.cad.steering import SteeringFixture
from ldraw.cad.stock import build_stock_reference


FIXTURE_PDF_NAME = "steering-fixture-assembly.pdf"

# Explicit stock donor parts reused in the standalone steering fixture (front wheels + steering wheel)
FIXTURE_EXPLICIT_DONOR = {
    **{k: v for k, v in WHEEL_SOURCE_LINE.items() if k.startswith(("left ", "right "))},
    "original 2741 steering wheel": 1301,
}

# Stock sections that are disassembled during State Zero (safe pool for donor Technic repurposing
# without touching Mario or retained intact exterior shells!)
DISASSEMBLED_DONOR_SECTIONS = {
    "original-structural-chassis",
    "internal-mounting-structures",
    "front-axle",
    "original-steering-mechanism",
    "steering-wheel-and-column",
    "rear-axle",
}


def _fixture_step_plan(fixture: SteeringFixture):
    """Use the same physical operations on the fixture's own 213 placements."""
    model = SimpleNamespace(lib=fixture.lib, sections={
        F: fixture.frame_parts, S: fixture.steering_parts, COL: fixture.column_parts,
    })
    operations = []
    for _, steps in CHAPTERS:
        for step in steps:
            if step.special == "bumper-lock":
                operations.append(replace(
                    step, title="Fit the temporary carrier axles",
                    instruction="Centre both 5L axles through the bare rails with the half bushes inside. Remove these six parts before fitting the kart bumper.",
                    context=parts(F, "front bumper carrier rail *", "front nose lower crossbeam *"),
                ))
            elif (F, "front chassis spacer rail *") in step.take:
                operations.append(op(
                    "Build the fixture base on the two cross ties", parts(F, "fixture base *", "front chassis spacer rail *"),
                    "Align the 3L spacers on the two 11L ties. Push each long pin end through a spacer into a tie. Leave the short ends facing up.",
                    anchor=parts(F, "fixture base cross tie *"), spread=(0, -42, 0),
                ))
            elif any(section in (F, S, COL) for section, _ in step.take + step.attach):
                context = tuple(rule for rule in step.context if rule[0] != C)
                if context != step.context:
                    context += parts(F, "fixture base *")
                operations.append(replace(step, context=context))
    return model, build_plan(model, [("Standalone steering fixture", operations)])


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _export_fixture_procurement(fixture: SteeringFixture, out_dir: Path) -> dict:
    """Allocate fixture parts from the disassembled donor and export BOM and XML."""
    _, _, _, records, _, _, stock_secs = build_stock_reference()
    stock = inventory(BASE / "stock-inventory.csv")

    # Build available donor pool strictly from disassembled internal 72037 bags (never touching Mario or kept bodywork!)
    pool_remaining = Counter()
    for sec in DISASSEMBLED_DONOR_SECTIONS:
        for p in stock_secs.get(sec, ()):
            sid = int(p.name.rsplit("(#", 1)[1][:-1]) if "(#" in p.name else None
            if sid in records:
                pool_remaining[records[sid]["element_id"]] += 1

    # Also reserve explicit front wheels + steering wheel
    for sid in FIXTURE_EXPLICIT_DONOR.values():
        if sid in records:
            eid = records[sid]["element_id"]
            if pool_remaining[eid] <= 0:
                pool_remaining[eid] += 1

    alloc_rows = []
    bom_counter = Counter()
    bom_sources = defaultdict(Counter)
    add_counter = Counter()
    elec_rows = []

    ordered = [(sec, p) for sec, plist in fixture.sections.items() for p in plist]
    # Allocate explicit donor parts first, then repurposed Technic parts from disassembled pool
    ordered.sort(key=lambda x: (x[1].name not in FIXTURE_EXPLICIT_DONOR, x[0], x[1].name))

    for sec, p in ordered:
        base_pt = OVERLAY_BASE.get(p.part, p.part)
        bl_num, alts = catalog(base_pt)
        col_name, bl_color = EXTRAS_COLOR_MAP.get(p.color, ("Other", 0))
        sid = FIXTURE_EXPLICIT_DONOR.get(p.name)
        eid = ""
        if sid is not None and sid in records:
            eid = records[sid]["element_id"]
            if pool_remaining[eid] > 0:
                pool_remaining[eid] -= 1
            source = "donor_72037_direct"
            note = f"Original 72037 line #{sid} (reused directly)"
        elif base_pt in ELECTRONICS:
            source = "rc_electronics"
            note = "Powered Up 88013 Large Motor (reused later in full kart)"
            elec_rows.append({
                "component": "LEGO Powered Up Technic Large Motor (88013 / 22169)",
                "qty": 1,
                "bricklink_or_vendor_id": "22169c01 / 88013",
                "role_in_fixture": "Concealed centerline steering actuator",
                "reused_in_full_vehicle": "Yes",
            })
        else:
            # Mechanical fixture parts allow flexible color when repurposing from disassembled 72037 core
            candidates = sorted(
                (stock[e]["lego_color"] != col_name, -pool_remaining[e], e)
                for e in pool_remaining
                if pool_remaining[e] > 0 and e in stock and (stock[e]["lego_design"] in alts or e in alts)
            )
            if candidates:
                eid = candidates[0][2]
                pool_remaining[eid] -= 1
                source = "donor_72037_repurposed"
                note = f"Repurposed from disassembled 72037 core ({stock[eid]['lego_color']} element {eid})"
            else:
                source = "additional_lego"
                note = "Purchase for standalone fixture (reused in full kart)"
                add_counter[(bl_num, base_pt, col_name, bl_color)] += 1

        bom_key = (bl_num, base_pt, col_name, bl_color)
        bom_counter[bom_key] += 1
        bom_sources[bom_key][source] += 1
        alloc_rows.append({
            "placement": p.name,
            "section": sec,
            "ldraw_part": p.part,
            "base_part": base_pt,
            "bricklink_id": bl_num,
            "color_name": col_name,
            "source": source,
            "donor_element_id": eid,
            "donor_source_line": sid or "",
            "notes": note,
        })

    # Add bench controller (BuWizz 3.0 Pro) to fixture electronics list
    elec_rows.append({
        "component": "BuWizz 3.0 Pro Hub (bench power & PU port commissioning)",
        "qty": 1,
        "bricklink_or_vendor_id": "BuWizz 3.0 Pro (buwizz.com)",
        "role_in_fixture": "Powered Up port drive & encoder angle commissioning (loose on bench)",
        "reused_in_full_vehicle": "Yes",
    })

    bom_rows = []
    for (bl_num, base_pt, col_name, bl_color), total_qty in sorted(bom_counter.items(), key=lambda kv: (-kv[1], kv[0][0])):
        sc = bom_sources[(bl_num, base_pt, col_name, bl_color)]
        bom_rows.append({
            "bricklink_id": bl_num,
            "ldraw_part": base_pt,
            "description": PART_NAMES.get(base_pt.removesuffix(".dat"), base_pt),
            "nominal_cad_color": col_name,
            "total_qty": total_qty,
            "donor_72037_direct_qty": sc.get("donor_72037_direct", 0),
            "donor_72037_repurposed_qty": sc.get("donor_72037_repurposed", 0),
            "additional_lego_qty": sc.get("additional_lego", 0),
            "rc_electronics_qty": sc.get("rc_electronics", 0),
            "color_requirement": (
                "Original 72037 part"
                if sc.get("donor_72037_direct", 0)
                else ("Electronics" if sc.get("rc_electronics", 0) else "Flexible (hidden structural/steering)")
            ),
        })

    _write_csv(
        out_dir / "fixture-bom.csv",
        [
            "bricklink_id", "ldraw_part", "description", "nominal_cad_color", "total_qty",
            "donor_72037_direct_qty", "donor_72037_repurposed_qty", "additional_lego_qty",
            "rc_electronics_qty", "color_requirement",
        ],
        bom_rows,
    )
    _write_csv(
        out_dir / "fixture-donor-allocation.csv",
        [
            "placement", "section", "ldraw_part", "base_part", "bricklink_id",
            "color_name", "source", "donor_element_id", "donor_source_line", "notes",
        ],
        alloc_rows,
    )
    _write_csv(
        out_dir / "fixture-electronics.csv",
        ["component", "qty", "bricklink_or_vendor_id", "role_in_fixture", "reused_in_full_vehicle"],
        elec_rows,
    )

    # BrickLink Wanted List XML (additional LEGO parts ONLY for standalone fixture;
    # aggregate hidden mechanical lots strictly by BrickLink part ID so XML has ZERO duplicate <ITEMID> lots!)
    bl_add_agg = Counter()
    bl_nom_colors = defaultdict(set)
    for (bl_num, base_pt, col_name, bl_color), qty in add_counter.items():
        bl_add_agg[str(bl_num)] += qty
        bl_nom_colors[str(bl_num)].add(col_name)

    inv = ET.Element("INVENTORY")
    for bl_num, qty in sorted(bl_add_agg.items()):
        item = ET.SubElement(inv, "ITEM")
        ET.SubElement(item, "ITEMTYPE").text = "P"
        ET.SubElement(item, "ITEMID").text = bl_num
        ET.SubElement(item, "MINQTY").text = str(qty)
        ET.SubElement(item, "CONDITION").text = "N"
        ET.SubElement(item, "REMARKS").text = (
            f"72037 RC Standalone Steering Fixture | flexible color (CAD nominal: {', '.join(sorted(bl_nom_colors[bl_num]))})"
        )
    ET.indent(inv, space="  ")
    (out_dir / "fixture-bricklink-wanted.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(inv, encoding="unicode") + "\n",
        encoding="utf-8",
    )

    src_counts = Counter(r["source"] for r in alloc_rows)
    return {
        "total_fixture_pieces": len(alloc_rows),
        "donor_72037_direct": src_counts["donor_72037_direct"],
        "donor_72037_repurposed": src_counts["donor_72037_repurposed"],
        "additional_lego_pieces": src_counts["additional_lego"],
        "additional_unique_lots": len(bl_add_agg),
        "rc_electronics_in_mpd": src_counts["rc_electronics"],
        "bench_electronics_items": len(elec_rows),
        "bom_rows": bom_rows,
    }


def _write_fixture_commissioning_files(fixture: SteeringFixture, proc_summary: dict, val_summary: dict, out_dir: Path):
    """Write human-readable commissioning guide and machine-readable commissioning record template."""
    kin = fixture.kin
    st_25 = kin.solve_motor(kin.motor_op_right_deg)
    st_stop = kin.solve_motor(kin.motor_stop_deg)

    md = f"""# LEGO 72037 RC — Standalone Steering Fixture Commissioning Procedure

> **Status**: `fixture_bench_passed = false` (awaiting physical build and bench measurements).
> Build and validate this {val_summary['fixture_placements']}-piece standalone fixture using the released donor parts. Reuse its parts in the kart after testing.

## 1. Preserved Calculated Baseline (Do Not Increase Steering Travel)

| Parameter | Calculated Target | Acceptance Band |
|---|---:|---|
| Fixture part count | **{val_summary['fixture_placements']} pcs** ({proc_summary['donor_72037_direct']} direct donor + {proc_summary['donor_72037_repurposed']} repurposed donor + {proc_summary['additional_lego_pieces']} additional LEGO + 1× 88013) | Exact match |
| Pinion-to-rack tooth overlap (8T `10928` : 1×4 `3743`) | **+{val_summary['pinion_to_rack_tooth_overlap_mm']:.3f} mm** (14.0 LDU brick pitch) | Positive mesh, zero tooth skip |
| Nominal equivalent steering operating range | **±25.00°** | ±24.0° to ±25.5° |
| 88013 motor operating endpoints | **±{abs(kin.motor_op_right_deg):.2f}°** | Within ±3.0° after zeroing |
| Expected Ackermann wheel angles at +25° right | Left (outer) **{st_25.left_wheel_deg:.2f}°**, Right (inner) **{st_25.right_wheel_deg:.2f}°** | Inner > outer by ~6° |
| Shaft-keyed mechanical hard-stop endpoints (`6536` vs `61332` pins) | **±{kin.motor_stop_deg:.2f}°** nominal / **±{abs(val_summary['physical_hard_stop_motor_deg'][1]):.2f}°** FCL contact (±{val_summary['physical_hard_stop_rack_ldu']*0.4:.2f} mm rack travel) | Positive stop `{val_summary['toggle_margin_at_physical_stop_ldu']:.2f}` LDU before toggle lock |
| Mechanical hard-stop equivalent wheel limits | **±{abs(st_stop.equivalent_deg):.2f}°** | Never exceed ±27.5° |
| Estimated total wheel deadband / backlash | **~3.0°** (CAD assumption; **measure physically**) | Target <= 4.5° |

## 2. Step-by-Step Bench Commissioning Sequence

1. **Dry-run mechanical inspection (unpowered)**:
   - Unplug the 88013 motor cable and verify that the 7L pinion shaft (`44294`) rotates smoothly in both `6541` bearings with zero axial play.
   - Check that the `3743` rack is seated **right-side up** on the `3738` carrier with `3069b` upper glide tiles riding cleanly under the `6541` bearings, and that the `32065` channel guides it smoothly. Test one pivot using the illustrated A/B comparison in the manual. Check both for full seating, free rotation, pullout resistance and free travel under the rails. Neither arrangement is physically validated.
   - Gently steer the wheels left and right until the keyed red `6536` shaft stop arm contacts both lower-rail `61332` hard-stop pins symmetrically (`±{abs(val_summary['physical_hard_stop_motor_deg'][1]):.2f}°`). Confirm zero binding, zero tooth skip, and free tyre spin at full lock.
2. **Neutral zeroing & polarity check**:
   - Center both front wheels dead-ahead using a straightedge along the wheel rims.
   - Connect the 88013 motor to **BuWizz 3.0 Pro PU Port 3** (front-right port) and power on the hub on the bench.
   - Command a slow **+15°** motor step (low torque limit, <= 25% duty): confirm the rack moves **left (-X)** so both front wheels steer **right (+yaw)**. If inverted, invert steering channel sign in the controller config before proceeding.
3. **Conservative initial sweep (±15° equivalent ≈ ±55° motor)**:
   - Run 5 slow cycles between `-55°` and `+55°` motor encoder counts. Listen for gear chatter and verify smooth return to dead-ahead neutral.
4. **Full operating sweep (±25° equivalent ≈ ±92.22° motor)**:
   - Step gradually from `±55°` → `±75°` → **`±92.2°` motor degrees**.
   - Measure actual left and right front wheel angles at both locks with a protractor on the workbench and record them in `fixture-commissioning-record.template.json`.
   - Confirm wheels stay clear of all frame rails, crossbars, and kingpin arms across the full sweep.
5. **Low-torque shaft-keyed hard-stop calibration check (±{abs(val_summary['physical_hard_stop_motor_deg'][1]):.2f}° motor)**:
   - At low stall-detection current (<= 20% duty), slowly seek the left and right lower-rail `61332` hard-stop pins with the keyed red `6536` shaft arm.
   - Record the detected left and right stall encoder counts; verify symmetric span (`~{abs(val_summary['physical_hard_stop_motor_deg'][1])*2:.1f}°` total) and that stall torque is reacted directly into the motor cradle BEFORE the 8T pinion, rack, or tie rods!
6. **Backlash / deadband & repeat-return test**:
   - Approach neutral (`0°`) from full left, measure residual wheel angle; approach neutral from full right, measure residual wheel angle. Record the total deadband (`|left_return - right_return|`).
   - Run 20 full-lock cycles on the bench under light fingertip tyre drag to verify zero pin walk-out, zero bush creep, and repeatable centering.

## 3. Go / No-Go Criteria Before Full Vehicle Conversion

- Zero tooth skipping at calibration stall load.
- Symmetric left/right steering within `±1.5°` after encoder zeroing.
- Measured wheel backlash/deadband acceptable (`<= 4.5°` recommended).
- No axle/bush walk-out after 20 loaded cycles.
"""
    (out_dir / "fixture-commissioning.md").write_text(md, encoding="utf-8")

    template = {
        "schema_version": "1.0",
        "release_stage": "M3.1_standalone_steering_fixture",
        "fixture_bench_passed": False,
        "operator": None,
        "test_date_utc": None,
        "buwizz_firmware_version": None,
        "calculated_baseline": {
            "fixture_piece_count": val_summary["fixture_placements"],
            "pinion_to_rack_overlap_mm": val_summary["pinion_to_rack_tooth_overlap_mm"],
            "equivalent_operating_deg": 25.0,
            "motor_operating_deg": round(abs(kin.motor_op_right_deg), 2),
            "motor_hard_stop_deg": round(kin.motor_stop_deg, 2),
            "equivalent_hard_stop_deg": round(abs(st_stop.equivalent_deg), 2),
        },
        "physical_measurements": {
            "dry_run_smooth_travel_pass": None,
            "pinion_rack_zero_skip_under_stall_pass": None,
            "steering_polarity_verified_right_is_positive": None,
            "detected_left_stop_motor_deg": None,
            "detected_right_stop_motor_deg": None,
            "computed_center_offset_motor_deg": None,
            "measured_left_lock_outer_wheel_deg": None,
            "measured_left_lock_inner_wheel_deg": None,
            "measured_right_lock_outer_wheel_deg": None,
            "measured_right_lock_inner_wheel_deg": None,
            "measured_neutral_deadband_backlash_deg": None,
            "twenty_cycle_pin_bush_retention_pass": None,
            "notes": "",
        },
    }
    (out_dir / "fixture-commissioning-record.template.json").write_text(
        json.dumps(template, indent=2) + "\n", encoding="utf-8"
    )


class FixtureGuide(KartGuide):
    """Render the printable A4 instructions for the standalone steering fixture."""

    def page(self, name):
        p = self.document.new_page(width=self.width, height=self.height)
        p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
        p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
        self.outline.append([1, name, p.number + 1])
        self.rule(p, 804)
        self.text(p, self.margin, 821, "LEGO 72037 RC  /  STANDALONE STEERING FIXTURE GUIDE", 8, SECONDARY, True)
        label = f"{p.number + 1:02d}"
        self.text(p, self.width - self.margin - self.bold.text_length(label, 9), 821, label, 9, SECONDARY, True)
        return p

    def write(self, destination: Path):
        for page_num, link in self.links:
            self.document[page_num].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({
            "title": "LEGO 72037 RC Standalone Steering Fixture Assembly & Commissioning Guide",
            "subject": "Standalone bench prototype instructions for Option C powered steering",
            "author": "Mario Bot project",
            "keywords": "72037, LEGO, Technic, steering fixture, 88013, 3743, 10928, assembly",
        })
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


def generate_fixture_pdf(fixture: SteeringFixture, proc_summary: dict, val_summary: dict, out_dir: Path) -> Path:
    """Render and write printable A4 illustrated standalone steering fixture manual."""
    model, plan = _fixture_step_plan(fixture)
    kin = fixture.kin
    st_stop = kin.solve_motor(kin.motor_stop_deg)

    with TemporaryDirectory() as tmp:
        painter = InstructionRenderer(fixture.lib, Path(tmp))
        guide = FixtureGuide(painter)

        # Page 1: Cover & Calculated Baseline Summary
        p = guide.page("Cover & baseline specification")
        n_fix = val_summary["fixture_placements"]
        guide.heading(p, "LEGO 72037 RC · PROTOTYPE RELEASE", f"{n_fix} PIECES · STANDALONE", "Steering fixture instructions")
        hero = painter.picture(fixture.flat(0.0), new=None, view=(0.95, -0.72, 1.0))
        guide.images(p, [(hero, f"Standalone Option C positive-mesh 8T:3743 powered steering fixture ({n_fix} pcs)")], 96, 250)
        y = guide.box(
            p,
            356,
            "BUILD AND BENCH-TEST THIS STANDALONE FIXTURE FIRST (fixture_bench_passed = false). "
            f"Preserved baseline: ±25.00° eq (±{abs(kin.motor_op_right_deg):.2f}° motor), "
            f"shaft-keyed hard stops ±{abs(val_summary['physical_hard_stop_motor_deg'][1]):.2f}° motor (±{abs(st_stop.equivalent_deg):.2f}° eq), "
            f"+{val_summary['pinion_to_rack_tooth_overlap_mm']:.3f} mm 8T:3743 radial tooth overlap, "
            "0 interferences across neutral & lock poses. Do NOT increase steering travel.",
            warning=True,
        )
        y = guide.paragraph(
            p,
            guide.margin,
            y + 16,
            f"Procurement split: {proc_summary['total_fixture_pieces']} total pieces = "
            f"{proc_summary['donor_72037_direct']} direct donor 72037 parts (front wheels, tyres, hubcaps, 2741 wheel) + "
            f"{proc_summary['donor_72037_repurposed']} Technic parts repurposed from disassembled 72037 core + "
            f"{proc_summary['additional_lego_pieces']} additional LEGO pieces ({proc_summary['additional_unique_lots']} BrickLink lots) + "
            "1× 88013 Powered Up Large Motor (plus BuWizz 3.0 Pro hub on the bench for commissioning).",
            guide.inner,
            9.5,
            13.6,
        )
        # Clickable compact TOC
        guide.rule(p, y + 6)
        toc_entries = [
            ("Parts inventory & sorting", f"Exact {n_fix}-pc fixture BOM", 1),
            (f"Steps 01–{len(plan):02d} · Illustrated assembly", "Open frame to finished steering", 2),
            ("Rack pivot comparison", "Loose-parts fit test before closure", 3 + len(plan)),
            ("Bench sweep & commissioning", f"±25° / ±{abs(st_stop.equivalent_deg):.2f}° check & log", 2 + len(plan)),
        ]
        col_w = (guide.inner - 18) / 2
        toc_y = y + 22
        for idx, (title, sub, pg) in enumerate(toc_entries):
            x = guide.margin + (idx % 2) * (col_w + 18)
            yy = toc_y + (idx // 2) * 32
            guide.text(p, x, yy, title, 9.6, INK, True)
            guide.text(p, x, yy + 12, sub, 8.2, SECONDARY)
            guide.links.append((p.number, {"kind": pdf.LINK_GOTO, "from": pdf.Rect(x, yy - 10, x + col_w, yy + 18), "page": pg}))

        # Page 2: Parts Prep & BOM Summary Table
        p = guide.page("Parts inventory & sorting")
        guide.heading(p, "PREPARATION", "FIXTURE-BOM.CSV", "Standalone fixture parts inventory")
        y = guide.paragraph(
            p,
            guide.margin,
            100,
            "Sort the parts below before starting. All hidden structural Technic beams, pins, bushes, and axles accept "
            "flexible colors; exact colors only apply to retained donor 72037 wheels, hubcaps, and the 2741 steering wheel. "
            "See fixture-bricklink-wanted.xml for the exact additional-only BrickLink order.",
            guide.inner,
            9.2,
            13.2,
        )
        y += 8
        # Compact 2-column table of all unique fixture BOM lines
        rows = proc_summary["bom_rows"]
        col_w = (guide.inner - 14) / 2
        half = (len(rows) + 1) // 2
        for side_i, chunk in enumerate((rows[:half], rows[half:])):
            x0 = guide.margin + side_i * (col_w + 14)
            yy = y
            guide.text(p, x0, yy, "Part (BL ID)", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 62, yy, "Tot", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 40, yy, "Don", 7.8, ACCENT, True)
            guide.text(p, x0 + col_w - 18, yy, "Buy", 7.8, ACCENT, True)
            yy += 11
            for r in chunk:
                desc = r["description"]
                if desc == "35394.dat":
                    desc = "Original front hubcap"
                lbl = f"{desc} ({r['bricklink_id']})"
                avail_w = col_w - 68
                lw = guide.regular.text_length(lbl, 7.2)
                fs = min(7.2, max(5.6, 7.2 * avail_w / lw)) if lw else 7.2
                guide.text(p, x0, yy, lbl, fs, INK)
                guide.text(p, x0 + col_w - 60, yy, str(r["total_qty"]), 7.2, INK, True)
                don_q = r["donor_72037_direct_qty"] + r["donor_72037_repurposed_qty"]
                guide.text(p, x0 + col_w - 38, yy, str(don_q), 7.2, SECONDARY)
                buy_q = r["additional_lego_qty"] + r["rc_electronics_qty"]
                guide.text(p, x0 + col_w - 16, yy, str(buy_q), 7.2, ACCENT if buy_q else SECONDARY, buy_q > 0)
                yy += 11.2

        # Incremental build steps.
        built = []
        for idx, (chapter, step, new_parts, previous) in enumerate(plan, 1):
            p = guide.page(f"Step {idx:02d} — {step.title}")
            guide.heading(p, "STANDALONE STEERING FIXTURE", f"STEP {idx:02d} OF {len(plan):02d} · +{len(new_parts)} PCS", step.title)
            pics = detail_images(model, painter, chapter, step, new_parts, previous, {}, built)
            cards = part_cards_for_step(step, new_parts, painter)
            rows_n = (len(cards) + (2 if len(cards) <= 2 else 3) - 1) // (2 if len(cards) <= 2 else 3)
            dual_h = 176 if rows_n <= 3 else (154 if rows_n == 4 else 138)
            y = guide.diagrams(p, pics, 95, single_h=305, dual_h=dual_h)
            y = guide.part_cards(p, cards, y + 14)
            y = guide.paragraph(p, guide.margin, y + 10, step.instruction, guide.inner, 9.2, 13.0)
            if step.note:
                guide.box(p, y + 8, step.note, warning=(step.special == "pinion-mesh"))
            built.extend(new_parts)

        # Final Page: Full-Lock Sweep Verification & Bench Commissioning Checklist
        p = guide.page("Bench sweep verification & commissioning")
        guide.heading(p, "COMMISSIONING", "BENCH VERIFICATION", "Full-lock sweep & initial test procedure")
        pic_l = painter.picture(fixture.flat(kin.motor_op_left_deg), new=None, view=TOP, up=FRONT_UP, annotate=painter.markers())
        pic_r = painter.picture(fixture.flat(kin.motor_op_right_deg), new=None, view=TOP, up=FRONT_UP, annotate=painter.markers())
        y = guide.images(
            p,
            [
                (pic_l, f"Full LEFT: motor {kin.motor_op_left_deg:.2f}° -> eq -25.0°"),
                (pic_r, f"Full RIGHT: motor +{kin.motor_op_right_deg:.2f}° -> eq +25.0°"),
            ],
            96,
            190,
        )
        y = guide.box(
            p,
            y + 10,
            "DO NOT SKIP BENCH TESTING: Record all measured wheel angles, stall stop encoder counts, backlash deadband, "
            "and 20-cycle pin retention results in fixture-commissioning-record.template.json before disassembling the "
            "rest of LEGO 72037 or buying cosmetic bodywork parts.",
            warning=True,
        )
        checks = [
            "1. Unpowered dry-run: Confirm smooth rack glide inside 32065 rails, positive +1.772 mm 8T:3743 tooth overlap, and crisp red hard stops at ±7.2 mm.",
            "2. Neutral & polarity: Center wheels dead-ahead, connect 88013 to BuWizz 3.0 Pro PU Port 3, test slow +15° motor command (wheels must steer RIGHT).",
            f"3. Conservative sweep: Cycle 5× at ±15° equivalent (~±55° motor) before stepping to ±25.0° (±{abs(kin.motor_op_right_deg):.2f}° motor).",
            f"4. Low-torque hard-stop seek: At <= 20% duty, verify symmetric left/right stall at ~±{kin.motor_stop_deg:.2f}° motor (±{abs(st_stop.equivalent_deg):.2f}° eq) with ZERO pinion tooth skip.",
            "5. Deadband & endurance: Measure left-vs-right return-to-center backlash (target <= 4.5°) and run 20 full-lock cycles under light tyre drag checking bush/pin retention.",
        ]
        yy = y + 14
        for line in checks:
            yy = guide.paragraph(p, guide.margin, yy, line, guide.inner, 9.2, 13.4) + 5

        rack_pivot_comparison(guide, painter, fixture.steering_parts)
        pdf_path = out_dir / FIXTURE_PDF_NAME
        guide.write(pdf_path)
    return pdf_path


def export_standalone_steering_fixture_package(
    out_dir: Path,
    *,
    library=None,
    render_pdf: bool = True,
    quiet: bool = False,
) -> dict:
    """Build, validate, and export the complete standalone steering fixture release package."""
    fixture_dir = out_dir / "steering-fixture"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    fixture = SteeringFixture(library)
    val_summary, study, table = fixture.export_and_validate(fixture_dir)
    proc_summary = _export_fixture_procurement(fixture, fixture_dir)
    _write_fixture_commissioning_files(fixture, proc_summary, val_summary, fixture_dir)
    pdf_path = generate_fixture_pdf(fixture, proc_summary, val_summary, fixture_dir) if render_pdf else None

    manifest = {
        "package": "LEGO 72037 RC — Standalone Steering Fixture Release Package (M3.1)",
        "fixture_passed_digital_validation": val_summary["standalone_fixture_passed"],
        "fixture_bench_passed": False,
        "piece_count": proc_summary["total_fixture_pieces"],
        "donor_72037_direct": proc_summary["donor_72037_direct"],
        "donor_72037_repurposed": proc_summary["donor_72037_repurposed"],
        "additional_lego_pieces": proc_summary["additional_lego_pieces"],
        "additional_unique_lots": proc_summary["additional_unique_lots"],
        "pdf_path": pdf_path.name if pdf_path else None,
        "pdf_size_kb": round(pdf_path.stat().st_size / 1024.0, 1) if pdf_path else None,
        "validation": val_summary,
    }
    (fixture_dir / "fixture-package-summary.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if not quiet:
        print(
            f"Standalone steering fixture package: {manifest['piece_count']} pcs "
            f"(donor={manifest['donor_72037_direct']}+{manifest['donor_72037_repurposed']}, "
            f"buy={manifest['additional_lego_pieces']}), PDF={manifest['pdf_size_kb']} KB, "
            f"passed={manifest['fixture_passed_digital_validation']}"
        )
    return manifest


if __name__ == "__main__":
    export_standalone_steering_fixture_package(Path("build/72037-kart-test-fixture"))
