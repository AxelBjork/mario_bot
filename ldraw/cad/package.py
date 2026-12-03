"""Transitive LDraw part dependencies for portable review archives."""
from pathlib import Path

from ldraw.cad.geometry import Reference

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


COMPACT_KEEP_RENDERS = {
    "compare-stock-vs-kart.png",
    "conversion-stages-sheet.png",
    "kart-complete-cockpit-nomario-grid.png",
    "kart-exploded-service-modules.png",
    "kart-front-3q.png",
    "kart-front-styling-comparison.png",
    "kart-mech-front-3q.png",
    "kart-mech-rear-3q.png",
    "kart-rear-3q.png",
    "kart-steered-poses-grid.png",
    "kart-steering-fixture-sheet.png",
    "kart-steering-linkage-closeup.png",
    "kart-swept-envelope-sheet.png",
}


def _include_in_compact(rel_posix: str) -> bool:
    """Keep all CAD/MPD/LDR, assembly PDF, audits, BOM/XML, and composite sheets while skipping GLBs, raw traces & duplicate sub-panels."""
    if rel_posix.startswith("traces/") or rel_posix.endswith(".glb"):
        return False
    if rel_posix.startswith("steering-fixture/") and rel_posix.endswith(".png"):
        return False
    if rel_posix.startswith("renders/") and rel_posix.endswith(".png"):
        return Path(rel_posix).name in COMPACT_KEEP_RENDERS
    return True


def archive_review(output, archive, library, *, title, compact: bool = True):
    """Include generated review files and the LDraw subset needed to open them.

    When compact=True (default), skips heavy .glb binaries, raw per-tick traces, and duplicate
    single-panel PNGs already stitched into composite sheets so the bundle stays well under 20 MB.
    """
    from pathlib import Path
    from zipfile import ZIP_DEFLATED, ZipFile

    from ldraw.cad.paths import DATA, PACKAGE

    output = output.resolve()
    archive = archive.resolve()
    members = {
        p.relative_to(output).as_posix(): p
        for p in output.rglob("*")
        if p.is_file()
        and p.resolve() != archive
        and (not compact or _include_in_compact(p.relative_to(output).as_posix()))
    }
    leaf_parts = {line.rsplit(" ", 1)[-1].lower().replace("\\", "/")
                  for p in members.values() if p.suffix in (".ldr", ".mpd")
                  for line in p.read_text(encoding="utf-8-sig").splitlines()
                  if line.startswith("1 ") and line.lower().endswith(".dat")}
    files = set(dependencies(library, leaf_parts))
    files.update(library.root / name for name in ("LDConfig.ldr", "CAreadme.txt", "CAlicense.txt", "CAlicense4.txt")
                 if (library.root / name).is_file())
    for file in files:
        resolved = file.resolve()
        if resolved.is_relative_to(library.root.resolve()):
            path = resolved.relative_to(library.root.resolve())
        elif resolved.is_relative_to(DATA / "reference"):
            path = resolved.relative_to(DATA / "reference")
        elif resolved.is_relative_to(PACKAGE / "parts"):
            path = Path("parts") / file.name
        else:
            raise ValueError(f"Unknown source for LDraw part {file}")
        members[(Path("library") / path).as_posix()] = file
    archive.parent.mkdir(parents=True, exist_ok=True)
    model = next(path for path in sorted(members) if "/" not in path and path.endswith(".mpd"))
    guide = "review.md" if "review.md" in members else "README.md"
    with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=9) as bundle:
        pdf_link = " · [Assembly PDF](72037-v5-m3-assembly.pdf)" if "72037-v5-m3-assembly.pdf" in members else ""
        bundle.writestr("START-HERE.md", f"# {title}\n\n[{model}]({model}) · [Review]({guide}){pdf_link}\n\n"
                        "Set the viewer's LDraw library to `library/`. The CAD is digitally reviewed and physical acceptance is open.\n")
        for path, file in sorted(members.items()):
            bundle.write(file, path)
    with ZipFile(archive) as bundle:
        if member := bundle.testzip():
            raise OSError(f"Corrupt archive member {member}")
