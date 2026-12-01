#!/usr/bin/env python3
"""Build the active fixed-ratio deliverables."""
from collections import Counter
from dataclasses import replace
from html import escape
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from design import Kart
from export import export_models, write_csv
from generate import HERE, ROOT
from generate_revision import exploded
from geometry import Library, X, Y, Z
from package_revision import dependencies
from revision import TechnicKart
from v3 import DonorKart
from v3_inventory import Allocation, baseline_metrics, catalog
from v3_validate import report

OUTPUT = ROOT / "models/72037-rc-v3"


def editable(parts, path, title):
    lines = [f"0 FILE {path.stem}.ldr", f"0 {title}", "0 BFC CERTIFY CCW"]
    for p in parts:
        lines.extend((f"0 // {p.name}", p.line()))
    lines.append("0 NOFILE")
    path.write_text("\n".join(lines)+"\n")


def fixtures(kart, output, label="V3", include_historical=True):
    out = output / "fixtures"
    out.mkdir(exist_ok=True)
    steer = [p for p in kart.sections["technic-chassis"] if p.name.startswith("longitudinal rail ")]
    steer += kart.sections["front-frame"] + kart.sections["front-steering"]
    rear = kart.sections["drive-right"]
    designs = [
        ("direct-steering", f"{label} stand-alone direct steering module", steer),
        ("rear-gearbox", f"{label} right 3:1 gearbox; mirror left from full model", rear),
    ]
    if include_historical:
        old = TechnicKart(kart.lib, "8-24")
        coupon = old.sections["front-frame"] + old.sections["front-steering"]
        designs.append(("v2-rack-diagnostic", "Historical V2 rack and pinion interference fixture", coupon))
    for name, title, parts in designs:
        editable(parts, out / f"{name}.mpd", title)
        rows = [{"ldraw_part": part, "bricklink_part": catalog(part)[0],
                 "quantity": count, "notes": "Optional fixture. Transfer vehicle parts when practical."}
                for part, count in sorted(Counter(p.part for p in parts).items())]
        write_csv(out / f"{name}-bom.csv", rows)
    return tuple(parts for _, _, parts in designs)


def render(kart, out, label="V3", *, show_nose_on_rolling_chassis=True):
    from render import Renderer
    images = out / "renders"
    images.mkdir(exist_ok=True)
    renderer = Renderer(kart.lib)
    renderer.overview(kart, images)
    renderer.save(exploded(kart, "drivetrain"), images / "exploded-drivetrain.png",
                  (1, -1, 1), -Y, f"{label} 3:1 rear drivetrain | exploded right side")
    steered = kart.sections["front-frame"] + kart.sections["front-steering"]
    lifts = (("Powered Up", -110), ("motor bridge", -53), ("central", -33),
             ("tie bar", -52), ("kingpin", -23))
    expanded = [replace(p, p=p.p + next((dy for key, dy in lifts if key in p.name), 0)*Y)
                for p in steered]
    renderer.save(expanded, images / "exploded-steering.png", (1, -1, 1), -Y,
                  f"{label} direct crank steering | exploded")
    for section in ("technic-chassis", "front-frame", "hub-and-seat", "mario-lower-body",
                    "retained-bodywork"):
        renderer.save(kart.sections[section], images / f"{section}.png", (1, -1, 1), -Y,
                      section.replace("-", " ").title())
    bare = [p for p in kart.flat() if not p.name.startswith("Mario ")]
    if not show_nose_on_rolling_chassis:
        nose = {p.name for p in kart.sections["retained-bodywork"]}
        bare = [p for p in bare if p.name not in nose]
    renderer.save(bare, images / "rolling-chassis.png", (1, -1, 1), -Y,
                  f"{label} chassis before installing the complete donor figure")
    return renderer


