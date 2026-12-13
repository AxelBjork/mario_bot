"""Audit and normalize the redistributable stock reconstruction in its own frame."""
from collections import Counter, defaultdict
from dataclasses import replace
from functools import lru_cache
import csv
import hashlib
import json
from pathlib import Path
import re

import numpy as np

from ldraw.cad.geometry import Library, Placement, X, Y, Z, axes, rotation

HERE = Path(__file__).resolve().parent
BASE = HERE / "data"
REFERENCE = BASE / "reference"
STOCK_SOURCE = REFERENCE / "72037-dbix.ldr"
STOCK_BASE_LINE = 405
NOSE_INDEX = 9999
STOCK_TO_KART = rotation(Y, 180)

# Explicit linkage and decoration audit for the 2025 donor moulds. Source
# indexes are one-based line numbers in the pinned DBIX export.
DECORATIONS = {
    778: ("6523148", "35394pr0006", "35394.dat"), 1973: ("6523148", "35394pr0006", "35394.dat"),
    801: ("6523149", "44375bpr0019", "44375b.dat"), 811: ("6523149", "44375bpr0019", "44375b.dat"),
    1464: ("6523147", "7212pr0001", "7212p01.dat"),
    1474: ("6523151", "93273pr0027", "93273.dat"), 1871: ("6523151", "93273pr0027", "93273.dat"),
    1712: ("6523150", "6957pr0002", "e6523150.dat"),
    1532: ("6523153", "87079pr9864", "e6523153.dat"), 1534: ("6523152", "87079pr9865", "e6523152.dat"),
    1857: ("6523154", "63864pr0058", "63864pz5.dat"),
    42: ("6523155", "5520pr0001", "5520.dat"), 76: ("6540217", "5520pr0002", "5520.dat"),
    874: ("6559604", "24593pr0014", "24593.dat"), 887: ("6559604", "24593pr0014", "24593.dat"),
}
BASE_MATERIALS = {29:31, 86:84, 87:80}
CROSS_PARTS = {"bl_5093.dat", "bl_5095.dat"}


class StockLibrary(Library):
    @lru_cache(maxsize=None)
    def path(self, part):
        part = part.lower().replace("\\", "/")
        for directory in ("parts", "p"):
            extra = REFERENCE / directory / part
            if extra.is_file():
                return extra
        return super().path(part)


def inventory(path):
    with path.open(newline="") as stream:
        return {r["element_id"]:{**r,"qty":int(r["qty"])} for r in csv.DictReader(stream)}


def closest_rotation(matrix):
    left, _, right = np.linalg.svd(matrix)
    rigid = left @ right
    if np.max(np.abs(matrix-rigid)) > .017 or np.linalg.det(rigid) < 0:
        raise ValueError(f"Unresolved source orientation {matrix.tolist()}")
    return rigid


def read_stock(library):
    audit = json.loads((REFERENCE/"placement-audit.json").read_text())
    payload = STOCK_SOURCE.read_bytes()
    if hashlib.sha256(payload).hexdigest() != audit["stock_source_sha256"]:
        raise ValueError("Stock source no longer matches the placement audit")
    raw = {}
    raw_types = {}
    for lineno,line in enumerate(payload.decode("utf-8-sig").splitlines(),1):
        if not line.startswith("1 "):
            continue
        _,color,*values,part = line.split()
        color = int(color)
        label = f"Original step source {lineno}"
        coord = np.asarray(values,float)
        p = coord[:3]
        r = (closest_rotation(coord[3:].reshape((3,3)))
             if lineno not in (801,811) else axes(X,Y,Z))
        raw_types[lineno] = (part,color)
        if part in CROSS_PARTS:
            # Recover the official mould frame from the source mesh. The two
            # mating axes match after the quarter-turn and 1 LDU correction.
            p = p+r@X
            r = r@rotation(Y,-90)
            part = part.removeprefix("bl_")
        if lineno in DECORATIONS:
            part = DECORATIONS[lineno][2]
        raw[lineno] = Placement(label,part,BASE_MATERIALS.get(color,color),p,r)
    jumper = raw[1607]
    raw[NOSE_INDEX] = Placement("Original step 641 centre nose", "7256.dat", 78,
                                jumper.p + 10*X - 8*Z, jumper.r)
    raw_types[NOSE_INDEX] = ("7256.dat",78)
    if raw[1608].part != "7211.dat" or jumper.part != "34103.dat":
        raise ValueError("Step 641 interface no longer matches source")
    raw[1608] = replace(raw[1608],p=jumper.p.copy())
    records = match_inventory(raw_types, audit)
    mario = set(audit["mario_lines"])
    for lineno,part in raw.items():
        library.path(part.part)
    return raw,records,mario


def match_inventory(raw_types, audit):
    stock = inventory(BASE/"stock-inventory.csv")
    figure = inventory(BASE/"stock-mario.csv")
    mario = set(audit["mario_lines"])
    used = Counter()
    groups = defaultdict(list)
    for index,(part,color) in raw_types.items():
        bare = part.removesuffix(".dat").removeprefix("bl_")
        key = re.sub(r"(\d+)[a-z]$",r"\1",bare)+f"/{color}"
        groups[key].append(index)
    placements = {}
    for key,indices in groups.items():
        options = audit["matches"][key]
        for idx in indices:
            if idx in DECORATIONS:
                eid = DECORATIONS[idx][0]
                if eid not in options:
                    raise ValueError(f"Unmatched decorated part {eid} in source line {idx}")
                placements[idx] = eid
                used[eid,idx in mario] += 1
        for is_mario in (True,False):
            wanted = []
            for eid in options:
                figure_n = figure.get(eid,{"qty":0})["qty"]
                count = figure_n if is_mario else stock[eid]["qty"]-figure_n
                wanted.extend([eid]*(count-used[eid,is_mario]))
            remaining = [i for i in indices if (i in mario)==is_mario and i not in placements]
            placements.update(zip(remaining,wanted,strict=True))
    explicit_figure = Counter(placements[i] for i in mario)
    if len(placements) != 1972 or Counter(placements.values()) != Counter({e:r["qty"] for e,r in stock.items()}):
        raise ValueError("Explicit placements do not reconcile to the complete stock inventory")
    if len(mario) != 795 or explicit_figure != Counter({e:r["qty"] for e,r in figure.items()}):
        raise ValueError("Explicit figure inventory does not reconcile")
    return {i:{**stock[e], "ldraw_source":raw_types[i][0],"mario":i in mario,
               "print_identity":DECORATIONS[i][1] if i in DECORATIONS else None}
            for i,e in placements.items()}


def is_stand(index, part, mario):
    return index not in mario and 1019 <= index <= 1126 and part.p[1] > -108
