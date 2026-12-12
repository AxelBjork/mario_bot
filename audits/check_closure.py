"""Read-only checks for the five accepted adjustments and the open bumper sequence."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

AUDIT = Path(__file__).resolve().parent / "frozen-742fa87"
sys.path.insert(0, str(AUDIT))
import fit
from parts import K, O, X, Y, Z, byline, kart, labels, read, sline, stand

BASE = "742fa872515e0b08512ece8d12022ca99864909d"
grid = lru_cache(None)(fit.vox)


def compare(file, parts, groups):
    with tempfile.TemporaryDirectory() as directory:
        original = Path(directory) / "old.mpd"
        original.write_bytes(subprocess.check_output(["git", "show", f"{BASE}:models/kart/{file}"]))
        baseline = read(original)
    deltas = {key: delta for group, delta in groups for key in group}
    assert set(deltas) <= parts.keys()
    for old, new in zip(baseline, parts.values(), strict=True):
        assert old.line == new.line and old.move(deltas.get(old.line, O)).key == new.key, old
    # fit.pairs() also applies proposed deltas. Sample the already moved parts just once.
    candidates = 0
    for key in deltas:
        a = parts[key]
        for b in kart + stand:
            extent = np.minimum(a.box[1], b.box[1]) - np.maximum(a.box[0], b.box[0])
            if a != b and min(extent) > .05:
                candidates += 1
                assert not fit.overlap(grid(a), grid(b)), (a, b)
    print(file, len(parts), "placements,", len(deltas), "moved,", candidates, "neighbour checks clear")


def seating():
    compare("72037-kart.mpd", byline, [(range(923, 928), 10*X), (range(1056, 1061), -10*X),
                                       (range(1113, 1117), -10*Z), ([1153], -10*Z)])
    compare("stand/72037-kart-stand.mpd", sline, [([114, 115], 10*X)])
    for i, j in fit.tests[:8]:
        parts = sline if i == 90 else byline
        assert not fit.overlap(grid(parts[i]), grid(parts[j])), (i, j)
    previous = (AUDIT / "results.txt").read_text().split("========== studs.py ==========\n")[1]
    current = subprocess.check_output([sys.executable, str(AUDIT / "studs.py")], text=True)
    old, new = Counter(previous.splitlines()), Counter(current.splitlines())
    assert not new - old and sum((old - new).values()) == 29
    print("Eight seats clear, 29 stud conflicts removed, no new flags")


def bumper():
    assert Counter(p.key for p in read(K / "72037-kart-instructions.mpd")) == Counter(p.key for p in kart)
    names = labels()
    placed = {names[p.key]: p for p in kart}
    steps = json.loads((K / "construction-steps.json").read_text())["steps"]
    built = {placed[n] for step in steps[:151] for n in step["placements"]}
    trim = 20*X - 12*Y
    # Start with open shell. The 5L axles follow the two (+X) paths through their
    # spacer stacks, followed by the five groups in reverse order of removal.
    paths = [[120*Z], [180*X], [-54*Y], [50*Y], [trim - 60*Y, trim, -12*Y], [54*X], [-60*Y]]
    for step, path in zip(steps[151:158], paths, strict=True):
        additions = {placed[n] for n in step["placements"]}
        moving = {byline[299], byline[302]} if step["step"] == 153 else additions
        assert moving <= additions
        built.update(additions - moving)
        for start, end in zip(path, [*path[1:], O], strict=True):
            offsets = np.linspace(start, end, int(max(abs(start-end))) + 1).astype(int)
            for a in moving:
                origin, solid = grid(a)
                lo, hi = a.box[0] + np.minimum(start, end), a.box[1] + np.maximum(start, end)
                for b in built:
                    if min(np.minimum(hi, b.box[1]) - np.maximum(lo, b.box[0])) > .05:
                        assert not any(fit.overlap((origin + d, solid), grid(b)) for d in offsets), (a, b)
        print("Step", step["step"], len(moving), "moving pieces clear at 1 LDU intervals")
        built.update(moving)


if __name__ == "__main__":
    seating()
    bumper()
    print("Historical blocked approaches follow for comparison, then the revised hub lift from below.")
    fit.insert()