ASSEMBLY = [
    ("Pin the main chassis", "technic-chassis",
     "Pin the 15L rails to the transverse beams and 3 × 3 joints. Use the seat-side upper rails and keep the two rear-face holes on each joint clear for the motor cage."),
    ("Preload the rear shafts", "exploded-drivetrain",
     "Build the two mirrored cages. Install the 8T pinion on the outside rearward output and the 24T gear on the wheel axle. Insert the shafts and thrust collars before securing the middle rails and the T bearings. Confirm the selected motor socket is the slower one at equal PWM."),
    ("Close the rear boxes and fit the donor wheels", "exploded-drivetrain",
     "Pin all three bearing stations. Turn by hand before fitting tyres. Fit the outer bushes and both stock rear rim and tyre assemblies. Finish with the full thrust bush, stock keyed round brick and printed yellow dish."),
    ("Fit the front box", "front-frame",
     "Pin the front splice over the main rail ends. Keep the two narrow nose kingpin splice locations free of other fasteners. Hold each steering knuckle between the 15L crossbeams and use the 5L kingpin and lower half bush."),
    ("Install the direct steering and mechanical stops", "exploded-steering",
     "Build the motor bridge in the inner 3L pin stations. With the motor removed, insert the 5L drive shaft from above. Install the motor and its face pins. Place two thin 40 LDU keyed links on each kingpin and on the central axle. Pass the left, right and centre follower axles through the matching tie-bar holes. The centre axle tip reaches below the arms and contacts the front stop crossbar."),
    ("Fit the front wheels and wiring", "rolling-chassis",
     "Fit both spindles through the knuckles with the inner half bushes and full thrust bushes. Fit the stock front assemblies and caps. Verify the steering and cable travel by hand, then plug one rear motor into each PF port and the steering motor into a Powered Up port."),
    ("Install the seat and removable red nose", "hub-and-seat",
     "Fasten the hub with the four 3L docks. Fit the studded seat columns, the transverse plate and the deck, set two studs farther back than V2 on the donor spacer plate. The detachable nose sits on three stud pins. Use the donor emblem and blue trim tiles."),
    ("Dry-fit and bench test the complete stock figure", "mario-lower-body",
     "Build the full figure from official LEGO steps 419–700. This view shows partial clearance reference geometry. Fit the base to the seat, check both shoes and hands against the motor and leads, and confirm the seat top lifts for charging and power access. Follow the bench commissioning checklist before powering the chassis."),
]


def construction(out):
    start = """<!doctype html><html lang="en"><meta charset="utf-8"><title>72037 V3 construction</title>
<style>body{font:16px/1.53 system-ui;max-width:57rem;margin:2rem auto;padding:0 1rem;color:#17283d}
section{margin:2rem 0}img{width:100%;display:block}aside{background:#fff1db;padding:1rem}
@media print{section{break-inside:avoid}img{max-height:14cm;object-fit:contain}}</style>
<h1>LEGO 72037 V3 assembly</h1>
<aside>Engineering review copy. The vehicle remains unvalidated physically.
Read the validation and commissioning documents before procurement or a powered test.</aside>"""
    sections = []
    for index, (title, image, comment) in enumerate(ASSEMBLY, 1):
        sections.append(f'<section><h2>{index:02} {escape(title)}</h2><p>{escape(comment)}</p>'
                        f'<img src="renders/{image}.png" alt="{escape(title)}"></section>')
    (out / "construction.html").write_text(start + "\n".join(sections)
                                        + '<p><a href="https://www.lego.com/en-us/service/building-instructions/72037">Official LEGO 72037 instructions</a></p>')



