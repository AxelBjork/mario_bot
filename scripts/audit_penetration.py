#!/usr/bin/env python3
"""CLI wrapper for the full all-pairs BVH penetration-depth audit."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ldraw.cad.model import Kart
from ldraw.cad.penetration import run_penetration_audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/kart", help="Directory for penetration-audit.{json,md}")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any > 0.4 mm kart interference is found")
    args = parser.parse_args()
    summary = run_penetration_audit(Kart(), args.output.resolve())
    print(f"Reports written to {args.output.resolve() / 'penetration-audit.md'}")
    if args.strict and not summary["clean_of_gt_0_4mm_interferences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
