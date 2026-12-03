#!/usr/bin/env python3
"""Compatibility entry point for the read-only full-vehicle BVH penetration & containment audit."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.audit_penetration import main

if __name__ == "__main__":
    main()
