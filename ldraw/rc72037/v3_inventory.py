"""One-donor allocation and procurement exports for the active V3 model."""
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import csv
import json
import xml.etree.ElementTree as ET

from export import HERE, LEGO_COLORS, PART_NUMBERS, inputs, write_csv

PALETTE = {**LEGO_COLORS, 15: ("White", 1), 19: ("Brick Yellow", 2),
           70: ("Reddish Brown", 88), 80: ("Silver Metallic", 95),
           84: ("Medium Nougat", 150), 78: ("Light Nougat", 90)}
ALIASES = {
    "40490.dat": ("40490", {"40490", "64289"}),
    "32525.dat": ("32525", {"32525", "64290"}),
    "32123b.dat": ("4265c", {"32123", "42136"}),
}
ELECTRONICS = {"t1116c01.dat": "BuWizz 3.0 Pro", "t1190c01.dat": "BuWizz Motor",
               "22169.dat": "LEGO Technic Large Motor 88013"}
STOCK_WHEEL_IDS = {"15038.dat", "44771.dat", "56908.dat", "41897.dat", "35394.dat", "44375b.dat"}


def catalog(part):
    return ALIASES.get(part, PART_NUMBERS.get(part, (part.removesuffix(".dat"),
                                                     {part.removesuffix(".dat")})))


def group(section, part):
    if section in ("stock-mario-interface", "mario-lower-body"):
        return "mario"
    if part.part in STOCK_WHEEL_IDS:
        return "stock_wheels"
    if section.startswith("drive-"):
        return "rear_drivetrain"
    if section == "retained-bodywork":
        return "retained_bodywork"
    if section in ("front-frame", "front-steering", "hub-and-seat"):
        return "steering_electronics_and_seat"
    return "chassis"


def purchase_reason(part, bucket):
    if part in ELECTRONICS:
        return "Required powered hardware. The donor set has no electronics."
    if part in ("10928.dat", "3648b.dat"):
        return "Donor has no compatible spur pair at the required 16 mm centre distance."
    if part in ("41239.dat", "32278.dat", "60484.dat", "39793.dat"):
        return "Rigid bored structure on the load path. Tested substitutions must preserve its bearing or pin grid."
    if part in ("3706.dat", "3708.dat", "32073.dat", "4519.dat"):
        return "Shaft or pivot length must retain all supported and keyed intervals. Donor lengths cannot fill this seat."
    if part in ("15100.dat", "6632.dat", "42003.dat"):
        return "Required keyed or perpendicular joint geometry. Donor lacks the matching connection feature."
    return f"Remaining donor inventory cannot fill this validated {bucket.replace('_', ' ')} position."


