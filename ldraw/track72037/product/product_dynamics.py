"""Run three versions on the same tight stadium in the unchanged Rust plant."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess

import numpy as np

from outputs import driving_envelopes, projected_hull


def save(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def dynamics(kart, mass, footprint, clearance, out, baseline, root):
    c = json.loads((baseline/"physics-config.json").read_text())
    config = deepcopy(c)
    config["vehicle"].update(
        mass_kg=mass["estimated_mass_kg"],cg_height_m=mass["cg_height_mm"]*.001,
        cg_to_front_m=mass["cg_to_front_m"],cg_to_rear_m=mass["cg_to_rear_m"],
        ground_clearance_m=clearance["minimum_mm"]*.001)
    save(out/"physics-config.json",config)

    course = json.loads((root/"examples/demo-course.json").read_text())
    # Half-metre hairpins are within the guarded V4 bicycle radius by 11 mm.
    # No extra tracking gain or friction is allotted to either build.
    radius=.492
    centers=[-.60,.60]
    path=[[0,-radius],[.30,-radius]]
    for x,start in zip(centers[::-1],(-90,90)):
        for t in np.radians(np.arange(start,start+180+9,9)):
            path.append([x+radius*np.cos(t),radius*np.sin(t)])
        if x>0:
            path.extend([[.30,radius],[0,radius],[-.30,radius]])
    path.extend([[-.30,-radius]])
    course["path"]=np.round(path,8).tolist()
    course["lane_width"]=.54
    course["rig"]["speed"]=.40
    save(out/"tight-course.json",course)
    save(out/"tight-course-start.json",{"at_ms":0,"pose":{"x":0,"y":-radius,"yaw":0}})
    base_args = ["cargo","run","--locked","-q","-p","kart-sim","--","track-study"]
    result = {}
    for model,file in (("milestone_c",baseline/"physics-config.json"),("product",out/"physics-config.json")):
        dest=out/f"{model}-course.json"
        subprocess.run(base_args+[str(file),str(dest),str(out/"tight-course.json"),
                                  str(out/"tight-course-start.json")],cwd=root,check=True)
        result[model]=json.loads(dest.read_text())
    runs=[result["milestone_c"]["runs"][0],result["milestone_c"]["runs"][1],*result["product"]["runs"][1:]]
    for run,name in zip(runs,("V3.1 shared","V4 C shared","V4 product shared","V4 product open loop")):
        run["name"]=name
    c_envelopes=json.loads((baseline/"driving-envelopes.json").read_text())
    hulls=c_envelopes["local_outline_rear_midpoint_forward_and_right_m"]
    for run, outline in zip(runs,[hulls["v3_1"],hulls["v4"],*[footprint["polygon_forward_right_m"]]*2]):
        hull=np.asarray(outline)
        points = []
        for row in run["track_following"]["trace"]:
            c,s=np.cos(row["yaw_rad"]),np.sin(row["yaw_rad"])
            points.extend(hull@np.array(((c,s),(-s,c)))+[row["x"],row["y"]])
        run["track_following"]["convex_swept_boundary_m"]=projected_hull(points).tolist()
    summary={"kind":"simulation","measured":False,"course_centreline_hairpin_radius_m":radius,
             "model":"Identical independent motor/current, shared surface, latency and control assumptions. Bicycle plant. Electronic differential is optional open-loop PWM.",
             "runs":runs}
    save(out/"driving-comparison.json",summary)
    return summary
