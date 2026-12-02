#!/usr/bin/env python3
"""Regenerate the V4 product construction PDF from its saved CAD assembly."""
import argparse
import csv
from functools import lru_cache
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "ldraw/rc72037"))

from construction_pdf import booklet
from geometry import Library, Placement

MODEL = ROOT / "models/72037-rc-v4-product"
if not (MODEL / "72037-v4-product.mpd").is_file():
    MODEL = ROOT / "build/72037-rc-v4-product"


class InstructionLibrary(Library):
    """Use the committed donor mesh supplements before the installed library."""

    @lru_cache(maxsize=None)
    def path(self, part):
        part = part.lower().replace("\\", "/")
        for directory in ("parts", "p"):
            candidate = HERE / "reference" / directory / part
            if candidate.is_file():
                return candidate
        return super().path(part)


class Assembly:
    def __init__(self, library, sections):
        self.lib = library
        self.sections = sections
        motor_outputs = list(library.references(
            "t1190c01.dat", lambda part: part == "axlehole.dat"))
        selected = [feature for feature in motor_outputs
                    if feature[2] == ("991.dat", "axlehole.dat")]
        if len(selected) != 2:
            raise ValueError("Could not identify both BuWizz motor output sockets")
        self.drive_output = min(selected, key=lambda feature: feature[0][0])
        self.movable_service_parts = {
            piece.name for section in ("cockpit", "rear-engine")
            for piece in sections.get(section, ())
        } | {"removable 6x4 seat deck", "seat transverse studded plate",
             "left setback plate", "right setback plate"}

    def flat(self):
        return [piece for pieces in self.sections.values() for piece in pieces]


def read_assembly(path):
    sections = {}
    root_file = None
    section = None
    name = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("0 FILE "):
            file = line[7:].strip()
            if root_file is None:
                root_file = file
            section = None if file == root_file else Path(file).stem
            if section is not None:
                sections.setdefault(section, [])
        elif line.startswith("0 NOFILE"):
            section = None
        elif section is not None and line.startswith("0 // "):
            name = line[5:].strip()
        elif section is not None and line.startswith("1 "):
            fields = line.split()
            if len(fields) < 15 or not fields[-1].lower().endswith(".dat"):
                continue
            values = np.asarray(fields[2:14], dtype=float)
            sections[section].append(Placement(
                name or f"{section} placement {len(sections[section]) + 1}",
                fields[-1].lower(), int(fields[1]), values[:3], values[3:].reshape(3, 3)))
            name = None
    if not sections or not any(sections.values()):
        raise ValueError(f"No part placements found in {path}")
    return sections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=MODEL)
    parser.add_argument("--model", type=Path, default=MODEL / "72037-v4-product.mpd")
    parser.add_argument("--inventory", type=Path, default=MODEL / "vehicle-inventory.csv")
    parser.add_argument("--instructions", type=Path, default=MODEL / "instruction-inputs.json")
    args = parser.parse_args()

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    library = InstructionLibrary(args.library)
    kart = Assembly(library, read_assembly(args.model))
    with args.inventory.open(newline="", encoding="utf-8") as source:
        inventory = list(csv.DictReader(source))
    instructions = json.loads(args.instructions.read_text(encoding="utf-8"))
    booklet(kart, output, inventory, instructions["wiring"], instructions["seat_studs"])
    print(f"Wrote {output / '72037-v4-product-assembly.pdf'} and construction-steps.json")


if __name__ == "__main__":
    main()
