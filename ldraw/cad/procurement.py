"""Catalog-reviewed bench prototype purchasing exports and cross-file checks."""
from collections import Counter
import csv
import json
import xml.etree.ElementTree as ET

from ldraw.cad.export import write_csv
from ldraw.cad.inventory import ELECTRONICS, catalog

BRICKLINK = "https://www.bricklink.com/v2/catalog/catalogitem.page"
# These are the reviewed BrickLink entries, not a fallback from LDraw names.
REVIEWED = {
    "10928.dat": ("10928", "Dual-face reinforced 8T gear."),
    "15100.dat": ("15100", "Right-angle pin with friction ridges and a round pin hole."),
    "61332.dat": ("2780", "Short friction ridges, 2L. 61332 is a listed alternate number."),
    "3029.dat": ("3029", "One continuous 4 x 12 plate for the four seat columns."),
    "32073.dat": ("32073", "Plain 5L axle."),
    "32278.dat": ("32278", "Thick 15L liftarm."),
    "32523.dat": ("32523", "Thick 3L liftarm with round holes."),
    "32525.dat": ("32525", "Thick 11L liftarm. BrickLink lists 64290 as an alternate number."),
    "3648b.dat": ("3648", "24T with one axle hole. Use the single-hole straight spur gear."),
    "3706.dat": ("3706", "Plain 6L axle."),
    "3708.dat": ("3708", "Plain 12L axle."),
    "3713.dat": ("3713", "Full-width Technic bush. The CAD model uses the two-flange profile."),
    "39793.dat": ("39793", "Perpendicular 1 x 3 x 3 connector block."),
    "40490.dat": ("40490", "Thick 9L liftarm. BrickLink lists 64289 as an alternate number."),
    "41239.dat": ("41239", "Thick 13L liftarm."),
    "42003.dat": ("42003", "Perpendicular 3L connector with one axle bore and two pin bores."),
    "32123b.dat": ("4265c", "Smooth half bush. BrickLink lists 32123 and 42136 as alternate numbers."),
    "43857.dat": ("43857", "Thick 2L liftarm with two round bores."),
    "4519.dat": ("4519", "Plain 3L axle."),
    "60484.dat": ("60484", "Thick 3 x 3 T liftarm."),
    "42924.dat": ("6558", "Friction 3L pin. 42924 is a listed alternate number."),
    "6632.dat": ("6632", "Thin 3L liftarm with two keyed axle end holes."),
}
SUPPLIERS = {
    "t1116c01.dat": ("BuWizz 3.0 Pro", "https://buwizz.com/shop/"),
    "t1190c01.dat": ("BuWizz Motor", "https://buwizz.com/shop/2xbuwizz-motor/"),
    "22169.dat": ("88013-1", f"{BRICKLINK}?S=88013-1"),
}


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def release_purchasing(out):
    rows = read_csv(out / "additional-parts.csv")
    if {r["ldraw_part"] for r in rows} != set(REVIEWED):
        raise ValueError("Mechanical procurement contains a part outside the reviewed catalog")
    for row in rows:
        part, note = REVIEWED[row["ldraw_part"]]
        if part != row["bricklink_part"] or row["colour_requirement"] != "any":
            raise ValueError(f"{row['ldraw_part']}: catalog identity or colour requirement changed")
        row["catalog_entry"] = f"{BRICKLINK}?P={part}"
        row["variant_to_buy"] = note
    write_csv(out / "additional-parts.csv", rows)

    electronics = read_csv(out / "electronics.csv")
    for row in electronics:
        row["purchase_id"], row["supplier_catalog_entry"] = SUPPLIERS[row["ldraw_part"]]
    write_csv(out / "electronics.csv", electronics)

    spares = [
        ("61332.dat", 4, "Replace lost 2L friction pins during teardown."),
        ("42924.dat", 2, "Replace lost 3L friction pins during teardown."),
        ("32123b.dat", 2, "Replace loose or lost thrust collars."),
        ("10928.dat", 1, "Replace a worn pinion after bench testing."),
    ]
    write_csv(out / "optional-spares.csv",
              [{"ldraw_part": p, "bricklink_part": REVIEWED[p][0], "quantity": n,
                "colour_requirement": "any", "reason": note} for p, n, note in spares])


