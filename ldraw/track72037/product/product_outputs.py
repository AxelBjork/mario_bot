"""Reconcile explicit physical placements and derive mass from every CAD component."""
from collections import Counter, defaultdict
from dataclasses import replace
import csv
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from export import write_csv
from mass_screen import PRIOR_MASSES_G
from outputs import projected_hull
from reference_model import BASE, inventory, DECORATIONS
from product_model import MARIO_MODULES
from v3_inventory import PALETTE, ELECTRONICS, catalog, purchase_reason
from vehicle_layout import mesh_points, nominal_clearance

COLORS = {**PALETTE,2:("Dark Green",6),25:("Bright Orange",4),27:("Bright Yellowish Green",34),
          31:("Light Purple",154),57:("Transparent Bright Orange",18)}
BY_NAME = {name:(i,bricklink) for i,(name,bricklink) in COLORS.items() if i!=256}
VISIBLE = {"hood","left-pod","right-pod","rear-engine","cockpit","motor-fairing"}
WHEEL_REFS = {
    "left original yellow hubcap":778,"right original yellow hubcap":1973,
    "drive-left stock rear hubcap (plain CAD geometry)":801,
    "drive-right stock rear hubcap (plain CAD geometry)":811,
    "Donor M nose emblem":1464,
}
PRINT_BL = {"6523147":"7212pb001","6523148":"35394pb006","6523149":"44375bpb019",
            "6523150":"6957pb02","6523152":"87079pb1516R","6523153":"87079pb1516L",
            "6523154":"63864pb294","6523155":"5520pb003R","6540217":"5520pb003L"}


def export_donor_bom(path, stock, records, sections):
    membership = {p.name:section for section,parts in sections.items() for p in parts}
    items = Counter((r["element_id"], stock[i].part, membership[stock[i].name],r["lego_color"],
                     r["lego_design"],r["name"],r["print_identity"] or "") for i,r in records.items())
    write_csv(path,[{"element_id":e,"ldraw_part":p,"assembly":a,"colour":c,"design_id":d,
                     "description":s,"print_identity":print_id,"quantity":n}
                    for (e,p,a,c,d,s,print_id),n in sorted(items.items())])


def allocate(kart, records):
    stock = inventory(BASE/"stock-inventory.csv")
    remaining = Counter({eid:r["qty"] for eid,r in stock.items()})
    sources = {**kart.donor_sources,**WHEEL_REFS}
    seen = set()
    rows = []
    order = [(s,i,p) for s,parts in kart.sections.items() for i,p in enumerate(parts)]
    for section,index,p in sorted(order,key=lambda v:(v[2].name not in sources,v[0] not in VISIBLE)):
        is_display = section in VISIBLE and not any(k in p.name for k in ("jumper","backing","anchor pin","keyed sleeve"))
        is_display = is_display or "exhaust wing" in p.name.lower()
        number,alts = catalog(p.part)
        if p.part=="32056.dat":
            alts = alts|{"59605"}
        if p.part in ("4032a.dat","3069.dat"):
            alts = alts|{p.part[:-5]}
        source_line = sources.get(p.name)
        print_id = ""
        eid=""
        label = "BrickLink"
        if source_line is not None:
            if source_line in seen:
                raise ValueError(f"{p.name}: reused one source brick twice")
            seen.add(source_line)
            row=records[source_line]
            eid=row["element_id"]
            print_id=row["print_identity"] or ""
            number=PRINT_BL.get(eid,number)
            label="donor"
        elif p.part in ELECTRONICS:
            label="electronics"
        else:
            c=COLORS[p.color][0]
            options = sorted((r["lego_color"]!=c, -remaining[e],e) for e,r in stock.items()
                             if remaining[e] and (r["lego_design"] in alts or e in alts) and
                             r["lego_color"] in BY_NAME and (not is_display or r["lego_color"]==c))
            if options:
                eid=options[0][2]
                label="donor"
                actual=stock[eid]["lego_color"]
                if actual!=c:
                    p=replace(p,color=BY_NAME[actual][0])
                    kart.sections[section][index]=p
        if eid:
            if remaining[eid]<=0:
                raise ValueError(f"Double allocation of official element {eid}")
            remaining[eid]-=1
        color, color_id=COLORS[p.color]
        rows.append({"placement":p.name,"section":section,"ldraw_part":p.part,"bricklink_part":number,
                     "colour":color,"required_colour":str(color_id) if is_display else "any",
                     "element_id":eid,"source_line":source_line,"print_identity":print_id,"source":label,
                     "description":stock[eid]["name"] if eid else
                     kart.lib.path(p.part).read_text(encoding="utf-8-sig").splitlines()[0][2:]})
    if len(rows) != len(kart.flat()) or len({r["placement"] for r in rows})!=len(rows):
        raise ValueError("Placement-level accounting mismatch")
    used=Counter(r["element_id"] for r in rows if r["element_id"])
    if any(used[e]+remaining[e]!=r["qty"] for e,r in stock.items()):
        raise ValueError("Stock reconciliation failed")
    mario=[r for r in rows if r["section"] in MARIO_MODULES]
    if len(mario)!=795 or any(not r["element_id"] for r in mario):
        raise ValueError("Mario must reconcile to 795 individually placed donor bricks")
    return rows,stock,remaining


