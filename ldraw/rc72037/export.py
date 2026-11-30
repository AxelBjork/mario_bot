"""Export editable assemblies and inventory accounting for one donor set."""

from collections import Counter
import csv
from pathlib import Path
import xml.etree.ElementTree as ET

from geometry import I, O, Placement

HERE = Path(__file__).resolve().parent
LEGO_COLORS = {
    0: ("Black", 11), 1: ("Bright Blue", 7), 4: ("Bright Red", 5),
    14: ("Bright Yellow", 3), 15: ("White", 1), 71: ("Medium Stone Grey", 86),
    72: ("Dark Stone Grey", 85), 256: ("Black", 11), 321: ("Dark Azure", 153),
}
# Only modeled IDs that need a catalog alias. Colors in LDraw use their own numbers.
PART_NUMBERS = {
    "61332.dat": ("2780", {"61332", "2780"}),
    "42924.dat": ("6558", {"42924", "6558"}),
    "15038.dat": ("15038", {"15038", "51150"}),
    "56908.dat": ("56908", {"56908", "51488"}),
    "32123b.dat": ("4265c", {"32123", "42136"}),
    "3648b.dat": ("3648", {"3648", "24505"}),
    "6143.dat": ("3941", {"6143", "3941"}),
    "4032b.dat": ("4032", {"4032"}),
    "35394.dat": ("35394pb011", {"6523148"}),
    "44375b.dat": ("44375bpb28", {"6523149"}),
    "7212p01.dat": ("7212pb001", {"6523147"}),
    "22169.dat": ("bb0959c01", set()),
    "t1116c01.dat": ("", set()),
    "t1190c01.dat": ("", set()),
}
STOCK_BASE = "4211115"


def inputs():
    def read(file):
        with (HERE / file).open(newline="") as stream:
            return list(csv.DictReader(stream))

    return read("stock-inventory.csv"), read("stock-mario.csv")


def write_csv(destination, rows):
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def header(name, source="design.py"):
    return [f"0 {name}", "0 Author: Mario Bot project", "0 BFC CERTIFY CCW",
            f"0 // Generated from ldraw/rc72037/{source}. All positions are in LDraw units."]


def section_groups(section, parts):
    """Order CAD callouts. Preloading axles is clarified in the construction sequence."""
    stages = {
        "floor": ("underbrace", "floor", ""),
        "drive-left": ("tower", "floor anchor", "motor", "brace",
                       "input", "wheel axle", "gear", ""),
        "drive-right": ("tower", "floor anchor", "motor", "brace",
                        "input", "wheel axle", "gear", ""),
        "hub-and-seat": ("hub-side", "pin", "hub", "deck"),
        "steering-frame": ("anchor", "bottom front", "crossbeam column",
                           "top front", "stop", "motor", ""),
        "steering-linkage": ("knuckle", "kingpin", "spindle", "crank", "tie bar",
                             "stop pin", "motor", ""),
        "trim": ("sill", "bumper", "badge"),
        "stock-mario-interface": ("",),
    }
    pending = list(parts)
    revised = {
        "technic-chassis": ("rail", "crossmember", "joint", "pin"),
        "front-frame": ("crossbeam", "extension", "overlay", "support", "pin", ""),
        "front-steering": ("knuckle", "kingpin", "steering arm", "tie", "rack", "spindle", ""),
        "secondary-trim": ("",),
    }
    for token in revised.get(section, stages.get(section, ("",))):
        group = [part for part in pending if token in part.name]
        if group:
            yield group
            selected = {part.name for part in group}
            pending = [part for part in pending if part.name not in selected]
    if pending:
        yield pending


