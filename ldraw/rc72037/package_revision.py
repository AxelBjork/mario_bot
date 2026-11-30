#!/usr/bin/env python3
"""Package reports, source and their transitive LDraw library subset."""
import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from design import Kart
from generate import HERE, ROOT
from geometry import Library, Reference
from revision import RATIOS, TechnicKart


def dependencies(library, seed):
    pending = list(seed)
    needed = set()
    while pending:
        part = pending.pop()
        if part in needed:
            continue
        needed.add(part)
        pending.extend(row.part for row in library.records(part) if isinstance(row, Reference))
    return sorted(library.path(part) for part in needed)


def pack(library, reports, archive):
    files = {}
    base = Path("models/72037-rc-v2")
    for ratio in RATIOS:
        folder = reports / ratio
        data = json.loads((folder / "validation.json").read_text())
        if data["build_ready"] or not (folder / "renders/exploded-steering.png").exists():
            raise ValueError(f"Incomplete CAD review variant {ratio}")
    files[Path("START-HERE.md")] = (
        "# 72037 RC Technic revision\n\n"
        "Open [the review guide](models/72037-rc-v2/REVIEW.md) for the two alternatives and "
        "reproduction commands, or [the illustrated construction preview]"
        "(models/72037-rc-v2/construction.html).\n"
    ).encode()
    for file in reports.rglob("*"):
        if file.is_file():
            files[base / file.relative_to(reports)] = file.read_bytes()
    for file in HERE.iterdir():
        if file.suffix in (".py", ".txt", ".csv", ".md", ".html"):
            files[Path("ldraw/rc72037") / file.name] = file.read_bytes()
    part_ids = {"22169c01.dat", "58124c01.dat", "23816a.dat"}
    for design in [Kart(library), *(TechnicKart(library, ratio) for ratio in RATIOS)]:
        part_ids.update(p.part for p in design.flat())
    official = dependencies(library, part_ids)
    official += [library.root / f for f in ("LDConfig.ldr", "CAreadme.txt", "CAlicense.txt", "CAlicense4.txt", "Readme.txt")
                 if (library.root / f).is_file()]
    for file in official:
        files[Path("build/ldraw/library/ldraw") / file.relative_to(library.root)] = file.read_bytes()
    archive.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as zip_file:
        for path, content in sorted(files.items()):
            info = ZipInfo(Path("72037-rc-revision", path).as_posix(), date_time=(2026, 11, 30, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zip_file.writestr(info, content, compresslevel=9)
        if zip_file.testzip() is not None:
            raise OSError("ZIP integrity check failed")
    print(f"{archive} · {len(files)} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--reports", type=Path, default=ROOT / "models/72037-rc-v2")
    parser.add_argument("--archive", type=Path, default=ROOT / "build/72037-rc-revision-review.zip")
    args = parser.parse_args()
    pack(Library(args.library), args.reports, args.archive)


if __name__ == "__main__":
    main()
