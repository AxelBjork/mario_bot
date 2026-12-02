"""Transitive LDraw part dependencies for portable review archives."""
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


def archive_review(output, archive, library, *, title):
    """Include the exact generated files and the LDraw subset needed to open them."""
    from pathlib import Path
    from zipfile import ZIP_DEFLATED, ZipFile

    from ldraw.cad.paths import DATA, PACKAGE

    output = output.resolve()
    archive = archive.resolve()
    members = {p.relative_to(output).as_posix(): p for p in output.rglob("*")
               if p.is_file() and p.resolve() != archive}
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
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr("START-HERE.md", f"# {title}\n\n[{model}]({model}) · [Review]({guide})\n\n"
                        "Set the viewer's LDraw library to `library/`. The CAD is digitally reviewed and physical acceptance is open.\n")
        for path, file in sorted(members.items()):
            bundle.write(file, path)
    with ZipFile(archive) as bundle:
        if member := bundle.testzip():
            raise OSError(f"Corrupt archive member {member}")
