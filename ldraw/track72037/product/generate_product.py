#!/usr/bin/env python3
"""Build the 72037 stock reconstruction and V4 product-integration review."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE=Path(__file__).resolve().parent
TRACK=HERE.parent
BASE=TRACK.parent/"rc72037"
ROOT=HERE.parents[2]
BASELINE=ROOT/"models/72037-rc-v3.1"
MILESTONE=ROOT/"ldraw/baselines/v4-c"
MODEL_ROOT=Path("models/72037-rc-v4-product")
sys.path[:0]=[str(HERE),str(TRACK),str(TRACK/"integration"),str(BASE)]

from fixtures import editable_sections
from model import IntegratedKart
from package_revision import dependencies
from product_dynamics import dynamics, save
from product_model import ProductKart
from product_outputs import export_donor_bom, footprint, procurement, vehicle_mass
from construction_pdf import booklet
from product_review import artwork
from product_steering import study
from product_validate import get_check, internal_figure_contacts, map_classes, release_sweep
from reference_model import DECORATIONS, REFERENCE, STOCK_SOURCE, StockLibrary, read_stock, reference_sections, seated_pose


def report(out, validation, mass, buying, alternatives, sim):
    failures=validation["mechanical_and_body_intersections"]
    open_internal=validation["reference_review"]["unresolved_required_digital_checks"]
    runs = sim["runs"]
    rows = "\n".join(f"| {r['name']} | {r['track_following']['status']} | "
                      f"{r['track_following']['metrics']['cross_track_rmse_m']*1000:.1f} | "
                      f"{r['track_following']['peak_current_a_per_motor']:.2f} | "
                      f"{r['track_following']['plant_near_full_lock_fraction']*100:.1f}% |" for r in runs)
    text=f"""# 72037 V4 Track Edition product review

Product candidate on the 224 mm wheelbase, 184 mm front track and 208 mm rear
track. The two independent rear drive cages and fixed 8T/24T transmissions use
the frozen Milestone C mechanical layout. [Geometry audit](validation.json)

## Original LEGO reference

The stock editable model reconciles **1,972 explicit pieces** to the official
inventory, including all **795 explicit Mario pieces**. Geometry comes from
the Craftmatic DBIX V3 conversion, individually reconciled to LEGO catalogue
elements and checked against the official manual. The converter omitted one
nose mould and had exploded wheel, lid and emblem placements. The stock
reference restores all twelve wheel and cap positions, a centred emblem, and
the real 7256 nose. The imported shell and articulation fit are still under
review. The model preserves exact printed identities in the placement BOM.

- Original display stand, chassis, steering wheel, side pods, hood, Mario
  body, head and hat are separate editable sections.
- The eye projection uses the official catalogue art registered to the 87079
  mould. The cap projection reuses the LDraw M emblem on the 6957 stock mould.
  Visual projection and shape-source limitations are explicit in the report.

[Stock MPD](stock/72037-stock.mpd) · [Inventory](stock/stock-inventory.csv) · [Source and attribution](../../ldraw/track72037/product/reference/SOURCES.md)

## Steering and styling decisions

Milestone C's Ackermann linkage remains the selected axle. The two alternate
hole positions and the inboard keyed-end candidate were checked with actual
axle pieces. The longer parallel tie is mechanically promising but has
parallel wheel angles and lacks stops for its new wheel-interference limits.
The short parallel linkage fouls the motor tower just above 26°. The inboard
keyed alternative reaches the limit of compatible axle-pin and tie seating.
Retain guarded **±25° equivalent** and commission at **±15°**. The guarded
rear-midpoint turning radius remains about **481 mm**. The selected stack
retains 20 mm scrub radius.

The donor hood concept retained the full sculpted donor section but introduced
{alternatives[0]['neutral_intersection_count']} neutral crossings in this compact
layout. It also placed the stock model's protruding nose under the new
column. The selected shell has a curved red bonnet, printed red M, white
belt line, enclosed blue pod bases, detachable twin exhausts and a
front-mounted steering motor fascia. Its geometry meets the old frame by stud
or pin location. The decorative steering wheel is carried by a keyed sleeve
at the front of the cockpit and sits near Mario's original hand positions.

