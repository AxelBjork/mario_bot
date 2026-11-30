"""Mechanical and export regressions for the 72037 assembly."""

from collections import Counter
import csv
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from design import Kart
from export import export_boms, export_models
from generate import ROOT, geometry_report
from geometry import Library, Placement, X
from validate import Inspection


class KartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kart = Kart(Library(ROOT / "build/ldraw/library/ldraw"))
        cls.report = geometry_report(cls.kart, 1)

    def test_hardware_features_found_in_library(self):
        kart = self.kart
        self.assertEqual(len(kart.motor_mounts), 12)
        self.assertEqual(len(kart.motor_outputs), 2)
        self.assertEqual(len(kart.hub_mounts), 4)
        self.assertEqual(len(kart.steer_mounts), 4)
        self.assertEqual(len(kart.steer_outputs), 1)
        self.assertEqual(len(kart.motor_brackets), 16)
        self.assertEqual(len(kart.hub_brackets), 4)

    def test_cad_validation(self):
        report = self.report
        self.assertFalse(report["build_ready"])
        self.assertFalse(report["physical_test_performed"])
        self.assertEqual(report["numeric_failures"], [])
        self.assertEqual(report["unexpected_neutral_surface_intersections"], [])
        self.assertEqual(report["steering_sweep"]["collisions"], [])
        self.assertGreaterEqual(report["steering_sweep"]["minimum_margin_deg"], 3)
        self.assertTrue(report["cad_checks_passed"])

    def test_mount_face_check_detects_inward_shift(self):
        inspection = Inspection(self.kart)
        key = "drive-right motor rail 40"
        original = inspection.parts[key]
        inspection.parts[key] = Placement(original.name, original.part, original.color,
                                          original.p - 2 * X, original.r)
        rows = inspection.check_mount_faces()
        self.assertEqual(max(r["maximum_intrusion_ldu"] for r in rows), 2)
        self.assertTrue(inspection.failures)

    def test_wheels_steer_together(self):
        for angle in (-self.kart.steer_limit, 0, self.kart.steer_limit):
            parts = {p.name: p for p in self.kart.flat(angle)}
            left = parts["left front spindle"]
            right = parts["right front spindle"]
            self.assertTrue(np.allclose(left.r[:, 0], right.r[:, 0]))
            tie = parts["continuous tie bar"]
            self.assertTrue(np.allclose(tie.p + 120 * X + 10 * np.array([0, 1, 0]),
                                        parts["tie bar pin 120"].p))
            self.assertTrue(np.allclose(parts["drive-right wheel axle"].p,
                                        [198.5, 0, -80]))

    def test_editable_model_and_procurement_reconcile(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            export_models(self.kart, output)
            totals = export_boms(self.kart, output)
            mpd = (output / "72037-rc.mpd").read_text()
            references = [line.split()[-1] for line in mpd.splitlines() if line.startswith("1 ")]
            modeled_parts = Counter(p.part for p in self.kart.flat())
            self.assertEqual(Counter(r for r in references if r.endswith(".dat")), modeled_parts)
            self.assertEqual(len(list((output / "subassemblies").glob("*.ldr"))), len(self.kart.sections))
            with (output / "model-bom.csv").open(newline="") as stream:
                full = list(csv.DictReader(stream))
            with (output / "additional-parts.csv").open(newline="") as stream:
                additional = list(csv.DictReader(stream))
            stored = {row["ldraw_part"]: row for row in full if row["subsystem"] == "RC chassis"}
            wheels = ("15038", "44771", "56908", "41897", "35394", "44375b")
            self.assertTrue(all(stored[p + ".dat"]["from_72037"] == "2" for p in wheels))
            self.assertEqual(totals["stock_set_part_count"], 1972)
            self.assertEqual(totals["stock_mario_parts"], 795)
            self.assertEqual(totals["total_model_parts"], len(self.kart.flat()) + 794)
            for row in full:
                self.assertEqual(int(row["quantity"]), int(row["from_72037"]) + int(row["additional"]))
            wanted = ET.parse(output / "bricklink-wanted.xml").getroot()
            expected = {(r["bricklink_part"], r["bricklink_color"]): int(r["quantity_to_buy"])
                        for r in additional if r["purchase_source"] == "BrickLink"}
            actual = {(i.findtext("ITEMID"), i.findtext("COLOR")): int(i.findtext("MINQTY"))
                      for i in wanted.findall("ITEM")}
            self.assertEqual(actual, expected)
            self.assertEqual(totals["additional_buwizz_units"], 3)


if __name__ == "__main__":
    unittest.main()
