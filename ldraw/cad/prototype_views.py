"""Bench model fixture exports, assembly steps and drawings."""
from collections import Counter
from dataclasses import replace

import numpy as np

from ldraw.cad.export import write_csv
from ldraw.cad.geometry import X, Y, Z
from ldraw.cad.inventory import catalog

def exploded(kart, area):
    if area == "drivetrain":
        parts = kart.sections["drive-right"]
        displacements = (
            (("stock rear hubcap",), (190, 0, 0)),
            (("hubcap adapter",), (155, 0, 0)),
            (("cap thrust collar",), (125, 0, 0)),
            (("rim", "tyre"), (100, 0, 0)),
            (("outer collar",), (76, 0, 0)),
            (("outer bearing",), (57, -20, 0)),
            (("bearing rail 200",), (36, 0, 0)),
            (("wheel axle", "input axle"), (25, 0, -95)),
            (("pinion", "driven gear"), (14, -55, 0)),
            (("motor",), (-35, 0, 45)),
        )
    else:
        parts = kart.sections["front-frame"] + kart.sections["front-steering"]
        displacements = (
            (("Powered Up steering motor",), (0, -105, -30)),
            (("tie rod", "tie outer pin", "tie inner pin"), (0, -70, 0)),
            (("rack cross slide", "rack drive pinion", "rack drive axle"), (0, -45, 50)),
            (("front tyre", "front rim", "front hubcap", "stock front hubcap"), (0, 0, 92)),
            (("spindle",), (0, 0, 40)),
            (("short kingpin", "upper kingpin collar", "steering arm"), (0, -40, 0)),
            (("lower kingpin crossbeam",), (0, 50, 0)),
        )
    output = []
    for p in parts:
        offset = next((v for words, v in displacements if any(word in p.name for word in words)),
                      (0, 0, 0))
        output.append(replace(p, p=p.p + np.asarray(offset)))
    return output


def editable(parts, path, title):
    lines = [f"0 FILE {path.stem}.ldr", f"0 {title}", "0 BFC CERTIFY CCW"]
    for p in parts:
        lines.extend((f"0 // {p.name}", p.line()))
    lines.append("0 NOFILE")
    path.write_text("\n".join(lines)+"\n")


def fixtures(kart, output, label="Bench prototype"):
    out = output / "fixtures"
    out.mkdir(exist_ok=True)
    steer = [p for p in kart.sections["technic-chassis"] if p.name.startswith("longitudinal rail ")]
    steer += kart.sections["front-frame"] + kart.sections["front-steering"]
    rear = kart.sections["drive-right"]
    designs = [
        ("direct-steering", f"{label} stand-alone direct steering module", steer),
        ("rear-gearbox", f"{label} right 3:1 gearbox; mirror left from full model", rear),
    ]
    for name, title, parts in designs:
        editable(parts, out / f"{name}.mpd", title)
        rows = [{"ldraw_part": part, "bricklink_part": catalog(part)[0],
                 "quantity": count, "notes": "Optional fixture. Transfer vehicle parts when practical."}
                for part, count in sorted(Counter(p.part for p in parts).items())]
        write_csv(out / f"{name}-bom.csv", rows)
    return tuple(parts for _, _, parts in designs)


def render(kart, out, label="Bench prototype", *, show_nose_on_rolling_chassis=True):
    from ldraw.cad.render import Renderer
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
     "Fasten the hub with the four 3L docks. Fit the studded seat columns, the transverse plate and the deck, set two studs farther back than earlier chassis on the donor spacer plate. The detachable nose sits on three stud pins. Use the donor emblem and blue trim tiles."),
    ("Dry-fit and bench test the complete stock figure", "mario-lower-body",
     "Build the full figure from official LEGO steps 419–700. This view shows partial clearance reference geometry. Fit the base to the seat, check both shoes and hands against the motor and leads, and confirm the seat top lifts for charging and power access. Follow the bench commissioning checklist before powering the chassis."),
]