def pdf_construction(out, stats):
    from assembly_pdf import ACCENT, INK, SECONDARY, Guide
    from pymupdf import Rect

    guide = Guide()
    p = guide.page("V3 assembly and index")
    guide.heading(p, "LEGO 72037", "V3  ·  3:1", "RC chassis assembly")
    image = out / "renders/rolling-chassis.png"
    guide.images(p, [(image.read_bytes(), "V3 chassis with the donor wheels and detachable nose")],
                 116, 324)
    guide.box(p, 451, "Engineering review copy. The prototype is untested physically. The assembly "
              "illustrations document the fixed 3:1 configuration and donor interfaces.", warning=True)
    steer = stats["verified_geometry"]["steering"]
    dims = stats["verified_geometry"]["nominal_dimensions"]
    guide.paragraph(p, guide.margin, 532,
                    f"The modeled drivetrain has a 3:1 reduction. The steering command range is "
                    f"±{steer['command_range_deg'][1]}° and nominal ground clearance is "
                    f"{dims['ground_clearance_mm']:.1f} mm. Keep the vehicle unpowered until "
                    f"the build passes the bench checks in commissioning.md.", guide.inner, 11, 16)
    guide.contents(p, 610, [
        ("Pinned chassis", "Steps 01–02", 1),
        ("Rear wheels and front box", "Steps 03–04", 3),
        ("Direct steering and wiring", "Steps 05–06", 5),
        ("Seat, nose and Mario", "Steps 07–08", 7),
    ])
    for index, (title, diagram, instructions) in enumerate(ASSEMBLY, 1):
        p = guide.page(title)
        guide.text(p, guide.margin, 54, f"STEP {index:02} / {len(ASSEMBLY):02}", 10, ACCENT, True)
        top = guide.paragraph(p, guide.margin, 90, title, guide.inner, 24, 28, INK, True)
        p.insert_image(Rect(guide.margin, top + 8, guide.width - guide.margin, 460),
                       stream=(out / "renders" / f"{diagram}.png").read_bytes())
        end = guide.paragraph(p, guide.margin, 493, instructions, guide.inner, 12, 19)
        note = ("Use the complete donor figure from the original LEGO manual. "
                "The illustrated parts establish the reference pose only." if index == 8 else
                "Use the editable subassembly and the donor inventory ledger to identify the parts.")
        guide.box(p, end + 16, note, warning=index == 8)
        guide.paragraph(p, guide.margin, end + 78, "See the commissioning checklist and CAD validation before assembly is accepted.",
                        guide.inner, 9.5, 14, SECONDARY)
    guide.write(out / "72037-v3-assembly.pdf")

def procurement_report(out, before, after):
    labels = {"donor_reused": "Donor pieces reused", "donor_utilization_percent": "Donor utilization %",
              "additional_lego_pieces": "Additional LEGO pieces, including 88013",
              "distinct_additional_part_ids": "Distinct mechanical part IDs",
              "bricklink_purchase_lines": "Mechanical BrickLink purchase lines"}
    lines = ["# V3 donor use and procurement", "",
             "The historical V2 motor line is already excluded from the two mechanical category comparisons.",
             "", "| Metric | V2 | V3 |", "| --- | ---: | ---: |"]
    for k, label in labels.items():
        a = before[k] - (1 if k in ("distinct_additional_part_ids", "bricklink_purchase_lines") else 0)
        b = after[k]
        lines.append(f"| {label} | {a:g} | {b:g} |")
    lines += ["", "## Stock assigned by assembly", "", "| Assembly | V2 | V3 |", "| --- | ---: | ---: |"]
    previous_groups = before["donor_by_assembly"]
    current_groups = after["donor_by_assembly"]
    for k in sorted(set(previous_groups) | set(current_groups)):
        lines.append(f"| {k.replace('_', ' ').capitalize()} | {previous_groups.get(k, 0)} | "
                     f"{current_groups.get(k, 0)} |")
    lines += ["", "V2 assembly allocation follows its section order when multiple parts "
                "share the same identity and colour."]
    lines += ["", "No guaranteed spares are credited. Prices and shipping were left open.",
              "The 88013 is in the separate electronics list. Colour is flexible in the vehicle’s mechanical wanted list.",
              "", "Optional trial stock only includes 87761 and alternative 12T steering pinions for the historical "
              "coupon. Bench fixtures can use hardware and parts temporarily removed from the vehicle. "
              "Fixture quantities are outside the vehicle list."]
    (out / "procurement-report.md").write_text("\n".join(lines)+"\n")
    data = {"v2_reported": before, "v3": after, "procurement_cost_estimate": None,
            "v2_electronics_88013_in_reported_lego_totals": True,
            "v3_electronics_88013_in_lego_piece_metric": True}
    (out / "procurement-comparison.json").write_text(json.dumps(data, indent=2)+"\n")


