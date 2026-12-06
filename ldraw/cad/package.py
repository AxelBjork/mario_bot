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
    "compare-front-refinement.png",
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


REPRODUCE_MD = """# Reproducing the LEGO 72037 RC V5 M3.1 Review Package

This archive bundles the complete CAD generator, validation suite, deep audits,
instruction PDF builders, regression tests, and Rust `kart-sim` simulator under `source/`.

## 1. Prerequisites

- Linux/macOS with Python 3.10+, Rust/Cargo (`--locked`), and OpenGL/EGL headless rendering support (`moderngl`).
- Install Python dependencies:
  ```bash
  cd source
  python3 -m venv .venv
  .venv/bin/pip install -r ldraw/requirements.txt
  ```
- Install the official LDraw complete library and LDCad snap shadow library (`9b1131fb`):
  ```bash
  bash scripts/setup-ldraw.sh
  ```
  *(Or symlink an existing LDraw + shadow directory to `source/build/ldraw`.)*

## 2. Run Full Verification & Regeneration

```bash
# From the extracted source/ directory
# Run scoped CAD checks, bore-axis/gear audit, Category A-D connectivity, N x N BVH penetration, & stock-reference audit
bash scripts/kart check --strict --output build/kart-check

# Regenerate all editable MPDs, standalone steering fixture package + PDF, audits, procurement BOM/XML/ledger/delta,
# Rust kart-sim driving runs, renders, both manuals, and SHA-256 manifest
bash scripts/kart report --models-3d --output build/kart

# Run Python CAD unit tests + Rust kart-sim tests
bash scripts/kart test
```

## 3. Verifying Integrity

Compare the CAD source hash and the editable MPD, BOM, and construction-step hashes in
`build/kart/artifact-manifest.json` with the archived manifest. Check the deep-audit metrics in
both manifests and the PDFs against their page counts. PDF container metadata, render output, and
audit runtimes can vary with the environment.
"""


def _collect_source_bundle(root: Path) -> dict[str, Path]:
    """Collect complete self-contained CAD, validation, instruction, test, and Rust simulator source."""
    out: dict[str, Path] = {}
    # Single files at repo/ldraw/scripts root + compile-time assets required by crates/sim
    for rel in (
        "Cargo.toml",
        "Cargo.lock",
        "rust-toolchain.toml",
        "ldraw/__init__.py",
        "ldraw/requirements.txt",
        "ldraw/README.md",
        "scripts/kart",
        "scripts/audit_penetration.py",
        "scripts/setup-ldraw.sh",
        "examples/demo-course.json",
        "examples/demo-pose.json",
        "examples/benchmark-turns.json",
        "web/sim.html",
        "web/sim.js",
        "web/sim.css",
        "web/sim-track.js",
        "web/sim-camera-worker.js",
        "web/frame-vision.js",
    ):
        p = root / rel
        if p.is_file():
            out[f"source/{rel}"] = p
    # Complete ldraw/cad/ tree (source, parts, data, tests)
    for p in sorted((root / "ldraw/cad").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            out[f"source/{p.relative_to(root).as_posix()}"] = p
    # Complete Rust workspace crates/ (excluding any target/ artifacts)
    crates_dir = root / "crates"
    if crates_dir.is_dir():
        for p in sorted(crates_dir.rglob("*")):
            if p.is_file() and "target" not in p.parts:
                out[f"source/{p.relative_to(root).as_posix()}"] = p
    return out


def _include_in_compact(rel_posix: str) -> bool:
    """Keep all CAD/MPD/LDR, both assembly PDFs, audits, BOM/XML/delta/ledger, and composite sheets while skipping GLBs, raw traces & duplicate sub-panels."""
    if rel_posix.startswith("traces/") or rel_posix.endswith(".glb"):
        return False
    if rel_posix.startswith("steering-fixture/") and rel_posix.endswith(".png"):
        return False
    if rel_posix.startswith("renders/") and rel_posix.endswith(".png"):
        return Path(rel_posix).name in COMPACT_KEEP_RENDERS
    return True


def archive_review(output, archive, library, *, title, compact: bool = True, include_source: bool = True):
    """Include generated review files, complete reproducible source tree, and LDraw subset needed to open them.

    When compact=True (default), skips heavy .glb binaries, raw per-tick traces, and duplicate
    single-panel PNGs already stitched into composite sheets so the complete self-contained bundle
    (including both PDFs, source code, and LDraw subset) stays strictly under 20 MB.
    """
    from pathlib import Path
    from zipfile import ZIP_DEFLATED, ZipFile

    from ldraw.cad.paths import DATA, PACKAGE, ROOT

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
    if include_source:
        members.update(_collect_source_bundle(ROOT))
    archive.parent.mkdir(parents=True, exist_ok=True)
    model = next(path for path in sorted(members) if "/" not in path and path.endswith(".mpd"))
    guide = "review.md" if "review.md" in members else "README.md"
    with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=9) as bundle:
        pdf_link = " · [Main Conversion PDF](72037-kart-assembly.pdf)" if "72037-kart-assembly.pdf" in members else ""
        fix_link = (
            " · [Steering Fixture PDF](steering-fixture/steering-fixture-assembly.pdf)"
            if "steering-fixture/steering-fixture-assembly.pdf" in members
            else ""
        )
        comm_link = " · [Commissioning Checklist](commissioning-checklist.md)" if "commissioning-checklist.md" in members else ""
        bundle.writestr(
            "START-HERE.md",
            f"# {title}\n\n"
            f"[{model}]({model}) · [Review]({guide}){pdf_link}{fix_link}{comm_link} · [Reproduce](REPRODUCE.md)\n\n"
            "Set the LDraw viewer library path to `library/`. Full generator, validation, instruction, test, and "
            "Rust `kart-sim` sources are bundled under `source/`. Physical acceptance remains open (`build_ready = false`).\n",
        )
        bundle.writestr("REPRODUCE.md", REPRODUCE_MD)
        if include_source:
            bundle.writestr("source/REPRODUCE.md", REPRODUCE_MD)
        for path, file in sorted(members.items()):
            bundle.write(file, path)
    with ZipFile(archive) as bundle:
        if member := bundle.testzip():
            raise OSError(f"Corrupt archive member {member}")
