"""Generate the donor-first bench model, instructions and purchasing files."""
import argparse
import json
from pathlib import Path
import shutil
import unittest

from ldraw.cad.export import export_models
from ldraw.cad.geometry import Library
from ldraw.cad.inventory import Allocation
from ldraw.cad.package import archive_review
from ldraw.cad.paths import LIBRARY, ROOT
from ldraw.cad.procurement import reconcile_procurement, release_purchasing
from ldraw.cad.prototype import PrototypeKart, prototype_report
from ldraw.cad.prototype_instructions import construction, illustrations, pdf_construction
from ldraw.cad.prototype_views import fixtures

DOCS = ("README.md", "engineering-decisions.md", "commissioning.md",
        "commissioning-record.template.json", "bodywork.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=LIBRARY)
    parser.add_argument("--output", type=Path, default=ROOT / "build/prototype")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--require-clean-cad", action="store_true")
    args = parser.parse_args()

    passed = None
    if args.run_tests:
        suite = unittest.defaultTestLoader.loadTestsFromName("ldraw.cad.test_prototype")
        passed = unittest.TextTestRunner().run(suite).wasSuccessful()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    library = Library(args.library)
    kart = PrototypeKart(library)
    allocation = Allocation(kart)
    counts = allocation.export(out)
    export_models(kart, out, source="prototype.py", label="Bench prototype, fixed 3:1")
    release_purchasing(out)
    stats = prototype_report(kart, allocation, reconcile_procurement(out, allocation), passed)
    (out / "validation.json").write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n")
    (out / "procurement-report.md").write_text(
        f"# Bench prototype procurement\n\nBuy **{counts['mechanical_lego_pieces']} mechanical pieces** "
        f"on **{counts['bricklink_purchase_lines']}** BrickLink lines, one donor set, and the electronics "
        "from the separate list.\n\n[Wanted list](bricklink-wanted.xml) · [Additional parts](additional-parts.csv) "
        "· [Electronics](electronics.csv) · [Optional spares](optional-spares.csv)\n")
    for name in DOCS:
        source = ROOT / "models/prototype" / name
        if source.resolve() != (out / name).resolve():
            shutil.copyfile(source, out / name)
    construction(out)
    fixtures(kart, out)
    if not args.no_render:
        illustrations(kart, out, stats)
        pdf_construction(out, stats)
    if args.archive:
        archive_review(out, args.archive, library, title="Bench prototype")
    ready = stats["statuses"]["cad_acceptance_passed"]
    print(f"{out} · CAD acceptance {ready} · build_ready=false")
    return int(passed is False or (args.require_clean_cad and not ready))


if __name__ == "__main__":
    raise SystemExit(main())
