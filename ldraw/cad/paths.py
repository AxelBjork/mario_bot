"""Paths shared by the CAD commands and their tests."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]
DATA = PACKAGE / "data"
LIBRARY = ROOT / "build/ldraw/library/ldraw"
SHADOW = ROOT / "build/ldraw/shadow"