def reconcile_procurement(out, allocated):
    """Reject model, ledger, CSV and XML disagreements before publishing."""
    model = Counter(line.split()[-1] for line in (out / "72037-rc.mpd").read_text().splitlines()
                    if line.startswith("1 ") and line.endswith(".dat"))
    placements = Counter(r["ldraw_part"] for r in allocated.rows)
    if placements != model:
        raise ValueError("Exported MPD and donor allocation disagree")

    ledger = json.loads((out / "inventory-ledger.json").read_text(encoding="utf-8"))
    if ledger["assembly_allocations"] != allocated.rows or ledger["summary"] != allocated.metrics():
        raise ValueError("Exported allocation ledger disagrees with the released model")
    inventory = {r["element_id"]: r for r in ledger["complete_donor"]}
    if len(ledger["complete_donor"]) != len(allocated.stock) or set(inventory) != set(allocated.stock):
        raise ValueError("Exported donor inventory has missing or duplicate element IDs")
    for element, row in inventory.items():
        used = {b: parts[element] for b, parts in allocated.used.items() if b != "mario" and parts[element]}
        if (row["qty"] != int(allocated.stock[element]["qty"]) or
                row["mario_reserved"] != allocated.reserved.get(element, 0) or
                row["mario_geometry"] != allocated.used["mario"][element] or
                row["unused"] != allocated.remaining[element] or row["vehicle_uses"] != used):
            raise ValueError(f"{element}: exported donor counts disagree with allocated stock")

    full = read_csv(out / "model-bom.csv")
    full_placements = Counter()
    for row in full:
        if row["ldraw_part"]:
            full_placements[row["ldraw_part"]] += int(row["quantity"])
    if full_placements != model or sum(int(r["quantity"]) for r in full if r["assembly"] == "mario") != 795:
        raise ValueError("Full BOM disagrees with MPD or retained Mario inventory")

    additional = read_csv(out / "additional-parts.csv")
    ordered = Counter((r["ldraw_part"], r["bricklink_part"], r["colour_requirement"])
                      for r in additional)
    if set(ordered.values()) != {1}:
        raise ValueError("Duplicate mechanical purchase lines")
    expected = Counter((r["ldraw_part"], catalog(r["ldraw_part"])[0], "any")
                       for r in allocated.rows if r["source"] == "BrickLink")
    purchases = Counter({(r["ldraw_part"], r["bricklink_part"], r["colour_requirement"]):
                         int(r["quantity"]) for r in additional})
    if purchases != expected:
        raise ValueError("Mechanical BOM disagrees with the model's additional placements")

    items = ET.parse(out / "bricklink-wanted.xml").getroot()
    wanted = [(r.findtext("ITEMID"), int(r.findtext("MINQTY"))) for r in items]
    if (items.tag != "INVENTORY" or len(wanted) != len(additional)
            or any(r.findtext("COLOR") is not None or r.findtext("ITEMTYPE") != "P" for r in items)
            or dict(wanted) != {r["bricklink_part"]: int(r["quantity"]) for r in additional}):
        raise ValueError("BrickLink XML disagrees with the all-colour mechanical BOM")

    electronics_rows = read_csv(out / "electronics.csv")
    electronics = {r["ldraw_part"]: int(r["quantity"]) for r in electronics_rows}
    if (len(electronics_rows) != len(ELECTRONICS) or electronics !=
            {p: model[p] for p in ELECTRONICS}):
        raise ValueError("The electronics list must match the model and count 88013 only once")
    return True
