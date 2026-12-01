"""Regressions for the source reconciliation, explicit figure and styled chassis."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

from generate_product import ROOT, BASELINE, MILESTONE
from product_model import ProductKart
from product_outputs import procurement, vehicle_mass
from product_validate import figure_parts, get_check, map_classes, release_sweep
from reference_model import STOCK_BASE_LINE, StockLibrary, read_stock, reference_sections, seated_pose


class ProductTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library=StockLibrary(ROOT/"build/ldraw/library/ldraw")
        raw,cls.records,cls.mario=read_stock(cls.library)
        cls.stock,cls.cap=seated_pose(raw,cls.mario)

    def vehicle(self):
        return ProductKart(self.library,self.stock,self.mario,self.cap,variant="sculpted")

    def test_exact_element_accounting_with_full_explicit_mario(self):
        self.assertEqual(len(self.stock),1972)
        self.assertEqual(len(self.records),1972)
        self.assertEqual(len(self.mario),795)
        self.assertIn(STOCK_BASE_LINE,self.mario)
        self.assertEqual(self.records[9999]["element_id"],"6532794")
        self.assertIn("display-stand",reference_sections(self.stock,self.mario,self.cap))
        self.assertEqual(len(figure_parts(self.vehicle())),795)

    def test_new_body_and_cockpit_clear_at_neutral(self):
        roller,check,studs=get_check(self.vehicle())
        self.assertEqual(check.failures,[])
        neutral=check.collision_pairs(0)
        self.assertEqual(neutral,[])
        self.assertTrue(all(not names for _,names in map_classes(roller,check)))
        self.assertTrue(any(row["upper"]=="Steering fascia red panel" and row["studs"]==4 for row in studs))

    def test_scoped_product_sweep_keeps_release_gated(self):
        path=MILESTONE/"steering-transfer.json"
        steering=json.loads(path.read_text())
        wire=json.loads((MILESTONE/"validation.json").read_text())["wiring"]
        r=release_sweep(self.vehicle(),steering,wire,samples=6)
        for key in ("mechanical_and_body_intersections","figure_intersections_fixed",
                    "figure_intersections_in_motion","connection_findings"):
            self.assertEqual(r[key],[],key)
        self.assertEqual(r["wiring"]["additional_body_and_figure_crossings"],{})
        self.assertEqual(r["figure_seat"]["registered_studs"],24)
        self.assertGreaterEqual(r["ground_clearance"]["minimum_mm"],10)
        self.assertTrue(all(not g["sweep_intersections"] for g in r["gear_rotation"]))
        self.assertFalse(r["digital_release_passed"])
        self.assertFalse(r["build_ready"])

    def test_procurement_and_mass_derive_from_every_full_placement(self):
        kart=self.vehicle()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            stats=procurement(kart,self.records,path,BASELINE/"additional-parts.csv",
                              MILESTONE/"additional-parts.csv")
            self.assertTrue(stats["reconciled"])
            self.assertEqual(stats["explicit_mario_pieces"],795)
            self.assertTrue((path/"upgrade-from-v4-c.csv").is_file())
            data=vehicle_mass(kart)
            self.assertEqual(len(kart.flat()),data["explicit_parts"])
            self.assertGreater(data["assembly_mass_kg"]["mario-body"],0)
            self.assertFalse(data["measured"])
