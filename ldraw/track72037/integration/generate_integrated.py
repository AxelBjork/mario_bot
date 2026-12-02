#!/usr/bin/env python3
"""Build a self-contained V4 integrated review without changing V3.1 files."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TRACK = HERE.parent
BASE = TRACK.parent/"rc72037"
BASELINE = ROOT/"models/72037-rc-v3.1"
VEHICLE = Path("models/72037-rc-v4-c")
sys.path[:0] = [str(HERE),str(TRACK),str(BASE)]

from commands import command_maps, lower_scrub_study
from fixtures import editable_sections
from geometry import Library
from model import IntegratedKart
from outputs import driving_envelopes, mass_and_physics, procurement
from package_revision import dependencies
from steering_validation import report
from validation import full_report


def store(out, name, data):
    (out/name).write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def pack(out, target, kart):
    names = ("72037-v4-track.mpd","72037-v4-assembly.pdf","README.md","engineering-review.md",
             "commissioning.md","commissioning-record.template.json","validation.json","steering-transfer.json",
             "steering-transfer.png","mass-properties.json","physics-config.json","driving-comparison.json",
             "driving-comparison.png","driving-envelopes.json","model-bom.csv","additional-parts.csv",
             "v31-upgrade-parts.csv","donor-reuse.csv","unused-donor.csv","electronics.csv",
             "inventory-ledger.json","bricklink-wanted.xml","steering-module/front-axle.mpd")
    allowed = [*(out/name for name in names), *out.glob("subassemblies/*.ldr"),
               *out.glob("steering-module/subassemblies/*.ldr"), *out.glob("renders/*.png")]
    entries = {VEHICLE/p.relative_to(out):p for p in allowed if p.is_file()}
    for folder in (BASE,TRACK,HERE):
        entries.update({p.relative_to(ROOT):p for p in folder.iterdir()
                        if p.is_file() and p.suffix in (".py",".md",".txt",".csv",".json")})
    project_files = [ROOT/name for name in ("Cargo.toml","Cargo.lock","rust-toolchain.toml",
                                             "examples/demo-course.json","examples/demo-pose.json",
                                             "web/sim.html","web/sim.css","web/sim.js")]
    for folder in (ROOT/"crates").iterdir():
        project_files.extend([folder/"Cargo.toml", *folder.glob("src/**/*.rs")])
        project_files.extend(folder.glob("build.rs"))
    project_files += [BASELINE/"additional-parts.csv"]
    entries.update({p.relative_to(ROOT):p for p in project_files if p.is_file()})
    parts = {p.part for p in kart.flat()+kart.axle.flat()}
    parts.update(p.part for p in kart.baseline.flat())
    parts |= {"11949.dat","92909.dat","11950.dat","23801.dat","32495c01.dat","60485.dat",
              "22169c01.dat","58124c01.dat","23816a.dat"}
    lib = kart.lib
    lib_files = dependencies(lib,parts)
    lib_files.extend(lib.root/name for name in ("LDConfig.ldr","CAreadme.txt","CAlicense.txt","CAlicense4.txt","Readme.txt")
                     if (lib.root/name).is_file())
    entries.update({Path("build/ldraw/library/ldraw")/p.relative_to(lib.root):p for p in lib_files})
    target.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(target,"w",compression=ZIP_DEFLATED) as z:
        prefix = "72037-v4-track-review"
        z.writestr(f"{prefix}/START-HERE.md",f"# 72037 V4 Track Edition\n\n[Read the integrated review]({VEHICLE}/README.md).\n")
        for path, file in sorted(entries.items()):
            info = ZipInfo(f"{prefix}/{path.as_posix()}",date_time=(2026,12,1,0,0,0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info,file.read_bytes())


def review_documents(out, validation, transfer, mass, buying, simulation):
    import shutil
    shutil.copyfile(HERE/"REVIEW.md",out/"README.md")
    shutil.copyfile(HERE/"COMMISSIONING.md",out/"commissioning.md")
    checks = "\n".join(f"- {key.replace('_',' ').capitalize()} — {'pass' if value else 'open'}"
                       for key,value in validation["checks"].items())
    commands = "\n".join(f"| {name} | {lo:.2f}° / {hi:+.2f}° |"
                         for name,(lo,hi) in (
                         ("Hard stops, motor",transfer["hard_stop_motor_deg"]),
                         ("Motor at ±30°",transfer["nominal_30deg_motor_endpoints"]),
                         ("Motor at guarded ±25°",transfer["operating_motor_deg"]),
                         ("Motor at commissioning ±15°",transfer["commissioning_motor_deg"])))
    gains = transfer["points"]
    limits = lambda name: (min(p[name] for p in gains),max(p[name] for p in gains))
    ranges = "\n".join(f"| {label} | {minimum:.3f}–{maximum:.3f} |"
                       for label,key in (("Equivalent gain","wheel_deg_per_motor_deg"),("Left wheel gain","left_deg_per_motor_deg"),
                                         ("Right wheel gain","right_deg_per_motor_deg"),("Equivalent ideal angular advantage","angular_mechanical_advantage"))
                       for minimum,maximum in [limits(key)])
    lead = validation["wiring"]["routes"][-1]
    track = ("\n".join(f"- {run['name'].replace('_',' ')} — {run['minimum_rear_midpoint_radius_m']:.3f} m "
                        f"minimum nominal radius, {run['track_following']['status']} course run, "
                        f"{run['track_following']['metrics']['completed_laps']:.2f} laps in "
                        f"{run['track_following']['elapsed_s']:.2f} s."
                       for run in simulation["runs"]) if simulation else "Dynamics comparison omitted in this run.")
    text=f"""# V4 integration review numbers

