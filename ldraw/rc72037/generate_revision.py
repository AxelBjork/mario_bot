#!/usr/bin/env python3
"""Generate both review configurations, with optional rendering and CAD gating."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil

import numpy as np

from export import export_boms, export_models
from generate import HERE, ROOT
from geometry import Library, Y, Z
from revision import RATIOS, TechnicKart
from revision_validation import report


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


def render_model(kart, output):
    from render import Renderer

    renderer = Renderer(kart.lib)
    target = output / "renders"
    renderer.overview(kart, target)
    renderer.save(kart.flat(), target / "underneath.png", Y, Z,
                  f"72037 {kart.ratio.label}  |  Underside orthographic")
    for area in ("drivetrain", "steering"):
        renderer.save(exploded(kart, area), target / f"exploded-{area}.png", (1, -1, 1),
                      -Y, f"72037 {kart.ratio.label}  |  Exploded {area}")
    for section in ("technic-chassis", "drive-right", "front-steering", "hub-and-seat"):
        renderer.save(kart.sections[section], target / f"{section}.png", (1, -1, 1), -Y,
                      f"72037 {kart.ratio.label}  |  {section.replace('-', ' ').title()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=ROOT / "models/72037-rc-v2")
    parser.add_argument("--ratio", choices=["all", *RATIOS], default="all")
    parser.add_argument("--steering-step", type=float, default=.5)
    parser.add_argument("--gear-step", type=float, default=6.)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--require-clean-cad", action="store_true")
    args = parser.parse_args()
    if args.steering_step <= 0 or args.gear_step <= 0:
        parser.error("sample steps must be positive")
    library = Library(args.library)
    args.output.mkdir(parents=True, exist_ok=True)
    for name in ("REVIEW.md", "CHANGELOG.md", "construction.html"):
        source = HERE / ("revision-" + name)
        shutil.copyfile(source, args.output / name)
    all_clean = True
    ratios = RATIOS if args.ratio == "all" else (args.ratio,)
    for ratio in ratios:
        print(f"{ratio}: validating and building review files", flush=True)
        output = args.output / ratio
        output.mkdir(parents=True, exist_ok=True)
        kart = TechnicKart(library, ratio)
        data = report(kart, args.steering_step, args.gear_step)
        data["bom"] = export_boms(kart, output)
        export_models(kart, output, source="revision.py", label=f"Technic revision {ratio}")
        (output / "validation.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        if not args.no_render:
            render_model(kart, output)
        all_clean &= data["cad_checks_passed"]
        print(f"{ratio}: CAD status {'clear' if data['cad_checks_passed'] else 'open'}; "
              f"build_ready=false. {output / 'validation.json'}", flush=True)
    return int(args.require_clean_cad and not all_clean)


if __name__ == "__main__":
    raise SystemExit(main())