class Allocation:
    def __init__(self, kart, *, recolor=True):
        self.kart = kart
        base, mario = inputs()
        self.stock = {row["element_id"]: row for row in base}
        self.reserved = {row["element_id"]: int(row["qty"]) for row in mario}
        if len(self.stock) != len(base) or len(self.reserved) != len(mario):
            raise ValueError("Duplicate element ID in donor or reserved figure inventory")
        if sum(int(r["qty"]) for r in base) != 1972 or sum(self.reserved.values()) != 795:
            raise ValueError("The source inventories must contain 1972 donor pieces and 795 Mario pieces")
        self.used = defaultdict(Counter)
        self.rows = []
        self.remaining = {e: int(r["qty"]) - self.reserved.get(e, 0) for e, r in self.stock.items()}
        self.figure_remaining = self.reserved.copy()
        self.palette = {name: code for code, (name, _) in PALETTE.items() if code != 256}
        self.allocate(recolor)
        self.validate()

    def candidates(self, part, budget, recolor):
        available = []
        _, aliases = catalog(part.part)
        desired = PALETTE[part.color][0]
        for element, data in self.stock.items():
            color = data["lego_color"]
            if budget.get(element, 0) <= 0 or color not in self.palette:
                continue
            if (data["lego_design"] in aliases or element in aliases) and (recolor or color == desired):
                available.append((color != desired, -budget[element], element))
        return sorted(available)

    def allocate(self, recolor):
        # Reserve the visible donor parts before assigning flexible internal colors.
        ordered = sorted(((group(section, p), section, index, p)
                          for section, parts in self.kart.sections.items()
                          for index, p in enumerate(parts)),
                         key=lambda item: (item[0] not in ("mario", "stock_wheels", "retained_bodywork"),
                                           item[0] != "chassis", item[1], item[2]))
        for bucket, section, index, part in ordered:
            locked = bucket in ("mario", "stock_wheels", "retained_bodywork")
            budget = self.figure_remaining if bucket == "mario" else self.remaining
            options = self.candidates(part, budget, recolor and not locked)
            element = options[0][-1] if options else ""
            if locked and not element:
                raise ValueError(f"{part.name}: missing {bucket} donor element")
            if element:
                budget[element] -= 1
                self.used[bucket][element] += 1
                color = self.stock[element]["lego_color"]
                if color != PALETTE[part.color][0]:
                    part = replace(part, color=self.palette[color])
                    self.kart.sections[section][index] = part
            self.rows.append({"placement": part.name, "ldraw_part": part.part,
                              "section": section, "allocation": bucket, "colour": PALETTE[part.color][0],
                              "element_id": element, "source": "donor" if element else (
                                  "electronics" if part.part in ELECTRONICS else "BrickLink"),
                              "cost_colour_id": None if not locked else PALETTE[part.color][1]})

    def validate(self):
        if set(self.reserved) - set(self.stock):
            raise ValueError("Mario reservation includes an unknown element")
        if any(n < 0 for n in self.remaining.values()) or any(n < 0 for n in self.figure_remaining.values()):
            raise ValueError("Donor allocation is overdrawn")
        for element, row in self.stock.items():
            categories = sum(self.used[b][element] for b in self.used if b != "mario")
            if categories + self.reserved.get(element, 0) + self.remaining[element] != int(row["qty"]):
                raise ValueError(f"Double allocation of donor element {element}")
        if len(self.rows) != len(self.kart.flat()):
            raise ValueError("Unaccounted model placements")
        if len(set(r["placement"] for r in self.rows)) != len(self.rows):
            raise ValueError("Duplicated placement")

    def wanted(self):
        lines = defaultdict(list)
        for row in self.rows:
            if row["source"] == "BrickLink":
                lines[catalog(row["ldraw_part"])[0], row["cost_colour_id"]].append(row)
        return lines

    def metrics(self):
        counts = {bucket: sum(n.values()) for bucket, n in self.used.items() if bucket != "mario"}
        counts["mario"] = sum(self.reserved.values())
        leftover = sum(self.remaining.values())
        wanted = self.wanted()
        return {"donor_reused": 1972 - leftover, "donor_utilization_percent": (1972 - leftover) / 19.72,
                "donor_by_assembly": counts, "donor_remaining": leftover,
                "additional_lego_pieces": sum(map(len, wanted.values())) +
                sum(r["ldraw_part"] == "22169.dat" for r in self.rows),
                "mechanical_lego_pieces": sum(map(len, wanted.values())),
                "distinct_additional_part_ids": len(set(p for p, _ in wanted)),
                "bricklink_purchase_lines": len(wanted),
                "electronics_units": sum(r["source"] == "electronics" for r in self.rows)}

    def export(self, out):
        self.validate()
        ledger = {"donor_set": "72037-1", "spares_guaranteed": False, "complete_donor": [],
                  "assembly_allocations": self.rows, "summary": self.metrics()}
        for element, row in self.stock.items():
            ledger["complete_donor"].append({**row, "qty": int(row["qty"]),
                                              "mario_reserved": self.reserved.get(element, 0),
                                              "mario_geometry": self.used["mario"][element],
                                              "vehicle_uses": {b: counter[element] for b, counter in self.used.items()
                                                               if b != "mario" and counter[element]},
                                              "unused": self.remaining[element]})
        (out / "inventory-ledger.json").write_text(json.dumps(ledger, indent=2) + "\n")
        grouped = Counter((r["ldraw_part"], r["colour"], r["allocation"], r["source"], r["element_id"])
                          for r in self.rows)
        full = [{"ldraw_part": p, "colour": c, "assembly": a, "source": s, "element_id": e, "quantity": n,
                 "description": self.stock[e]["name"] if e else
                 self.kart.lib.path(p).read_text(encoding="utf-8-sig").splitlines()[0][2:]}
                for (p, c, a, s, e), n in sorted(grouped.items())]
        full.extend({"ldraw_part": "", "colour": self.stock[e]["lego_color"], "assembly": "mario",
                     "source": "donor retained subassembly", "element_id": e, "quantity": n,
                     "description": self.stock[e]["name"]}
                    for e, n in self.figure_remaining.items() if n)
        write_csv(out / "model-bom.csv", full)
        write_csv(out / "donor-reuse.csv", [r for r in full if r["source"].startswith("donor")])
        write_csv(out / "unused-donor.csv", [{**r, "qty": self.remaining[e]}
                                            for e, r in self.stock.items() if self.remaining[e]])
        wanted = ET.Element("INVENTORY")
        extra = []
        for (bl, color), rows in sorted(self.wanted().items(),
                                        key=lambda entry: (entry[0][0], entry[0][1] or 0)):
            part = rows[0]["ldraw_part"]
            buckets = sorted({r["allocation"] for r in rows})
            name = self.kart.lib.path(part).read_text(encoding="utf-8-sig").splitlines()[0][2:]
            extra.append({"ldraw_part": part, "bricklink_part": bl, "description": name,
                          "quantity": len(rows), "colour_requirement": "any" if color is None else color,
                          "assembly": "; ".join(buckets),
                          "reason": " ".join(dict.fromkeys(purchase_reason(part, b) for b in buckets))})
            item = ET.SubElement(wanted, "ITEM")
            for tag, value in (("ITEMTYPE", "P"), ("ITEMID", bl), ("MINQTY", len(rows))):
                ET.SubElement(item, tag).text = str(value)
            if color is not None:
                ET.SubElement(item, "COLOR").text = str(color)
        write_csv(out / "additional-parts.csv", extra)
        ET.indent(wanted, space="  ")
        ET.ElementTree(wanted).write(out / "bricklink-wanted.xml", encoding="utf-8")
        write_csv(out / "electronics.csv", [{"ldraw_part": p, "description": label, "quantity": n,
                                             "source": "BuWizz" if p.startswith("t") else "LEGO / BrickLink",
                                             "reason": purchase_reason(p, "electronics")}
                                            for p, label in ELECTRONICS.items()
                                            if (n := sum(r["ldraw_part"] == p for r in self.rows))])
        if sum(r["quantity"] for r in full) != len(self.rows) + sum(self.figure_remaining.values()):
            raise ValueError("Full BOM disagrees with model plus retained figure")
        return ledger["summary"]


