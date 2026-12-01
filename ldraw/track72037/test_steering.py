"""Track axle closure, stops, retention and procurement regressions."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest

import numpy as np

from generate_v4 import ROOT
from alternatives import wheel_interface
from axle import TrackAxle
from fixtures import editable_sections, part_inventory
from geometry import Library
from steering import equivalent_angle, ideal_angles, socket_family_screen
from steering_validation import report


class TrackAxleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = Library(ROOT/"build/ldraw/library/ldraw")
        cls.axle = TrackAxle(cls.library)
        cls.stats = report(cls.axle)

    def test_scoped_axle_gate_passes_and_physical_gate_remains_open(self):
        self.assertTrue(all(self.stats["checks"].values()), self.stats)
        self.assertFalse(self.stats["build_ready"])
        self.assertFalse(self.stats["physical_validation"])
        self.assertFalse(self.stats["vehicle_cad_acceptance"])

    def test_ackermann_steering_ratios_and_neutral(self):
        left, right = ideal_angles(30, 208, 176)
        self.assertAlmostEqual(left, 24.9, delta=.2)
        self.assertAlmostEqual(right, 37.4, delta=.1)
        self.assertAlmostEqual(equivalent_angle(left, right), 30)
        neutral = self.axle.link.motion(0)
        self.assertAlmostEqual(neutral.left_deg, 0)
        self.assertAlmostEqual(neutral.right_deg, 0)
        np.testing.assert_allclose(neutral.left_end, [-160, -40])
        np.testing.assert_allclose(neutral.right_end, [160, -40])
        for endpoint, target in zip(self.stats["command_motor_deg"], (-30, 30)):
            point = self.axle.link.motion(endpoint)
            self.assertAlmostEqual(equivalent_angle(point.left_deg, point.right_deg), target)
            self.assertLess(point.closure_error_ldu, 1e-8)
            self.assertTrue(abs(point.left_deg) > abs(point.right_deg) if target < 0
                            else abs(point.left_deg) < abs(point.right_deg))
        self.assertGreaterEqual(min(self.stats["calibration_reserve_motor_deg"]), 3)

    def test_socket_candidate_does_not_assume_a_mesh_pass(self):
        interface = wheel_interface(self.library)
        self.assertTrue(interface["three_pin_axes_align"])
        self.assertTrue(interface["unsuppressed_seated_mesh_crossing"])
        for mode in ("rack", "bellcrank"):
            (_, points), count = socket_family_screen(mode)
            self.assertGreaterEqual(count, 5)
            self.assertGreaterEqual(points[-1]["equivalent_deg"], 30)
            self.assertLess(max(r["linkage_closure_error_ldu"] for r in points), 1e-8)

    def test_standalone_inventory_matches_editable_model(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            editable_sections(folder, self.axle.sections, "axle.mpd", "V4 axle fixture")
            bom = part_inventory(self.axle, folder)
            mpd = Counter(line.split()[-1] for line in (folder/"axle.mpd").read_text().splitlines()
                          if line.startswith("1 ") and line.endswith(".dat"))
            self.assertEqual(mpd, {r["ldraw_part"]: r["quantity"] for r in bom})
            self.assertEqual(sum(r["separate_steering_motor"] for r in bom), 1)
            for row in bom:
                self.assertEqual(row["fit_from_one_72037"] + row["provisional_additional_lego"] +
                                 row["separate_steering_motor"], row["quantity"])


if __name__ == "__main__":
    unittest.main()