224 mm wheelbase, 184 mm front track and 208 mm rear track. Nominal minimum
static ground clearance is {validation['ground_clearance']['minimum_mm']:.2f} mm.
The figure deck is shifted 24 mm rearward and lowered 3.2 mm. The controller
drops 8 mm onto four mechanically pinned mounting stations. Continuous side
rails and transverse pinned joints connect the two rear cages to the front axle.

## Steering

| Position | Left / right motor angles |
|---|---|
{commands}

The CAD straight-ahead datum is {transfer['straight_ahead_motor_deg']:.2f}°. The
midpoint of the two stops is {transfer['mechanical_stop_midpoint_motor_deg']:.2f}°.
The guarded endpoints leave {transfer['operating_motor_reserve'][0]:.2f}° and
{transfer['operating_motor_reserve'][1]:.2f}° motor reserve. Commanding ±30°
would leave {transfer['nominal_30deg_motor_reserve'][0]:.2f}° and
{transfer['nominal_30deg_motor_reserve'][1]:.2f}°. The positive linkage
closes only up to {transfer['positive_linkage_closure_limit_motor_deg']:.2f}° on this assembly.
At ±30° equivalent the inner and outer wheels reach approximately 36.64° and
25.26°. The steering plot includes the complete command range and wheel-specific gains.

| CAD quantity | Range |
|---|---|
{ranges}

The 20 mm scrub stack remains. The 16 and 12 mm spacing probes generated
rim crossings. The 11949-family screen offered no offset benefit for this wheel.

## Lead routing and service

The rounded 88013 lead path is {lead['nominal_centerline_length_mm']:.1f} mm long
with {lead['minimum_nominal_centerline_bend_mm']:.0f} mm CAD centreline bends.
The LDraw cable shortcut is labelled 250 mm and leaves a nominal route margin
of {lead['length_margin_before_physical_fit_mm']:.1f} mm before flexible length,
moulded terminations and installed strain relief are confirmed. The report
captures both PF corridors and the PU route. Lift the seat and exhaust wings
to access the power button and USB-C connector.

## Mass estimates

The estimated completed assembly mass is **{mass['estimated_mass_kg']:.3f} kg**.
The CG estimate is **{mass['estimated_cg_height_mm']:.1f} mm** above ground
and the rear static fraction is **{100*mass['estimated_rear_static_fraction']:.1f}%**.
The estimated yaw inertia is {mass['estimated_inertia_kg_m2']['yaw']:.5f} kg·m².
The static lateral tip threshold from the support polygon is {mass['estimated_lateral_tip_threshold_g']:.2f} g.
The per-assembly masses, axle loads, lateral loads and the assumptions that
bound the estimate are in [mass-properties.json](mass-properties.json).

## Driving simulation

{track}

These runs share motor, surface, current and latency assumptions. Yaw inertia
and the rollover estimate are reporting quantities in the kinematic plant.
[Swept envelopes](driving-envelopes.json) include all modeled bodywork and
conservative plan-view figure envelopes. The reported guarded full-lock
rear-axle turning radius is {validation['swept_envelopes'][1]['fitted_radius_mm']:.0f} mm.
The outside swept diameter is {validation['swept_envelopes'][1]['outer_swept_diameter_mm']:.0f} mm.
The omitted parts of the Mario figure have no exact silhouette in these exports.

