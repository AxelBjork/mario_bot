#!/usr/bin/env python3
"""Generate the V3.1 prototype construction and purchase package."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from export import export_models
from generate import HERE, ROOT
from generate_v3 import fixtures, package
from geometry import Library
from v3 import DonorKart
from v3_inventory import Allocation
from v31 import PrototypeKart, prototype_report
from v31_instructions import PDF_NAME, construction, illustrations, pdf_construction
from v31_procurement import reconcile_procurement, release_purchasing

RELEASE = "72037-rc-v3.1"
OUTPUT = ROOT / "models" / RELEASE
BASELINE = ROOT / "models/72037-rc-v2/8-24/additional-parts.csv"
DOCS = {
    "README.md": "v31_readme.md",
    "engineering-decisions.md": "v31_notes.md",
    "commissioning.md": "v31_commissioning.md",
    "commissioning-record.template.json": "v31_commissioning_record.template.json",
    "bodywork.md": "v31_bodywork.md",
    "CHANGELOG.md": "v31_changelog.md",
}


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def procurement_report(out, before, after):
    v3, v31 = before["mechanical_lego_pieces"], after["mechanical_lego_pieces"]
    savings = v3 - v31
    lines = [
        "# V3.1 prototype procurement", "",
        f"Buy **{v31} mechanical LEGO pieces** on **{after['bricklink_purchase_lines']}** "
        "BrickLink lines, one donor set, and the electronics on the separate list.", "",
        "| Metric | V3 | V3.1 |", "| --- | ---: | ---: |",
    ]
    for key, label in (
        ("mechanical_lego_pieces", "Mandatory additional mechanical pieces"),
        ("distinct_additional_part_ids", "Distinct purchased mechanical IDs"),
        ("bricklink_purchase_lines", "BrickLink purchase lines"),
        ("donor_reused", "Donor pieces including 795 for Mario"),
        ("donor_utilization_percent", "Donor utilization (%)"),
    ):
        lines.append(f"| {label} | {before[key]:.2f} | {after[key]:.2f} |" if key.endswith("percent")
                     else f"| {label} | {before[key]} | {after[key]} |")
    lines += [f"| Non-Mario donor pieces | {before['donor_reused'] - 795} | {after['donor_reused'] - 795} |",
              "", f"The donor 6541 upper seat bricks save {savings} purchased 3005 bricks. "
              "Both designs keep the same number of modeled vehicle placements.", "",
              "| Donor allocation | V3 | V3.1 |", "| --- | ---: | ---: |"]
    for key, count in sorted(after["donor_by_assembly"].items()):
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {before['donor_by_assembly'][key]} | {count} |")
    lines += [
        "", "Use [bricklink-wanted.xml](bricklink-wanted.xml) for the mechanical order. "
        "Its colour fields are omitted for flexible-colour parts. Check the exact mould notes and "
        "catalogue entries in [additional-parts.csv](additional-parts.csv). "
        "The 8T gear is 10928 and the 24T is the single-hole 3648. The 88013 is on [electronics.csv](electronics.csv). "
        "The [optional spares](optional-spares.csv) are outside the mandatory order. "
        "Donor spares and relative seller prices were excluded from the calculation.", "",
        "[BrickLink XML field definitions](https://www.bricklink.com/help.asp?helpID=207)", "",
    ]
    (out / "procurement-report.md").write_text("\n".join(lines), encoding="utf-8")
    write_json(out / "procurement-comparison.json", {
        "v3": before, "v3_1": after, "mechanical_pieces_saved": savings,
        "distinct_purchase_lines_saved": before["bricklink_purchase_lines"] - after["bricklink_purchase_lines"],
        "steering_motor_purchased_separately": True, "procurement_cost_estimate": None,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--require-clean-cad", action="store_true")
    args = parser.parse_args()
    if args.archive and args.no_render:
        parser.error("--archive requires the rendered assembly guide")
    if args.archive and not args.run_tests:
        parser.error("--archive requires --run-tests")
    tests_passed = None
    if args.run_tests:
        tests_passed = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE)],
                                      cwd=ROOT, check=False).returncode == 0
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    lib = Library(args.library)
    kart = PrototypeKart(lib)
    allocation = Allocation(kart)
    after = allocation.export(out)
    before = Allocation(DonorKart(lib)).metrics()
    export_models(kart, out, source="v31.py", label="V3.1 prototype fixed 3:1")
    release_purchasing(out)
    reconciled = reconcile_procurement(out, allocation)
    stats = prototype_report(kart, allocation, reconciled, tests_passed)
    write_json(out / "validation.json", stats)
    procurement_report(out, before, after)
    construction(out)
    for target, source in DOCS.items():
        shutil.copyfile(HERE / source, out / target)
    fixture_parts = fixtures(kart, out, label="V3.1", include_historical=False)
    if not args.no_render:
        illustrations(kart, out, stats)
        pdf_construction(out, stats)
    statuses = stats["statuses"]
    if args.archive and statuses["suitable_for_physical_prototype_construction"]:
        files = {Path(p) for p in (*DOCS, PDF_NAME, "72037-rc.mpd", "additional-parts.csv",
                                  "bricklink-wanted.xml", "construction.html", "donor-reuse.csv",
                                  "electronics.csv", "inventory-ledger.json", "model-bom.csv",
                                  "optional-spares.csv", "procurement-comparison.json", "procurement-report.md",
                                  "unused-donor.csv", "validation.json")}
        files.update(Path("subassemblies") / f"{section}.ldr" for section in kart.sections)
        for fixture in ("direct-steering", "rear-gearbox"):
            files.update({Path("fixtures") / f"{fixture}.mpd", Path("fixtures") / f"{fixture}-bom.csv"})
        renders = ("isometric", "rear-isometric", "top", "side", "front", "steering-left", "steering-right",
                   "exploded-drivetrain", "exploded-steering", "technic-chassis", "front-frame", "hub-and-seat",
                   "mario-lower-body", "retained-bodywork", "rolling-chassis", "motor-output", "mario-fit",
                   "cable-fit")
        files.update(Path("renders") / f"{name}.png" for name in renders)
        package(kart, out, args.archive, BASELINE, fixture_parts, release=RELEASE, release_files=files)
    print(f"{out} · CAD acceptance {statuses['cad_acceptance_passed']} · build_ready=false")
    return int(tests_passed is False or
               (args.require_clean_cad and not statuses["cad_acceptance_passed"]) or
               (args.archive is not None and not statuses["suitable_for_physical_prototype_construction"]))


if __name__ == "__main__":
    raise SystemExit(main())
