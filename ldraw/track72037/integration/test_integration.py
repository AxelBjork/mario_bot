"""Regression cases for the integrated vehicle, separate from the V3.1 suite."""
import json
from pathlib import Path
import tempfile
import unittest

from generate_integrated import BASELINE, ROOT
from commands import command_maps, lower_scrub_study
from geometry import Library
from model import IntegratedKart
from outputs import mass_and_physics, procurement
from steering_validation import report
from validation import full_report


class IntegratedTrackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kart = IntegratedKart(Library(ROOT/"build/ldraw/library/ldraw"))
        cls.axle = report(cls.kart.axle)
        cls.transfer = command_maps(cls.kart.link,cls.axle["hard_stop_motor_deg"],224.)
        cls.validation = full_report(cls.kart,cls.axle,cls.transfer)

    def test_asymmetric_steering_uses_true_neutral(self):
        c = self.transfer
        self.assertAlmostEqual(c["straight_ahead_motor_deg"],0)
        self.assertAlmostEqual(c["mechanical_stop_midpoint_motor_deg"],-9.671,places=2)
        a,b = c["nominal_30deg_motor_endpoints"]
        self.assertAlmostEqual(a,-36.645,places=2)
        self.assertAlmostEqual(b,25.255,places=2)
        self.assertEqual(c["operating_equivalent_deg"],[-25,25])
        self.assertGreaterEqual(min(c["operating_motor_reserve"]),6)
        self.assertEqual(c["commissioning_equivalent_deg"],[-15,15])
        self.assertFalse(any(row["accepted"] for row in lower_scrub_study(self.kart.lib,(a,b))))

    def test_integrated_vehicle_digital_gate(self):
        checks = self.validation["checks"]
        for name,value in checks.items():
            if name == "exact_original_lower_body_verified":
                self.assertFalse(value,name)
            else:
                self.assertTrue(value,name)
        self.assertFalse(self.validation["vehicle_cad_acceptance"])
        self.assertFalse(self.validation["build_ready"])
        self.assertEqual(self.validation["intersections"],[])
        servo = self.validation["wiring"]["routes"][-1]
        self.assertGreater(servo["length_margin_before_physical_fit_mm"],20)
        self.assertIsNone(servo["usable_physical_length_mm"])
        self.assertTrue(all(not row["after_lifting_mario_seat_and_exhaust_deck"]
                            for row in self.validation["wiring"]["service_access"]))

    def test_allocation_and_physics_derive_from_vehicle(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            # Allocation recolours approved internal substitutions, so isolate this instance.
            kart = IntegratedKart(self.kart.lib)
            stats = procurement(kart,out,BASELINE/"additional-parts.csv")
            ledger = json.loads((out/"inventory-ledger.json").read_text())
            self.assertTrue(stats["reconciled"])
            self.assertEqual(sum(r["mario_reserved"] for r in ledger["complete_donor"]),795)
            for row in ledger["complete_donor"]:
                self.assertGreaterEqual(row["unused"],0)
                self.assertEqual(row["qty"],row["unused"] + row["mario_reserved"] + sum(row["vehicle_uses"].values()))
            mass, config = mass_and_physics(kart,self.validation,self.transfer)
            self.assertGreater(mass["estimated_mass_kg"],1.216)
            self.assertFalse(mass["measured"])
            self.assertAlmostEqual(config["vehicle"]["wheelbase_m"],.224)
            self.assertAlmostEqual(config["vehicle"]["ground_clearance_m"],.010448,places=5)
            self.assertEqual(len(config["steering_transfer"]["motor_rad"]),21)