def baseline_metrics(path, kart=None):
    with Path(path).open(newline="") as stream:
        purchases = list(csv.DictReader(stream))
    model = Path(path).with_name("model-bom.csv")
    with model.open(newline="") as stream:
        full = list(csv.DictReader(stream))
    reused = sum(int(r["from_72037"]) for r in full)
    lego = [r for r in purchases if r["purchase_source"] == "BrickLink"]
    result = {"donor_reused": reused, "donor_utilization_percent": reused / 19.72,
              "additional_lego_pieces": sum(int(r["quantity_to_buy"]) for r in lego),
              "distinct_additional_part_ids": len(set(r["bricklink_part"] for r in lego)),
              "bricklink_purchase_lines": len(lego)}
    if kart is not None:
        remaining = Counter({(r["ldraw_part"], int(r["ldraw_color"])): int(r["from_72037"])
                             for r in full if r["subsystem"] == "RC chassis"})
        groups = Counter(mario=795)
        for section, parts in kart.sections.items():
            for p in parts:
                category = group(section, p)
                key = (p.part, p.color)
                if category != "mario" and remaining[key] > 0:
                    remaining[key] -= 1
                    groups[category] += 1
        if sum(groups.values()) != reused or any(remaining.values()):
            raise ValueError("Archived V2 stock counts do not reconcile with its model")
        result["donor_by_assembly"] = dict(groups)
        result["assembly_allocation_method"] = "Assign archived donor counts in V2 section order."
    return result
