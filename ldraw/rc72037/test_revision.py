"""Regression checks for the Technic revision and its procurement variants."""
from collections import Counter
import csv
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from export import export_boms, export_models
from generate import ROOT
from geometry import Library, X
from revision import TechnicKart
from revision_validation import RevisionInspection, dimensions, gear_report, load_paths


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lib = Library(ROOT / "build/ldraw/library/ldraw")
        cls.karts = {ratio: TechnicKart(lib, ratio) for ratio in ("8-24",)}

    def inspection(self, ratio):
        check = RevisionInspection(self.karts[ratio])
        check.connections()
        check.stud_mates()
        check.wheel_interfaces()
        check.check_mount_faces()
        return check

    def test_pinned_structure_and_wheel_interfaces(self):
        check = self.inspection("8-24")
        self.assertEqual(check.failures, [])
        measurements = dimensions(check)
        self.assertGreaterEqual(measurements["ground_clearance_mm"], 10)
        self.assertLessEqual(measurements["ground_clearance_mm"], 12)
        paths = load_paths(check)
        self.assertFalse(paths["isolated_parts"])
        self.assertTrue(all(row["verified_mating_path"] for row in paths["connections"]))
        for name in ("drive-left wheel axle", "drive-right wheel axle", "left spindle", "right spindle"):
            axle = next(row for row in check.records if row["part"] == name)
            mates = [row for row in axle["matches"] if "hubcap adapter" in row["part"]]
            self.assertEqual(len(mates), 1)
            self.assertEqual(mates[0]["engagement_ldu"], 18)

    def test_swappable_gear_pair_full_period_and_stock_rim(self):
        for ratio in self.karts:
            with self.subTest(ratio=ratio):
                check = self.inspection(ratio)
                for gearbox in gear_report(check, 15.):
                    self.assertEqual(gearbox["centre_distance_mm"], 16)
                    self.assertTrue(gearbox["gear_axis_alignment"])
                    self.assertEqual(gearbox["tooth_intersection_samples"], 0)
                    self.assertEqual(gearbox["sweep_intersections"], [])
                    wheel = gearbox["supports"][1]
                    self.assertEqual(wheel["bearing_span_mm"], 24)
                    self.assertEqual(wheel["tyre_centre_overhang_mm"], 16)
                    self.assertEqual(len(wheel["bearing_seats"]), 3)
                self.assertEqual(check.failures, [])

    def test_linkage_closure_and_limits(self):
        kart = self.karts["8-24"]
        for travel in np.linspace(-17, 17, 35):
            with self.subTest(travel=travel):
                places = {p.name: p for p in kart.at_travel(travel)}
                for label, side in (("left", -1), ("right", 1)):
                    tie = places[f"{label} tie rod"]
                    inner = places[f"{label} tie inner pin"]
                    outer = places[f"{label} tie outer pin"]
                    self.assertTrue(np.allclose(tie.p[[0, 2]], (inner.p + outer.p)[[0, 2]] / 2))
                    self.assertAlmostEqual(np.linalg.norm(inner.p - outer.p), 80)
                    self.assertAlmostEqual(abs((outer.p - inner.p) @ tie.r[:, 2]), 80)
                    slide = places["rack cross slide"]
                    self.assertAlmostEqual(np.dot(inner.p - slide.p, X), side * 60)
        self.assertGreater(min(row[0] for row in kart.linkage(17).values()), 25)
        self.assertLess(max(row[0] for row in kart.linkage(-17).values()), -25)

    def test_variant_export_and_stock_accounting(self):
        for ratio, kart in self.karts.items():
            with self.subTest(ratio=ratio), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                export_models(kart, root, "revision.py", ratio)
                report = export_boms(kart, root)
                mpd = (root / "72037-rc.mpd").read_text().splitlines()
                actual = Counter(line.split()[-1] for line in mpd
                                 if line.startswith("1 ") and line.endswith(".dat"))
                self.assertEqual(actual, Counter(p.part for p in kart.flat()))
                with (root / "model-bom.csv").open() as stream:
                    rows = list(csv.DictReader(stream))
                for row in rows:
                    self.assertEqual(int(row["quantity"]), int(row["from_72037"]) + int(row["additional"]))
                expected_stock = ("15038.dat", "44771.dat", "56908.dat", "41897.dat",
                                  "35394.dat", "44375b.dat")
                stock = {r["ldraw_part"]: int(r["from_72037"]) for r in rows
                         if r["ldraw_part"] in expected_stock}
                self.assertEqual(stock, dict.fromkeys(expected_stock, 2))
                self.assertEqual(report["stock_mario_parts"], 795)
                self.assertEqual(report["additional_buwizz_units"], 3)
                self.assertEqual(len(list((root / "subassemblies").glob("*.ldr"))),
                                 len(kart.sections))
                with (root / "additional-parts.csv").open() as stream:
                    additional = list(csv.DictReader(stream))
                wanted = ET.parse(root / "bricklink-wanted.xml").getroot()
                expected = {(r["bricklink_part"], r["bricklink_color"]): int(r["quantity_to_buy"])
                            for r in additional if r["purchase_source"] == "BrickLink"}
                actual = {(i.findtext("ITEMID"), i.findtext("COLOR")): int(i.findtext("MINQTY"))
                          for i in wanted.findall("ITEM")}
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