def incremental(extra, file):
    with file.open(newline="") as stream:
        original=Counter({(r["bricklink_part"],r["colour_requirement"]):int(r["quantity"])
                          for r in csv.DictReader(stream)})
    result=[]
    for r in sorted(extra,key=lambda row:row["colour_requirement"]=="any"):
        number,col=r["bricklink_part"],r["colour_requirement"]
        keys=sorted(k for k in original if k[0]==number and (col=="any" or col==k[1]))
        remaining=int(r["quantity"])
        for k in keys:
            reuse=min(remaining,original[k])
            original[k]-=reuse
            remaining-=reuse
        if remaining:
            result.append({**r,"quantity":remaining})
    return result


def procurement(kart, records, out, baseline, milestone):
    from export import write_csv
    import json

    rows,stock,remaining = allocate(kart,records)
    write_csv(out/"vehicle-inventory.csv",rows)
    remaining_rows=[{**r,"qty":remaining[e]} for e,r in stock.items() if remaining[e]]
    write_csv(out/"unused-donor.csv",remaining_rows)
    wanted = defaultdict(list)
    for r in rows:
        if r["source"]=="BrickLink":
            wanted[r["bricklink_part"],r["required_colour"]].append(r)
    extras = []
    xml = ET.Element("INVENTORY")
    for (number,color),positions in sorted(wanted.items()):
        part=positions[0]["ldraw_part"]
        sections=sorted({p["section"] for p in positions})
        extras.append({"ldraw_part":part,"bricklink_part":number,"colour_requirement":color,
                       "quantity":len(positions),"assembly":" / ".join(sections),
                       "description":positions[0]["description"],"reason":purchase_reason(part,sections[0])})
        item=ET.SubElement(xml,"ITEM")
        attrs={"ITEMTYPE":"P","ITEMID":number,"MINQTY":str(len(positions))}
        if color!="any":
            attrs["COLOR"]=color
        for key,value in attrs.items():
            ET.SubElement(item,key).text=value
    write_csv(out/"additional-parts.csv",extras)
    for file,target in ((baseline,"upgrade-from-v31.csv"),(milestone,"upgrade-from-v4-c.csv")):
        upgrades=incremental(extras,file)
        if upgrades:
            write_csv(out/target,upgrades)
        else:
            (out/target).write_text(",".join(extras[0])+"\n")
    ET.indent(xml,space="  ")
    ET.ElementTree(xml).write(out/"bricklink-wanted.xml",encoding="utf-8")
    electronics=Counter(r["ldraw_part"] for r in rows if r["source"]=="electronics")
    if len(electronics)!=3 or sum(electronics.values())!=4:
        raise ValueError("Electronics inventory mismatch")
    write_csv(out/"electronics.csv",[{"ldraw_part":p,"description":ELECTRONICS[p],"qty":n}
                                      for p,n in electronics.items()])
    wanted_rows=[(i.findtext("ITEMID"),i.findtext("COLOR","any"),int(i.findtext("MINQTY")))
                 for i in ET.parse(out/"bricklink-wanted.xml").getroot()]
    if wanted_rows!=[(name,col,len(v)) for (name,col),v in sorted(wanted.items())]:
        raise ValueError("Final wanted list disagrees with placement BOM")
    by_element=defaultdict(Counter)
    for row in rows:
        if row["element_id"]:
            by_element[row["element_id"]][row["section"]]+=1
    ledger={"stock": [{**r,"used":dict(by_element[e]),"unused":remaining[e]} for e,r in stock.items()],
            "reconciled":True,"provisional":True,"explicit_mario_pieces":795,
            "additional_mechanical_pieces":sum(len(r) for r in wanted.values()),
            "purchase_lines":len(wanted),
            "version_deltas":{"v3_1":sum(r["quantity"] for r in incremental(extras,baseline)),
                              "v4_c":sum(r["quantity"] for r in incremental(extras,milestone))}}
    (out/"allocation-ledger.json").write_text(json.dumps(ledger,indent=2)+"\n")
    return {k:v for k,v in ledger.items() if k!="stock"}