def package(kart, out, archive, reference, fixture_parts, *,
            release="72037-rc-v3", release_files=None):
    files = {Path("models") / release / p.relative_to(out): p for p in out.rglob("*")
             if p.is_file() and (release_files is None or p.relative_to(out) in release_files)}
    if release_files is not None and len(files) != len(release_files):
        raise ValueError("Missing deliverables in the release output")
    files.update({Path("ldraw/rc72037") / p.name: p for p in HERE.iterdir()
                  if p.suffix in (".py", ".md", ".csv", ".txt", ".html")
                  or p.name.endswith(".template.json")})
    for name in ("model-bom.csv", "additional-parts.csv"):
        files[Path("models/72037-rc-v2/8-24")/name] = reference.with_name(name)
    seeds = {"22169c01.dat", "58124c01.dat", "23816a.dat", "32270.dat", "3590.dat"}
    for rows in (*fixture_parts, kart.flat(), Kart(kart.lib).flat(), TechnicKart(kart.lib).flat()):
        seeds.update(p.part for p in rows)
    for p in dependencies(kart.lib, seeds):
        files[Path("build/ldraw/library/ldraw")/p.relative_to(kart.lib.root)] = p
    for name in ("LDConfig.ldr", "CAreadme.txt", "CAlicense.txt", "CAlicense4.txt", "Readme.txt"):
        if (p := kart.lib.root / name).is_file():
            files[Path("build/ldraw/library/ldraw") / name] = p
    archive.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        index = ZipInfo(f"{release}/START-HERE.md", date_time=(2026, 11, 30, 0, 0, 0))
        z.writestr(index, f"Open [the assembly and procurement guide](models/{release}/README.md).\n")
        for p, local in sorted(files.items()):
            info = ZipInfo(f"{release}/{p.as_posix()}", date_time=(2026, 11, 30, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info, local.read_bytes())
    print(archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--baseline", type=Path,
                        default=ROOT / "models/72037-rc-v2/8-24/additional-parts.csv")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--require-clean-cad", action="store_true")
    args = parser.parse_args()
    passed = None
    if args.run_tests:
        passed = subprocess.run([sys.executable, "-m", "unittest", "discover",
                                 "-s", str(HERE)], cwd=ROOT, check=False).returncode == 0
    args.output.mkdir(parents=True, exist_ok=True)
    library = Library(args.library)
    kart = DonorKart(library)
    allocated = Allocation(kart)
    after = allocated.export(args.output)
    before = baseline_metrics(args.baseline, TechnicKart(library, "8-24"))
    fixture_parts = fixtures(kart, args.output)
    stats = report(kart, allocated, regressions=passed)
    (args.output / "validation.json").write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n")
    export_models(kart, args.output, source="v3.py", label="V3 fixed 3:1")
    procurement_report(args.output, before, after)
    construction(args.output)
    shutil.copyfile(HERE / "v3_notes.md", args.output / "engineering-decisions.md")
    shutil.copyfile(HERE / "v3_control.md", args.output / "commissioning.md")
    shutil.copyfile(HERE / "v3_readme.md", args.output / "README.md")
    shutil.copyfile(HERE / "v3_changelog.md", args.output / "CHANGELOG.md")
    if not args.no_render:
        render(kart, args.output)
        pdf_construction(args.output, stats)
    if args.archive:
        package(kart, args.output, args.archive, args.baseline, fixture_parts)
    is_clean = stats["statuses"]["cad_acceptance_passed"]
    print(f"{args.output} · CAD acceptance {is_clean} · build_ready=false")
    return int(passed is False or (args.require_clean_cad and not is_clean))


if __name__ == "__main__":
    raise SystemExit(main())