[Styling comparison](exterior-decisions.json) · [Steering comparison](steering-study.json) · [CAD renders](renders/comparison.png)

## CAD fit and estimates

| Item | Result |
|---|---:|
| Tested steering poses | {validation['tested_steering_poses']} |
| Mechanical or body crossing pairs | {len(failures)} |
| Static and moving figure crossing pairs | {len(validation['figure_intersections_fixed'])+len(validation['figure_intersections_in_motion'])} |
| Mario base stud positions | {validation['figure_seat']['registered_studs']} |
| Nominal minimum clearance | {validation['ground_clearance']['minimum_mm']:.2f} mm |
| Estimated total mass | {mass['estimated_mass_kg']:.3f} kg |
| Estimated CG height | {mass['cg_height_mm']:.1f} mm |
| Estimated rear static load | {mass['rear_fraction']*100:.1f}% |
| Estimated yaw inertia | {mass['yaw_pitch_roll_kg_m2'][0]:.5f} kg·m² |
| Estimated lateral tip threshold | {mass['estimated_lateral_tip_threshold_g']:.2f} g |

The 795 figure bricks contribute individually to the estimate. The vehicle
mass and payload are model estimates. Connector approach is checked with the
figure and seat plates removed. Confirm lead lengths, bend radii, strain
relief, airflow, and retention on the physical prototype.

## Tight-track simulation

The half-metre curves use the same Rust motor, surface and latency assumptions
for each design. The results describe the bicycle plant and its controller.
The open-loop alternative requires no hardware acceptance.

| Model | Status | Tracking RMSE (mm) | Peak per-motor current (A) | Time near full steering |
|---|---|---:|---:|---:|
{rows}

[Mass properties](mass-properties.json) · [Driving results and swept boundaries](driving-comparison.json)

## Procurement and release gates

The editable product allocates {buying['additional_mechanical_pieces']} additional
mechanical pieces in {buying['purchase_lines']} candidate buying lines. Counts
exclude the four powered items. Upgrades beyond existing prototype buys are
{buying['version_deltas']['v3_1']} from V3.1 and {buying['version_deltas']['v4_c']}
from V4 Milestone C. Colours are fixed for visible product panels.
The wanted list is a review export and procurement remains provisional.

{''.join(f'- {item}{chr(10)}' for item in open_internal)}
- Physical assembly, steering calibration and driving evidence are pending.
- Digital release remains open and `build_ready=false`.