def export_models(kart, output, source="design.py", label=""):
    submodels = output / "subassemblies"
    submodels.mkdir(parents=True, exist_ok=True)
    top = ["0 FILE 72037-rc.ldr", *header(f"72037 Mario & Standard Kart RC chassis {label}".strip(), source),
           "0 // +Z forward, +Y down. CAD prototype. See validation.json.",
           "0 // Reuse the stock Mario assembly, including the bottom plate shown here.",
           "0 // Full stock Mario geometry and the flexible cables are outside this CAD model."]
    mpd = []
    for section, placements in kart.sections.items():
        name = section + ".ldr"
        top += [Placement(section, name, 16, O, I).line(), "0 STEP"]
        lines = header(f"72037 RC {section.replace('-', ' ')}", source)
        if section == "stock-mario-interface":
            lines.append("0 // This is the stock figure bottom plate at its installed pose. "
                         "Build or retain the rest as LEGO steps 419-700.")
        for group in section_groups(section, placements):
            for part in group:
                lines += [f"0 // {part.name}", part.line()]
            lines.append("0 STEP")
        lines = lines[:-1]
        (submodels / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        mpd += [f"0 FILE {name}", *lines, "0 NOFILE"]
    (output / "72037-rc.mpd").write_text("\n".join([*top[:-1], "0 NOFILE", *mpd]) + "\n",
                                       encoding="utf-8")


def export_boms(kart, output):
    stock, mario = inputs()
    stock_counts = {row["element_id"]: int(row["qty"]) for row in stock}
    reserved = {row["element_id"]: int(row["qty"]) for row in mario}

    if sum(stock_counts.values()) != 1972 or any(n > stock_counts[e] for e, n in reserved.items()):
        raise ValueError("Stock inventory or Mario reservation is inconsistent")
    remaining = {element: qty - reserved.get(element, 0) for element, qty in stock_counts.items()}
    full_bom = []
    additional = []
    for (part, color), qty in sorted(Counter((p.part, p.color)
                                             for section, placements in kart.sections.items()
                                             if section != "stock-mario-interface"
                                             for p in placements).items()):
        name = kart.lib.path(part).read_text(encoding="utf-8-sig", errors="replace").splitlines()[0][2:]
        lego_color, bricklink_color = LEGO_COLORS[color]
        bl_id, aliases = PART_NUMBERS.get(part, (part[:-4], {part[:-4]}))
        stock_matches = []
        for row in stock:
            element = row["element_id"]
            if row["lego_color"] != lego_color or (row["lego_design"] not in aliases and element not in aliases):
                continue
            if remaining[element]:
                stock_matches.append(element)
        reused = 0
        reuse_detail = []
        for element in stock_matches:
            consume = min(qty - reused, remaining[element])
            if consume:
                remaining[element] -= consume
                reused += consume
                reuse_detail.append(f"{element} x{consume}")
        base_row = {
            "subsystem": "RC chassis",
            "ldraw_part": part, "ldraw_color": color,
            "bricklink_part": bl_id, "bricklink_color": bricklink_color if bl_id else "",
            "lego_element_id": " + ".join(reuse_detail),
            "color": lego_color, "name": name, "quantity": qty,
            "from_72037": reused, "additional": qty - reused,
        }
        full_bom.append(base_row)
        if qty > reused:
            additional.append({**base_row, "purchase_source": "BrickLink" if bl_id else "BuWizz",
                               "quantity_to_buy": qty - reused})
    for row in mario:
        element = row["element_id"]
        full_bom.append({
            "subsystem": "Stock Mario interface" if element == STOCK_BASE else "Stock Mario assembly",
            "ldraw_part": "3032.dat" if element == STOCK_BASE else "",
            "ldraw_color": 72 if element == STOCK_BASE else "",
            "bricklink_part": "", "bricklink_color": "", "lego_element_id": element,
            "color": row["lego_color"], "name": row["name"], "quantity": reserved[element],
            "from_72037": reserved[element], "additional": 0,
        })
    write_csv(output / "model-bom.csv", full_bom)
    write_csv(output / "additional-parts.csv", additional)
    wanted = ET.Element("INVENTORY")
    for row in additional:
        if row["purchase_source"] != "BrickLink":
            continue
        item = ET.SubElement(wanted, "ITEM")
        for tag, value in (
            ("ITEMTYPE", "P"), ("ITEMID", row["bricklink_part"]),
            ("COLOR", row["bricklink_color"]), ("MINQTY", row["quantity_to_buy"]),
        ):
            ET.SubElement(item, tag).text = str(value)
    ET.indent(wanted, space="  ")
    ET.ElementTree(wanted).write(output / "bricklink-wanted.xml", encoding="utf-8", xml_declaration=True)
    return {
        "modeled_parts": len(kart.flat()),
        "stock_mario_parts": sum(reserved.values()),
        "stock_set_part_count": sum(stock_counts.values()),
        "total_model_parts": sum(r["quantity"] for r in full_bom),
        "additional_lego_parts": sum(r["quantity_to_buy"] for r in additional
                                     if r["purchase_source"] == "BrickLink"),
        "additional_buwizz_units": sum(r["quantity_to_buy"] for r in additional
                                       if r["purchase_source"] == "BuWizz"),
    }
