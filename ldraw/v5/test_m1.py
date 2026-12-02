"""Unit tests for LEGO 72037 RC V5 Milestone 1 deliverables."""
from pathlib import Path
import sys
import unittest
import numpy as np

V5_DIR = Path(__file__).resolve().parent
REPO = V5_DIR.parents[1]
for p in (
    REPO / "build" / "72037deps",
    REPO / "ldraw" / "rc72037",
    REPO / "ldraw" / "track72037",
    REPO / "ldraw" / "track72037" / "integration",
    REPO / "ldraw" / "track72037" / "product",
    V5_DIR,
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from geometry import X
from stock_reference import build_stock_reference
from v5_model import V5Kart
from validate_m1 import validate_v5_m1


class TestMilestone1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib, cls.raw, cls.kart_parts, cls.records, cls.mario, cls.cap, cls.stock_sections = build_stock_reference()
        cls.kart = V5Kart(cls.lib)

    def test_stock_exact_reconciliation(self):
        self.assertEqual(sum(len(v) for v in self.stock_sections.values()), 1972)
        mario_count = sum(len(self.stock_sections[k]) for k in ("mario-body", "mario-head", "mario-cap"))
        self.assertEqual(mario_count, 795)
        self.assertEqual(len(self.stock_sections["display-stand"]), 65)
        self.assertEqual(len(self.stock_sections["brick-separator"]), 1)
        kart_count = sum(
            len(v) for k, v in self.stock_sections.items()
            if k not in ("mario-body", "mario-head", "mario-cap", "display-stand", "brick-separator")
        )
        self.assertEqual(kart_count, 1111)

    def test_stock_no_subterranean_protrusions(self):
        # Ensure L743, L771, L770, L786, L1425, L1433 no longer poke below tyre ground plane (y <= 86.1)
        for idx in (743, 771, 770, 786, 1425, 1433):
            p = self.kart_parts[idx]
            self.assertLess(p.p[1], 60.0, f"Stock part #{idx} ({p.part}) still too low: y={p.p[1]}")

    def test_v5_steering_wheel_coupling_and_sweep(self):
        for ang in (-25.0, 0.0, 25.0):
            posed = self.kart.flat(ang)
            self.assertGreater(len(posed), 1800)
        # Right turn (+25 deg) must turn 2741 wheel CW when viewed from Mario looking forward
        w0 = next(p for p in self.kart.flat(0.0) if p.part == "2741.dat")
        w25 = next(p for p in self.kart.flat(25.0) if p.part == "2741.dat")
        v0, v1 = w0.r @ X, w25.r @ X
        view_dir = -self.kart.col_dir
        signed = np.degrees(np.arctan2(np.dot(np.cross(v0, v1), view_dir), np.dot(v0, v1)))
        self.assertAlmostEqual(float(signed), 25.0, places=2)

    def test_v5_validation_and_artifacts(self):
        rep = validate_v5_m1(self.kart)
        self.assertFalse(rep["build_ready"])
        self.assertTrue(rep["functional_steering_wheel"]["cw_viewed_from_driver_on_right_turn"])
        self.assertEqual(rep["front_wheel_swept_crossings"]["0_deg"]["count"], 0)
        self.assertEqual(rep["electronics_clearance"]["electronics_vs_mario_count"], 0)
        out = REPO / "models" / "72037-rc-v5-m1"
        for req in (
            out / "stock" / "72037-stock-v5-ref.mpd",
            out / "stock" / "decomposition.json",
            out / "72037-v5-concept.mpd",
            out / "concept-comparison.json",
            out / "validation-m1.json",
            out / "renders" / "comparison-with-mario.png",
            out / "renders" / "comparison-without-mario.png",
            out / "renders" / "comparison-v4-vs-v5.png",
        ):
            self.assertTrue(req.is_file(), f"Missing artifact {req}")


if __name__ == "__main__":
    unittest.main()