def vehicle_mass(kart):
    entries=[]
    for name,parts in kart.sections.items():
        for p in parts:
            low,high=kart.lib.bounds(p.part)
            dims=(high-low)*.0004
            pos=(p.p+p.r@((low+high)*.5))*.0004
            inferred=max(.16,dims.prod()*1e6*1.04*.26)
            mass=np.array(PRIOR_MASSES_G.get(p.part,(inferred,.55*inferred,1.6*inferred)))*.001
            entries.append((name,pos,dims,p.r,mass))
    def summarize(j):
        total=sum(v[4][j] for v in entries)
        return total,sum((p*m[j] for _,p,_,_,m in entries),np.zeros(3))/total
    mass,centre=summarize(0)
    front=(kart.front_wheel_z-centre[2]/.0004)*.0004
    rear=(centre[2]/.0004-kart.rear_z)*.0004
    f=rear/(front+rear)
    half=(.184*f+.208*(1-f))/2
    right=.5+centre[0]/(2*half)
    loads=mass*9.81*np.outer([f,1-f],[1-right,right])
    ground=(90*f+86.118*(1-f))*.0004
    height=ground-centre[1]
    inertia=np.zeros((3,3))
    for _,p,dims,r,m in entries:
        d=centre-p
        inertia+=m[0]*(r@np.diag(((dims@dims)-dims**2)/12)@r.T+(d@d)*np.eye(3)-np.outer(d,d))
    return {"method":"Part-by-part mass priors and 26% ABS envelope fill, box inertias and parallel-axis terms. Insulation and flexible leads use motor mass priors. Four static wheel loads assume equal normalized side deflection.",
            "measured":False,"explicit_parts":len(entries),"estimated_mass_kg":mass,
            "assembly_mass_kg":{s:sum(m[0] for n,_,_,_,m in entries if n==s) for s in kart.sections},
            "cg_x_down_y_forward_z_mm":(centre*1000).tolist(),"cg_height_mm":height*1000,
            "axle_loads_n_front_rear":loads.sum(1).tolist(),"wheel_loads_n_fl_fr_rl_rr":loads.ravel().tolist(),
            "rear_fraction":1-f,"left_fraction":1-right,"yaw_pitch_roll_kg_m2":inertia.diagonal()[[1,0,2]].tolist(),
            "estimated_lateral_tip_threshold_g":(half-abs(centre[0]))/height,
            "cg_to_front_m":front,"cg_to_rear_m":rear,
            "uncertainty":[{"assumptions":label,"mass_kg":summarize(i)[0],
                            "cg_mm":(summarize(i)[1]*1000).tolist()} for i,label in ((1,"all low"),(2,"all high"))]}


def footprint(kart,angles):
    hulls=[]
    for a in angles:
        cloud=mesh_points(kart.lib,kart.flat(a))[:,[2,0]]
        hulls.append(projected_hull((cloud-[kart.rear_z,0.])*.0004))
    hull=projected_hull(np.concatenate(hulls))
    return {"basis":"Exact current modeled LEGO and hardware meshes in the track plane. Convex union of sampled body and steering poses.",
            "polygon_forward_right_m":hull.tolist(),"width_m":float(np.ptp(hull[:,1])),
            "length_m":float(np.ptp(hull[:,0]))}