[Construction guide](72037-v4-product-assembly.pdf) · [Placement-level vehicle BOM](vehicle-inventory.csv) · [Commissioning](commissioning.md)
"""
    (out/"engineering-review.md").write_text(text,encoding="utf-8")


def pack(out,target,library,seeds):
    local_extensions={".py",".md",".txt",".csv",".json",".ldr",".dat"}
    members={MODEL_ROOT/p.relative_to(out):p for p in out.rglob("*")
             if p.is_file() and p.suffix in local_extensions|{".mpd",".pdf",".png",".xml"}}
    allowed_sources=(BASE,TRACK,TRACK/"integration",HERE)
    for folder in allowed_sources:
        members.update({p.relative_to(ROOT):p for p in folder.iterdir()
                        if p.is_file() and p.suffix in local_extensions})
    members.update({p.relative_to(ROOT):p for p in REFERENCE.rglob("*")
                    if p.is_file() and p.suffix in local_extensions})
    for folder,names in ((MILESTONE,("validation.json","steering-transfer.json","physics-config.json",
                                    "driving-envelopes.json","additional-parts.csv","commissioning-record.template.json")),
                         (BASELINE,("additional-parts.csv",))):
        for name in names:
            members[folder.relative_to(ROOT)/name]=folder/name
    for p in dependencies(library,seeds):
        if p.is_relative_to(library.root):
            members[Path("build/ldraw/library/ldraw")/p.relative_to(library.root)]=p
    for n in ("LDConfig.ldr","CAreadme.txt","CAlicense.txt","CAlicense4.txt"):
        if (p:=library.root/n).is_file():
            members[Path("build/ldraw/library/ldraw")/n]=p
    rust=[ROOT/n for n in ("Cargo.toml","Cargo.lock","rust-toolchain.toml",
                           "examples/demo-course.json","examples/demo-pose.json",
                           "web/sim.html","web/sim.js","web/sim.css","web/sim-camera.js",
                           "web/sim-camera-worker.js","web/frame-vision.js")]
    rust.extend(p for p in (ROOT/"crates").rglob("*") if p.is_file() and
                (p.name=="Cargo.toml" or p.suffix==".rs"))
    members.update({p.relative_to(ROOT):p for p in rust})
    target.parent.mkdir(parents=True,exist_ok=True)
    label="72037-v4-product-review"
    with ZipFile(target,"w",compression=ZIP_DEFLATED) as z:
        z.writestr(f"{label}/START-HERE.md",f"# 72037 Track Edition\n\n[Open the product review]({MODEL_ROOT}/README.md).\n")
        for path,file in sorted(members.items()):
            info=ZipInfo(f"{label}/{path.as_posix()}",date_time=(2026,12,1,0,0,0))
            info.compress_type=ZIP_DEFLATED
            z.writestr(info,file.read_bytes())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library",type=Path,default=ROOT/"build/ldraw/library/ldraw")
    parser.add_argument("--output",type=Path,default=ROOT/"build"/MODEL_ROOT.name)
    parser.add_argument("--zip",type=Path)
    parser.add_argument("--with-tests", action="store_true")
    args=parser.parse_args()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    library=StockLibrary(args.library)
    parts,records,mario=read_stock(library)
    stock,cap=seated_pose(parts,mario)
    original=reference_sections(stock,mario,cap)
    root=out/"stock"
    root.mkdir(exist_ok=True)
    editable_sections(root,original,"72037-stock.mpd","Official 72037 stock reference reconstruction")
    export_donor_bom(root/"stock-inventory.csv",stock,records,original)
    mario_dir=root/"mario"
    mario_dir.mkdir(exist_ok=True)
    editable_sections(mario_dir,{k:original[k] for k in ("mario-body","mario-head","mario-cap")},
                      "mario-795.mpd","Explicit 795-piece LEGO 72037 Mario")

    base,candidates=study(library)
    save(out/"steering-study.json",{"selected":base["name"],"baseline":base,
                                   "alternatives":[rec for _,_,rec in candidates]})
    for i,(_,axle,_) in enumerate(candidates,1):
        option=out/"steering"/f"alternative-{i}"
        option.mkdir(parents=True,exist_ok=True)
        editable_sections(option,axle.sections,"axle.mpd",f"V4 steering study alternative {i}")
    transfer=json.loads((MILESTONE/"steering-transfer.json").read_text())
    prior=json.loads((MILESTONE/"validation.json").read_text())
    wire=prior["wiring"]

    donor=ProductKart(library,stock,mario,cap,variant="donor")
    kart=ProductKart(library,stock,mario,cap,variant="sculpted")
    buying=procurement(kart,records,out,BASELINE/"additional-parts.csv",MILESTONE/"additional-parts.csv")
    vdir=out/"alternative-donor-hood"
    vdir.mkdir(exist_ok=True)
    editable_sections(vdir,donor.sections,"72037-donor-hood.mpd","V4 alternate donor hood packaging trial")
    choices=[]
    for vehicle in (donor,kart):
        roller,check,studs=get_check(vehicle)
        neutral=check.collision_pairs(0)
        choices.append({"variant":vehicle.variant,"neutral_intersection_count":len(neutral),
                        "neutral_intersections":neutral,"unregistered_attachments":dict(map_classes(roller,check)),
                        "vehicle_piece_count":len(vehicle.flat()),"selected":vehicle is kart})
    save(out/"exterior-decisions.json",choices)

    editable_sections(out,kart.sections,"72037-v4-product.mpd","V4 Track Edition product candidate")
    validation=release_sweep(kart,transfer,wire)
    validation["inventory"]=buying
    validation["stock_internal_contacts"]=internal_figure_contacts(kart)
    validation["mechanical_baseline"]={
        "wheelbase_mm":224,"front_track_mm":184,"rear_track_mm":208,"steering":"unchanged at guarded ±25 equivalent",
        "enforced_physical_gate":True,"drive_ratio":3,"chassis_source":"ldraw/track72037/integration/model.py",
        "milestone_c_validation_sha256":sha256((MILESTONE/"validation.json").read_bytes()).hexdigest(),
        "carried_forward_axle_paths":prior["axle_insertion_paths"],
        "carried_forward_gear_paths":prior["gear_and_crossmember_insertion_paths"]}
    validation["reference_review"]={
        "stock_explicit_placements":len(stock),"mario_explicit_placements":len(mario),
        "stock_source_sha256":sha256(STOCK_SOURCE.read_bytes()).hexdigest(),
        "complete_stock_inventory_reconciled":True,"exact_prints_registered":len(DECORATIONS),
        "missing_or_provisional_print_projections":sorted({v[0] for v in DECORATIONS.values()
                      if v[2].startswith("e6523") or v[2] not in ("7212p01.dat","63864pz5.dat")}),
        "unresolved_required_digital_checks":[
            "Confirm imported original internal figure contacts and fully closed cap seating against the official step 695.",
            "Finish and audit the native cap, ear, glove, hubcap and exhaust print registration. The placement BOM already preserves their actual identities.",
            "Confirm mechanical electrical lead restraint and any remaining service-path limitations on the candidate layout.",
        ]}
    validation["regression_tests_passed"]=None
    if args.with_tests:
        for folder in (BASE,TRACK,TRACK/"integration",HERE):
            subprocess.run([sys.executable,"-m","unittest","discover","-s",str(folder)],cwd=ROOT,check=True)
        subprocess.run(["cargo","test","--locked","-p","kart-sim"],cwd=ROOT,check=True)
        validation["regression_tests_passed"]=True
    save(out/"validation.json",validation)
    save(out/"steering-transfer.json",transfer)
    mass=vehicle_mass(kart)
    save(out/"mass-properties.json",mass)
    arc=transfer["operating_motor_deg"]
    profile=footprint(kart,[*arc,0.,*[(b*arc[0]+(1-b)*arc[1]) for b in (.2,.4,.6,.8)]])
    save(out/"footprint.json",profile)
    comparison=dynamics(kart,mass,profile,validation["ground_clearance"],out,MILESTONE,ROOT)
    artwork(kart,original,donor,out,transfer)
    with (out/"vehicle-inventory.csv").open(newline="",encoding="utf-8") as source:
        instruction_inventory=list(csv.DictReader(source))
    booklet(kart,out,instruction_inventory,wire,validation["figure_seat"]["registered_studs"])
    for source,name in (("REVIEW.md","README.md"),("COMMISSIONING.md","commissioning.md"),
                        ("optional-spares.csv","optional-spares.csv")):
        shutil.copyfile(HERE/source,out/name)
    physical=json.loads((MILESTONE/"commissioning-record.template.json").read_text())
    physical["release"]="72037 RC V4 product integration candidate"
    physical["bodywork"]={"status":"not_run","fairing_retained":None,"pods_secure":None,
                          "exhausts_retained":None,"loaded_figure_and_column_clear":None,"notes":None}
    save(out/"commissioning-record.template.json",physical)
    report(out,validation,mass,buying,choices,comparison)
    if args.zip:
        from v31 import PrototypeKart
        all_parts={p.part for p in [*stock.values(),*kart.flat(),*donor.flat(),*kart.axle.flat(),
                                   *IntegratedKart(library).flat(),*PrototypeKart(library).flat()]}
        all_parts|={p.part for _,a,_ in candidates for p in a.flat()}
        all_parts|={"22169c01.dat","58124c01.dat","23816a.dat"}
        pack(out,args.zip.resolve(),library,all_parts)
    print(f"{out}: product CAD gate {validation['digital_release_passed']}; BOM {buying['additional_mechanical_pieces']}")

if __name__=="__main__":
    main()