## Procurement reconciliation

- {buying['mechanical_lego_pieces']} additional mechanical pieces in {buying['bricklink_purchase_lines']} purchase lines.
- {buying['incremental_mechanical_quantity']} additional pieces if the V3.1 purchase list is already owned. Flexible V3.1 quantities were used only for flexible V4 requirements.
- {buying['donor_reused']} reserved or allocated donor pieces, including all 795 Mario pieces.
- Electronics are tracked separately.
- CSV, XML and model allocations reconcile. The wanted list is a review export and the procurement release remains provisional.

## Digital gate

{checks}

Structural connectivity is a geometric result. Rigidity, steering effort,
running temperature and cable restraint require physical tests.
"""
    (out/"engineering-review.md").write_text(text,encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library",type=Path,default=ROOT/"build/ldraw/library/ldraw")
    parser.add_argument("--output",type=Path,default=ROOT/"build"/VEHICLE.name)
    parser.add_argument("--zip",type=Path)
    parser.add_argument("--skip-simulation",action="store_true")
    parser.add_argument("--with-tests",action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    kart = IntegratedKart(Library(args.library))
    buying = procurement(kart,out,BASELINE/"additional-parts.csv")
    model_sections = {**kart.sections}
    for side in (-1,1):
        for part in ("pod","exhaust"):
            model_sections[f"{part}-{'left' if side<0 else 'right'}"] = [
                p for p in kart.sections["body-panels"] if part in p.name and
                f" {side}" in p.name and "pin" not in p.name]
    body_grouped = {p.name for name,parts in model_sections.items() if name not in kart.sections for p in parts}
    model_sections["body-panels"] = [p for p in kart.sections["body-panels"] if p.name not in body_grouped]
    editable_sections(out,model_sections,"72037-v4-track.mpd","V4 Track Edition integrated vehicle")
    bench = out/"steering-module"
    bench.mkdir(exist_ok=True)
    editable_sections(bench,kart.axle.sections,"front-axle.mpd","V4 standalone steering module")
    axle = report(kart.axle)
    commands = command_maps(kart.link,axle["hard_stop_motor_deg"],224.)
    commands["scrub_radius_study"] = lower_scrub_study(kart.lib,commands["nominal_30deg_motor_endpoints"])
    validation = full_report(kart,axle,commands)
    validation["inventory_reconciliation"] = buying
    validation["regression_tests_passed"] = None
    if args.with_tests:
        suites = (BASE,TRACK,HERE)
        calls = [[sys.executable,"-m","unittest","discover","-s",str(path)] for path in suites]
        calls.append(["cargo","test","--locked","-p","kart-sim"])
        for command in calls:
            subprocess.run(command,cwd=ROOT,check=True)
        validation["regression_tests_passed"] = True
    store(out,"validation.json",validation)
    store(out,"steering-transfer.json",commands)
    mass,physics = mass_and_physics(kart,validation,commands)
    store(out,"mass-properties.json",mass)
    store(out,"physics-config.json",physics)
    simulation = None
    if not args.skip_simulation:
        subprocess.run(["cargo","run","--locked","-q","-p","kart-sim","--","track-study",
                        str(out/"physics-config.json"),str(out/"driving-comparison.json")],cwd=ROOT,check=True)
        simulation = json.loads((out/"driving-comparison.json").read_text())
        store(out,"driving-envelopes.json",driving_envelopes(kart,simulation,commands["operating_motor_deg"],mass))
    from review import figures, guide, performance_plot
    figures(kart,out,validation["wiring"]["routes"],commands)
    if simulation:
        performance_plot(simulation,out)
    guide(out,commands)
    record = json.loads((BASE/"v31_commissioning_record.template.json").read_text())
    record["release"] = "72037 V4 Track Edition integrated PDR"
    record["steering"]["measured_motor_stop_angles_deg"] = None
    record["steering"]["measured_straight_ahead_motor_deg"] = None
    record["steering"]["measured_command_endpoint_motor_angles_deg"] = None
    record["low_speed_driving"]["with_full_exterior_status"] = "not_run"
    record["cables_and_service"]["immobilized_slack_and_no_cable_rub"] = None
    store(out,"commissioning-record.template.json",record)
    review_documents(out,validation,commands,mass,buying,simulation)
    if args.zip:
        pack(out,args.zip.resolve(),kart)
    print(f"{out}: CAD gate {validation['vehicle_cad_acceptance']}, {buying['mechanical_lego_pieces']} mechanical pieces")


if __name__=="__main__":
    main()
