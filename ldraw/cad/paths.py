"""Paths and deterministic source-tree hashing shared by the CAD commands and tests."""
import hashlib
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]
DATA = PACKAGE / "data"
LIBRARY = ROOT / "build/ldraw/library/ldraw"
SHADOW = ROOT / "build/ldraw/shadow"


def source_tree_sha256() -> tuple[str, dict[str, str]]:
    """Compute a deterministic SHA-256 over all CAD source and data files under ldraw/cad/."""
    src_files = sorted(
        (
            p for p in PACKAGE.rglob("*")
            if p.is_file()
            and "__pycache__" not in p.parts
            and p.suffix in (".py", ".dat", ".json", ".csv", ".ldr")
        ),
        key=lambda p: p.relative_to(ROOT).as_posix(),
    )
    tree_hasher = hashlib.sha256()
    per_file = {}
    for p in src_files:
        rel = p.relative_to(ROOT).as_posix()
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        per_file[rel] = digest
        tree_hasher.update(f"{rel}:{digest}\n".encode("utf-8"))
    return tree_hasher.hexdigest(), per_file
