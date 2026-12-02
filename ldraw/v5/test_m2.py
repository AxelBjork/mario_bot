"""Automated unit tests for LEGO 72037 RC V5 Milestone 2 Detailed Integration."""
import json
from pathlib import Path
import unittest

from stock_reference import build_stock_reference
from v5_model import V5Kart


M2_DIR = Path("models/72037-rc-v5-m2")


class TestV5Milestone2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kart = V5Kart()
        cls.val = json.loads((M2_DIR / "validation-m2.json").read_text(encoding="utf-8"))
        cls.rec = json.loads((M2_DIR / "donor-reconciliation.json").read_text(encoding="utf-8"))
        cls.conv = json.loads((M2_DIR / "conversion-dependencies.json").read_text(encoding="utf-8"))
        cls.mass = json.loads((M2_DIR / "mass-properties.json").read_text(encoding="utf-8"))
        cls.drive = json.loads((M2_DIR / "driving-comparison.json").read_text(encoding="utf-8"))
        cls.phys = json.loads((M2_DIR / "physics-config.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((M2_DIR / "artifact-manifest.json").read_text(encoding="utf-8"))

    def test_stock_reference_reconciles_1972_pieces(self):
        _, _, _, _, mario, _, sections = build_stock_reference()
        self.assertEqual(len(mario), 795)
        self.assertEqual(sum(len(v) for v in sections.values()), 1972)

    def test_build_ready_remains_false_without_physical_evidence(self):
        self.assertFalse(self.val["build_ready"])
        self.assertFalse(self.val["physical_assembly_validated"])
        self.assertFalse(self.val["physical_calibration_validated"])
        self.assertFalse(self.val["physical_driving_validated"])

    def test_all_digital_m2_gates_pass(self):
        self.assertTrue(self.val["digital_m2_gates_passed"])
        self.assertTrue(self.val["standalone_steering_fixture"]["standalone_fixture_passed"])
        self.assertEqual(self.val["standalone_steering_fixture"]["rack_z_drift_mm"], 0.0)
        self.assertEqual(self.val["standalone_steering_fixture"]["max_linkage_closure_error_mm"], 0.0)
        self.assertTrue(self.val["shaft_coaxiality_and_motor_mounts"]["all_coaxial_and_seated"])
        self.assertTrue(self.val["ground_clearance"]["meets_v4_baseline_10_45mm"])
        self.assertGreaterEqual(self.val["ground_clearance"]["body_and_chassis_minimum_mm"], 10.45)
        self.assertEqual(self.val["front_wheel_swept_clearance"]["operating_range_crossing_count"], 0)
        self.assertEqual(self.val["front_wheel_swept_clearance"]["calibration_reserve_crossing_count"], 0)
        self.assertEqual(self.val["front_wheel_swept_clearance"]["tested_poses_total"], 33)
        self.assertTrue(self.val["wheel_hubcap_clearance"]["flush_front_rear_hubcaps_clear_of_rims_and_tyres"])
        self.assertTrue(self.val["gear_mesh_and_wheel_rotation"]["all_gears_and_wheels_clear"])
        self.assertEqual(self.val["electronics_clearance"]["electronics_vs_mario_count"], 0)
        self.assertEqual(self.val["electronics_clearance"]["electronics_vs_bodywork_count"], 0)

    def test_option_c_symmetric_steering_and_articulated_cardan_ujoint(self):
        sw = self.val["functional_steering_wheel"]
        self.assertTrue(sw["ujoint_articulated_3part_cardan"])
        self.assertTrue(sw["ujoint_within_45deg_legal_limit"])
        self.assertEqual(sw["ujoint_yoke_vs_yoke_clashes"], 0)
        self.assertTrue(sw["cw_viewed_from_driver_on_right_turn"])
        # Exact left/right symmetry from Option C guided linear rack
        self.assertAlmostEqual(
            abs(sw["wheel_rotation_at_plus_25deg_right_turn_deg"]),
            abs(sw["wheel_rotation_at_minus_25deg_left_turn_deg"]),
            places=2,
        )
        # Rust physics-config uses actual V5 symmetric steering_transfer (21 samples)
        st = self.phys["steering_transfer"]
        self.assertEqual(len(st["motor_rad"]), 21)
        self.assertAlmostEqual(st["hard_stops_motor_rad"][0], -st["hard_stops_motor_rad"][1], places=5)

    def test_wiring_and_electronics_service_access(self):
        w = self.val["wiring_and_service_access"]
        self.assertEqual(w["route_crossings_total"], 0)
        self.assertEqual(w["plug_crossings_total"], 0)
        self.assertTrue(w["all_service_access_passed"])
        pb = w["service_access"]["Power button external fingertip actuator (Mario seated)"]
        self.assertEqual(pb["as_assembled_obstructions"], [])
        usb = w["service_access"]["USB-C charging plug insertion and grip"]
        self.assertEqual(usb["after_removing_single_module_mario_and_seat_deck"], [])

    def test_donor_reconciliation_and_manifest_consistency(self):
        self.assertTrue(self.rec["zero_double_allocations"])
        self.assertTrue(self.rec["mario_all_reconciled"])
        self.assertEqual(self.rec["mario_explicit_donor_pieces"], 795)
        self.assertTrue(self.rec["includes_88013_steering_motor"])
        self.assertEqual(self.rec["total_placements"], len(self.kart.flat()))
        self.assertEqual(self.manifest["exported_model_summary"]["total_cad_placements"], len(self.kart.flat()))
        self.assertTrue(self.manifest["archived_m1_baseline"]["preserved_unchanged"])

    def test_conversion_retention_map_and_service_lifts(self):
        self.assertTrue(self.conv["starting_from_assembled_original_72037"])
        self.assertTrue(self.conv["all_stage_prerequisites_satisfied"])
        self.assertTrue(self.conv["all_service_lifts_unobstructed"])
        self.assertGreaterEqual(len(self.conv["original_assembly_retention_map"]), 14)

    def test_mass_and_rust_driving_comparison(self):
        self.assertFalse(self.mass["measured"])
        self.assertGreater(self.mass["estimated_mass_kg"], 1.0)
        self.assertGreater(self.mass["estimated_lateral_tip_threshold_g"], 1.0)
        v5_run = next(r for r in self.drive["runs"] if r["name"] == "V5 M2 shared")
        self.assertEqual(v5_run["track_following"]["status"], "completed")
        self.assertGreaterEqual(v5_run["track_following"]["metrics"]["completed_laps"], 1.0)


if __name__ == "__main__":
    unittest.main()
