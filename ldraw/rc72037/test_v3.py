"""Regressions for donor availability and corrected V3 mechanical interfaces."""
from collections import Counter
import csv
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from generate import ROOT
from geometry import Library
from v3 import DonorKart
from v3_inventory import Allocation, baseline_metrics
from v3_validate import DonorInspection, EXPECTED_SKID_PAIRS, steering_sweep


class V3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = Library(ROOT / "build/ldraw/library/ldraw")

    def kart(self):
        return DonorKart(self.library)

    def test_removed_skids_do_not_intersect_kingpin_splices(self):
        kart = self.kart()
        check = DonorInspection(kart)
        check.connections()
        check.stud_mates()
        check.wheel_interfaces()
        check.check_mount_faces()
        collisions = {frozenset(pair) for pair in check.collision_pairs(0)}
        self.assertFalse(collisions & EXPECTED_SKID_PAIRS)
        self.assertFalse(any("running skid" in n for n in check.parts))
        for name in ("narrow nose kingpin splice -1", "narrow nose kingpin splice 1"):
            seats = next(r["matches"] for r in check.records if r["part"] == name)
            self.assertEqual(len(seats), 3)
            self.assertTrue(all(s["engagement_ldu"] == 20 for s in seats))
        self.assertFalse(collisions, collisions)

    def test_positive_stops_clear_reserve_and_one_gear_ratio(self):
        kart = self.kart()
        self.assertEqual(kart.spur_teeth, (8, 24))
        self.assertFalse({"69778.dat", "69779.dat", "87761.dat"} & {p.part for p in kart.flat()})
        check = DonorInspection(kart)
        check.connections()
        check.stud_mates()
        check.wheel_interfaces()
        check.check_mount_faces()
        sweep = steering_sweep(check, 3)
        self.assertFalse(sweep["unexpected_intersections"])
        self.assertLess(sweep["max_tie_seat_axis_error_ldu"], 1e-8)
        self.assertGreaterEqual(sweep["minimum_calibration_margin_deg"], 3)
        self.assertEqual(check.failures, [])

    def test_ledger_conserves_donor_and_all_purchases(self):
        kart = self.kart()
        allocated = Allocation(kart)
        self.assertEqual(sum(allocated.reserved.values()), 795)
        self.assertEqual(sum(allocated.used["stock_wheels"].values()), 12)
        explicit_mario = len(kart.sections["mario-lower-body"]) + 1
        self.assertEqual(sum(allocated.figure_remaining.values()) + explicit_mario, 795)
        self.assertEqual(len(allocated.rows), len(kart.flat()))
        for element, row in allocated.stock.items():
            uses = sum(allocated.used[b][element] for b in allocated.used if b != "mario")
            self.assertEqual(uses + allocated.remaining[element] + allocated.reserved.get(element, 0),
                             int(row["qty"]))
            self.assertGreaterEqual(allocated.remaining[element], 0)
        self.assertEqual(sum(allocated.metrics()["donor_by_assembly"].values()),
                         allocated.metrics()["donor_reused"])
        old = baseline_metrics(ROOT / "models/72037-rc-v2/8-24/additional-parts.csv")
        self.assertLess(allocated.metrics()["additional_lego_pieces"], old["additional_lego_pieces"])
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            allocated.export(folder)
            with (folder / "additional-parts.csv").open(newline="") as stream:
                additional = {(r["bricklink_part"], r["colour_requirement"]): int(r["quantity"])
                              for r in csv.DictReader(stream)}
            wanted = ET.parse(folder / "bricklink-wanted.xml").getroot()
            self.assertEqual(additional, {(i.findtext("ITEMID"), i.findtext("COLOR") or "any"):
                                          int(i.findtext("MINQTY")) for i in wanted})
            self.assertEqual(sum(additional.values()), allocated.metrics()["mechanical_lego_pieces"])
            with (folder / "model-bom.csv").open(newline="") as stream:
                full = list(csv.DictReader(stream))
            self.assertEqual(sum(int(r["quantity"]) for r in full),
                             len(kart.flat()) + sum(allocated.figure_remaining.values()))
            self.assertEqual(sum(int(r["quantity"]) for r in full if r["assembly"] == "mario"), 795)

    def test_ledger_rejects_negative_stock(self):
        allocated = Allocation(self.kart())
        pin = next(iter(allocated.used["chassis"]))
        allocated.remaining[pin] = -1
        with self.assertRaisesRegex(ValueError, "overdrawn"):
            allocated.validate()

    def test_ledger_rejects_duplicate_allocation(self):
        allocated = Allocation(self.kart())
        pin = next(iter(allocated.used["chassis"]))
        allocated.used["steering_electronics_and_seat"][pin] += 1
        with self.assertRaisesRegex(ValueError, "Double allocation"):
            allocated.validate()
