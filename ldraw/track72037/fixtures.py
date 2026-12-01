"""Export the standalone fixture without mixing it with vehicle procurement."""
from collections import Counter

from export import inputs, write_csv
from geometry import I, O, Placement
from v3_inventory import STOCK_WHEEL_IDS, catalog


def part_inventory(kart, out):
    original, mario = inputs()
    remaining = {row["element_id"]: int(row["qty"]) for row in original}
    for row in mario:
        remaining[row["element_id"]] -= int(row["qty"])
    quantities = Counter(p.part for p in kart.flat())
    rows = []
    for part, count in sorted(quantities.items()):
        bricklink, aliases = catalog(part)
        if part == "32056.dat":
            aliases = aliases | {"59605"}
        use = 0
        for row in original:
            element = row["element_id"]
            if row["lego_design"] in aliases or element in aliases:
                n = min(count-use, remaining[element])
                remaining[element] -= n
                use += n
                if use == count:
                    break
        if part in STOCK_WHEEL_IDS and use != count:
            raise ValueError(f"{part}: missing original front wheel stock")
        rows.append({"ldraw_part": part, "bricklink_id": "88013-1" if part == "22169.dat" else bricklink,
                     "description": kart.lib.path(part).read_text(encoding="utf-8-sig").splitlines()[0][2:],
                     "quantity": count, "fit_from_one_72037": use,
                     "provisional_additional_lego": 0 if part == "22169.dat" else count-use,
                     "separate_steering_motor": count if part == "22169.dat" else 0,
                     "colour_requirement": "retain original donor finish" if part in STOCK_WHEEL_IDS else "any"})
    write_csv(out / "front-axle-bom.csv", rows)
    return rows


def editable_sections(out, sections, file, title):
    assembly = [f"0 FILE {file.removesuffix('.mpd')}.ldr", f"0 {title}", "0 BFC CERTIFY CCW"]
    children = []
    folder = out / "subassemblies"
    folder.mkdir(exist_ok=True)
    for section, parts in sections.items():
        name = f"{section}.ldr"
        assembly.extend((Placement(section, name, 16, O, I).line(), "0 STEP"))
        lines = [f"0 {section}", "0 BFC CERTIFY CCW"]
        for p in parts:
            lines.extend((f"0 // {p.name}", p.line()))
        (folder / name).write_text("\n".join(lines)+"\n", encoding="utf-8")
        children.extend((f"0 FILE {name}", *lines, "0 NOFILE"))
    (out / file).write_text("\n".join([*assembly[:-1], "0 NOFILE", *children])+"\n", encoding="utf-8")


def layout_preview(path, parts):
    lines = ["0 FILE packaging.ldr", "0 V4 hardware packaging screen",
             "0 // Shell, chassis and mounts unresolved. Position study only.", "0 BFC CERTIFY CCW"]
    for p in parts:
        lines.extend((f"0 // {p.name}", p.line()))
    path.write_text("\n".join([*lines, "0 NOFILE"])+"\n", encoding="utf-8")
