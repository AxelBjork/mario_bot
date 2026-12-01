#!/usr/bin/env python3
"""Generate the V4 front axle and downstream packaging review."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "rc72037"
sys.path.insert(0, str(BASE))

from alternatives import assess
from axle import TrackAxle
from fixtures import editable_sections, layout_preview, part_inventory
from geometry import Library, Y, Z
from package_revision import dependencies
from vehicle_layout import layouts
from plots import steering_plots
from steering_validation import report

OUTPUT = ROOT / "models/72037-rc-v4"
MPD = "front-axle.mpd"


def render(axle, validation, previews, out):
    from render import Renderer

    r = Renderer(axle.lib)
    dest = out / "renders"
    dest.mkdir(exist_ok=True)
    lo, hi = validation["command_motor_deg"]
    for key, angle, camera, up, title in (
            ("isometric", 0, (1,-1,1), -Y, "Neutral three-quarter"),
            ("top", 0, -Y, Z, "Neutral top"),
            ("front", 0, Z, -Y, "Neutral front"),
            ("side", 0, (1,0,0), -Y, "Neutral side"),
            ("left-command", lo, -Y, Z, "Left 30-degree equivalent steering"),
            ("right-command", hi, -Y, Z, "Right 30-degree equivalent steering")):
        r.save(axle.flat(angle), dest / f"{key}.png", camera, up, title)
    offsets = {"frame": 45*Y, "wheel-ends": 0*Y, "tie-link": -120*Y-30*Z,
               "motor-mount": -180*Y}
    exploded = [replace(p, p=p.p+offsets[section]) for section, parts in axle.sections.items() for p in parts]
    r.save(exploded, dest / "exploded.png", (1,-1,1), -Y, "Exploded front axle")
    for wheelbase in (208, 216, 224):
        key = f"{wheelbase}-stock-controller"
        r.save(previews[key], dest / f"layout-{wheelbase}.png", (-1,-1,1), -Y,
               f"{wheelbase} mm | hardware placement screen")
    r.save(previews["224-lower-seat-low-controller"], dest / "layout-224-lower-seat.png",
           (-1,-1,1), -Y, "224 mm with the lower rearward seat | hardware placement screen")


def assembly_pdf(out, stats):
    from assembly_pdf import Guide

    guide = Guide()
    steps = [
        ("Pin the two-bearing frame", "exploded",
         "Sandwich the middle 15L crossbar between the upper and lower 5L end beams. Insert two "
         "3L through-pins at each side to tie the three layers together. The 5L ends provide the "
         "vertically separated kingpin bearings. "
         "Pin the longitudinal stop carriers through the upper end beams. Fit one collar to each carrier."),
        ("Fit the knuckles and wheels", "front",
         "Stack the two keyed thin L arms for each side above the two lower spacer bushes. Align the keyed "
         "holes, then install the kingpins from above before mounting the motor. Fit the upper half bush on "
         "the right and two full spacer bushes under the motor bridge on the left. Keep the 42003 knuckles "
         "between the upper and lower bearings. "
         "Fit the lower half bushes, then install the wheel spindles from outboard. Fit the full inner "
         "spacer, donor rim and tyre, outer collar, adapter and original yellow cap in that order."),
        ("Fit the tie beam and servo", "isometric",
         "Lap two 3L end links beneath the 15L tie backbone with two friction pins on each side. "
         "Join each tie end to both thin arms with one frictionless pin. Pin the four tower layers "
         "and bridge from the inside out. Align the 88013 to the left kingpin and fit its two face pins."),
        ("Check the stops by hand", "right-command",
         "Confirm both wheels are free at neutral and through the sweep. The two stops engage different "
         "motor angles. Follow the bench guide to trim straight ahead in the BuWizz app and measure endpoints. "
         "Begin at about 15 degrees equivalent steering in both directions. Record actual wheel angles "
         "and current in the commissioning record."),
    ]
    first = guide.page("Track axle bench guide")
    guide.heading(first, "LEGO 72037", "TRACK EDITION  /  V4", "Front axle assembly")
    image = (out / "renders/isometric.png").read_bytes()
    guide.images(first, [(image, "Standalone steering coupon showing the original front wheels")], 116, 330)
    k = stats["hard_stop_motor_deg"]
    guide.box(first, 468, f"Preliminary bench assembly. Hard stops occur near {k[0]:.1f}° and "
              f"+{k[1]:.1f}° motor position in CAD. Verify actual stop order and neutral before powered tests.",
              warning=True)
    for index, (title, render_key, body) in enumerate(steps, 1):
        p = guide.page(title)
        guide.heading(p, f"Step {index:02}", "FRONT AXLE", title)
        image = (out / f"renders/{render_key}.png").read_bytes()
        guide.images(p, [(image, title)], 116, 330)
        guide.paragraph(p, guide.margin, 475, body, guide.inner, 12, 19)
    guide.write(out / "front-axle-assembly.pdf")


def decision_report(out, stats, alternatives, packaging, inventory):
    cr = [
        min(stats["points"], key=lambda r: abs(r["motor_deg"]-x)) for x in stats["command_motor_deg"]]
    rack = alternatives["candidates"]["rack"]["last_screened_useful_pose"]
    bell = alternatives["candidates"]["bellcrank"]["last_screened_useful_pose"]
    command = stats["command_motor_deg"]
    stop = stats["hard_stop_motor_deg"]
    margin = stats["calibration_reserve_motor_deg"]
    mechanical = sum(row["provisional_additional_lego"] for row in inventory)
    lines = [
        "# V4 Track Edition engineering decisions", "",
        "The direct-link front axle passes the scoped CAD gate. The packaging screen still has unresolved "
        "figure intersections. The full vehicle, procurement and track performance remain open.", "",
        "| Candidate | Equivalent / inner / outer at positive endpoint | Motor angle | Scrub | Decision |",
        "| --- | --- | ---: | ---: | --- |",
        f"| A. 11949, guided rack | {rack['equivalent_deg']:.1f}° / {rack['right_deg']:.1f}° / {rack['left_deg']:.1f}° | "
        f"{rack['motor_deg']:.1f}° | 20 mm at trial hub seats | Defer. Highest endpoint Ackermann error. "
        "Rack guides, supported pinion and exact mesh still open. |",
        f"| B. 11949, socket links and bellcrank | {bell['equivalent_deg']:.1f}° / {bell['right_deg']:.1f}° / {bell['left_deg']:.1f}° | "
        f"{bell['motor_deg']:.1f}° with 3:1 steering reduction | 20 mm at trial hub seats | "
        "Strong kinematic alternative. Cap retention, bellcrank stack, mounting and stops still open. |",
        f"| C. Powered kingpin and rigid tie beam | {cr[1]['equivalent_deg']:.1f}° / {cr[1]['right_deg']:.1f}° / {cr[1]['left_deg']:.1f}° | "
        f"{command[1]:.1f}° | 20 mm | Leading bench candidate. Two supported kingpins, one tie beam and positive stops. |",
        "", "A and B use kinematic models and exact 100 LDU socket spacing. Both rely on the same "
        "unresolved hub seating and cap adapter. The three pin axes match the donor rim. LEGO step "
        "395 of 42214 shows the same rim on the related three-pin front hub, which supports the basic interface. "
        "Rigid LDraw meshes cross at the trial seated offsets. Neither crossing was suppressed. "
        "Fit of the original yellow cap and end retention requires its own test. "
        "[Official LEGO 42214 manual, step 395](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6597350.pdf#page=246) "
        "· [BrickLink 11949c01 assembly](https://www.bricklink.com/v2/catalog/catalogitem.page?P=11949c01)", "",
        "## Steering precision and bench choices", "",
        f"- C commands –30° to +30° equivalent at motor angles {command[0]:.2f}° and +{command[1]:.2f}°. "
        f"The modeled stops are {stop[0]:.2f}° and +{stop[1]:.2f}°, leaving {margin[0]:.2f}° and {margin[1]:.2f}° of motor reserve. "
        f"Equivalent ±30° gives a ~360 mm rear-axle-midpoint radius at 208 mm wheelbase. "
        f"The negative endpoint has {abs(cr[0]['left_deg']):.1f}° inner and {abs(cr[0]['right_deg']):.1f}° outer wheel angle.",
        f"- At positive lock the largest C wheel-angle deviation from ideal is "
        f"{max(abs(cr[1]['left_error_deg']), abs(cr[1]['right_error_deg'])):.2f}°. "
        "The curves report both directions including the gain increase toward the positive stop. "
        "Use the measured gain or normalized steering map, then verify actual return to centre.",
        "- A has tooth backlash and guide clearance in series. B adds two socket joints per side, a bellcrank pivot "
        "and a possible steering reduction. C eliminates steering gear mesh, but the pinned beam joints, long servo shaft "
        "and motor bridge can still twist or develop play. The plotted angular leverage comes from the motion derivative. "
        "Torque reserve must be measured under front-axle load. At 6 N front load, µ = 0.65 and 20 mm scrub, "
        "the two contact patches alone could require about 0.078 N·m combined about the kingpins at a static steer.",
        "- A rack needs space for guides, motor bearings and end stops. B needs a separately supported motor reduction "
        "and ball-socket access over the full sweep. C has an exposed tie link and individually removable kingpins. "
        "Its 88013 is high and left of centre, which is the main packaging compromise.",
        f"- C uses {stats['neutral_bom_placement_count']} modeled placements. "
        f"The standalone donor-first estimate is {mechanical} additional mechanical elements plus one separately listed 88013. "
        "A and B quantities and incremental cost are open until their structures and wheel interfaces close.",
        "- Shortening the inner spacer by 10 LDU was screened at 176 mm track. The kingpin and keyed arms crossed the "
        "stock tire and rim. The selected 184 mm track and 20 mm scrub retain the full original interface. "
        "This misses the preferred ≤10 mm target. The near-positive-stop linkage gain also leaves too little "
        "symmetric reserve to release ±35° as a normal command.",
        "- The different hard-stop angles need neutral trim. The official BuWizz guide documents Center Steer and "
        "offsettable Power Curves for servo steering. Exact firmware behavior, loaded calibration and repeatability remain bench checks. "
        "[BuWizz User Guide, pp. 28–33 and 48–51](https://buwizz.com/USERGUIDE.pdf)", "",
        "## Packaging cases", "",
        "| Wheelbase | Layout variant | Cross-module solid pairs | Figure zones with contacts | CG height estimate | Rear fraction estimate |",
        "| ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in packaging["cases"]:
        mass = row["mass_properties"]
        lines.append(f"| {row['wheelbase_mm']} mm | {row['variant']} | "
                     f"{len(row['sampled_distinct_intersections'])} | {len(row['figure_envelope_overlaps'])} | "
                     f"{mass['estimated_cg_height_mm']:.1f} mm | {mass['estimated_rear_static_fraction']:.1%} |")
    preferred = next(r for r in packaging["cases"]
                     if r["wheelbase_mm"] == 224 and r["variant"] == "lower-seat-low-controller")
    plug_hits = len([n for n in preferred["neutral_plug_and_service_overlaps"] if "plug" in n.lower()
                    and not n.startswith("USB-C")])
    clearance = preferred["nominal_static_clearance"]["minimum_mm"]
    lines += [
        "", "These are component layout models. The mass estimates apply only to the shown hardware and estimated "
        "full Mario, with the new chassis, mounts and full exterior omitted. The JSON reports assembly estimates, "
        "separate wheel and axle loads from a simplified load model, yaw/pitch/roll inertia, mass sensitivity and support polygon.",
        "", "Start the next fit pass with the 224 mm case, the seat shifted 24 mm rearward and 3.2 mm down, "
        "and the controller 8 mm lower. "
        f"It has {len(preferred['sampled_distinct_intersections'])} solid intersections and "
        f"{len(preferred['figure_envelope_overlaps'])} figure envelope conflicts at nominal seated pitch over "
        f"{preferred['steering_pose_count']} steering poses. It has {plug_hits} plug envelopes with neutral conflicts "
        f"and {clearance:.1f} mm of static clearance in the partial model. The JSON records the shoe pitch "
        "sensitivity separately. Check the exact Mario geometry and design actual pinned mounts and wiring before "
        "selecting this layout. A compact motor takeoff or a lower tie plane remain options if the shoe fit fails. "
        "The swept footprint figures exclude the unresolved full hood, side pods and exhausts.",
        "", "## Controls and vehicle release gate", "",
        "Use shared throttle for physical commissioning. The stock BuWizz Tracked Steer mixer adds a steering term "
        "to each drive channel and can command unequal drive at zero throttle. The proposed curvature allocation "
        "multiplies signed throttle by left and right curvature factors. That would need a custom control path "
        "or firmware feature, plus bench timeout and fall-back validation. The road test and physics comparisons "
        "depend on a completed chassis, bodywork, cable routes and CAD-derived vehicle parameters. "
        "[BuWizz mixer documentation, pp. 34–36](https://buwizz.com/USERGUIDE.pdf)", "",
        "- Next checks are exact stock shoe and lower torso reconstruction, measured host clearances, real motor "
        "takeoff and cable routing, controllers and stop calibration on hardware, then structural integration.",
        "- Complete vehicle CAD acceptance, final procurement, comparative dynamics and physical sign-off remain open.",
    ]
    (out / "engineering-decisions.md").write_text("\n".join(lines)+"\n", encoding="utf-8")


def archive(out, target, axle, previews):
    outputs = {Path(name) for name in (
        "README.md", "engineering-decisions.md", "validation.json", MPD, "front-axle-bom.csv",
        "commissioning.template.json", "steering-transfer.json", "front-axle-assembly.pdf",
        "steering-curves.png", "architecture-comparison.png")}
    outputs.update(Path("subassemblies")/f"{s}.ldr" for s in axle.sections)
    outputs.update(Path("layout-studies")/f"{key}.mpd" for key in previews)
    outputs.update(Path("renders")/f"{name}.png" for name in (
        "isometric", "top", "front", "side", "left-command", "right-command", "exploded",
        "layout-208", "layout-216", "layout-224", "layout-224-lower-seat"))
    entries = {Path("models/72037-rc-v4")/p: out/p for p in outputs}
    for folder in (HERE, BASE):
        entries.update({p.relative_to(ROOT): p for p in folder.iterdir()
                        if p.is_file() and (p.suffix in (".py", ".md", ".csv", ".txt")
                                            or p.name.endswith(".template.json"))})
    parts = {p.part for layout in [axle.flat(), *previews.values()] for p in layout}
    parts |= {"11949.dat", "92909.dat", "11950.dat", "23801.dat", "32495c01.dat",
              "22169c01.dat", "58124c01.dat", "23816a.dat"}
    for p in dependencies(axle.lib, parts):
        entries[Path("build/ldraw/library/ldraw")/p.relative_to(axle.lib.root)] = p
    for name in ("LDConfig.ldr", "CAreadme.txt", "CAlicense.txt", "CAlicense4.txt", "Readme.txt"):
        if (p := axle.lib.root/name).is_file():
            entries[Path("build/ldraw/library/ldraw")/name] = p
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as z:
        prefix = "72037-rc-v4-review"
        z.writestr(f"{prefix}/START-HERE.md", "Open [the V4 preliminary bench and packaging review](models/72037-rc-v4/README.md).\n")
        for path, file in sorted(entries.items()):
            info = ZipInfo(f"{prefix}/{path.as_posix()}", date_time=(2026, 12, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info, file.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT/"build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--require-clean-axle", action="store_true")
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.archive and args.no_render:
        parser.error("--archive requires the rendered guide")
    tested = None
    if args.run_tests:
        tested = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE)],
                                cwd=ROOT, check=False).returncode == 0
    axle = TrackAxle(Library(args.library))
    stats = report(axle)
    alternatives = assess(axle.lib)
    packaging, previews = layouts(axle, stats)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    editable_sections(out, axle.sections, MPD, "V4 track front axle bench coupon")
    inventory = part_inventory(axle, out)
    layout_root = out / "layout-studies"
    layout_root.mkdir(exist_ok=True)
    for key, parts in previews.items():
        layout_preview(layout_root / f"{key}.mpd", parts)
    decision_report(out, stats, alternatives, packaging, inventory)
    shutil.copyfile(HERE/"guide.md", out/"README.md")
    shutil.copyfile(HERE/"commissioning.template.json", out/"commissioning.template.json")
    (out/"validation.json").write_text(json.dumps({**stats, "automated_tests_passed": tested,
                                                   "steering_alternatives": alternatives,
                                                   "vehicle_packaging_screen": packaging},
                                                  indent=2, allow_nan=False)+"\n", encoding="utf-8")
    fields = ("motor_deg", "left_deg", "right_deg", "equivalent_deg")
    lookup = [{k: row[k] for k in fields} for row in stats["points"]
              if stats["command_motor_deg"][0] <= row["motor_deg"] <= stats["command_motor_deg"][1]]
    (out/"steering-transfer.json").write_text(json.dumps({"scope": "CAD axle only", "points": lookup},
                                                        indent=2)+"\n", encoding="utf-8")
    if not args.no_render:
        render(axle, stats, previews, out)
        steering_plots(out, stats, alternatives)
        assembly_pdf(out, stats)
    if args.archive:
        archive(out, args.archive, axle, previews)
    print(f"{out} · front axle CAD acceptance {stats['steering_coupon_cad_acceptance']} · build_ready=false")
    return int(tested is False or (args.require_clean_axle and not stats["steering_coupon_cad_acceptance"]))


if __name__ == "__main__":
    raise SystemExit(main())
