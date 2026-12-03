"""Automated unit tests for LEGO 72037 RC V5 Milestone 3 mechanical reconstruction & product refinement."""
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from ldraw.cad.kart_steps import MARIO_SECTIONS, build_plan
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.model import Kart


MODEL_DIR = Path("models/kart")


class IntegratedKartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kart = Kart()
        cls.val = json.loads((MODEL_DIR / "validation.json").read_text(encoding="utf-8"))
        cls.rec = json.loads((MODEL_DIR / "donor-reconciliation.json").read_text(encoding="utf-8"))
        cls.conv = json.loads((MODEL_DIR / "conversion-dependencies.json").read_text(encoding="utf-8"))
        cls.mass = json.loads((MODEL_DIR / "mass-properties.json").read_text(encoding="utf-8"))
        cls.drive = json.loads((MODEL_DIR / "driving-comparison.json").read_text(encoding="utf-8"))
        cls.phys = json.loads((MODEL_DIR / "physics-config.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((MODEL_DIR / "artifact-manifest.json").read_text(encoding="utf-8"))
        cls.pen = json.loads((MODEL_DIR / "penetration-audit.json").read_text(encoding="utf-8"))
        cls.conn = json.loads((MODEL_DIR / "connectivity-audit.json").read_text(encoding="utf-8"))
        cls.mech = json.loads((MODEL_DIR / "mechanical-audit.json").read_text(encoding="utf-8"))
        cls.stock_aud = json.loads((MODEL_DIR / "stock-reference-audit.json").read_text(encoding="utf-8"))
        cls.reg = json.loads((MODEL_DIR / "unresolved-contact-register.json").read_text(encoding="utf-8"))
        cls.styling = json.loads((MODEL_DIR / "front-styling-study.json").read_text(encoding="utf-8"))
        cls.proc = json.loads((MODEL_DIR / "provisional-procurement-summary.json").read_text(encoding="utf-8"))

    def test_stock_reference_reconciles_1972_pieces(self):
        _, _, _, _, mario, _, sections = build_stock_reference()
        self.assertEqual(len(mario), 795)
        self.assertEqual(sum(len(v) for v in sections.values()), 1972)

    def test_build_ready_remains_false_without_physical_evidence(self):
        self.assertFalse(self.val["build_ready"])
        self.assertFalse(self.val["physical_assembly_validated"])
        self.assertFalse(self.val["physical_calibration_validated"])
        self.assertFalse(self.val["physical_driving_validated"])

    def test_scoped_cad_checks_and_swept_margins_pass(self):
        self.assertTrue(self.val["scoped_cad_checks_passed"])
        self.assertTrue(self.val["standalone_steering_fixture"]["standalone_fixture_passed"])
        self.assertEqual(self.val["standalone_steering_fixture"]["rack_z_drift_mm"], 0.0)
        self.assertEqual(self.val["standalone_steering_fixture"]["max_linkage_closure_error_mm"], 0.0)
        self.assertTrue(self.val["standalone_steering_fixture"]["pinion_to_rack_positive_mesh_passed"])
        self.assertGreater(self.val["standalone_steering_fixture"]["pinion_to_rack_tooth_overlap_mm"], 1.5)
        self.assertTrue(self.val["standalone_steering_fixture"]["all_dynamic_poses_clear"])
        self.assertTrue(self.val["shaft_coaxiality_and_motor_mounts"]["all_coaxial_and_seated"])
        self.assertTrue(self.val["ground_clearance"]["meets_10mm_nominal_clearance"])
        self.assertGreaterEqual(self.val["ground_clearance"]["body_and_chassis_minimum_mm"], 10.45)
        sw = self.val["front_wheel_swept_clearance"]
        self.assertEqual(sw["operating_range_crossing_count"], 0)
        self.assertEqual(sw["calibration_reserve_crossing_count"], 0)
        self.assertEqual(sw["tested_poses_total"], 33)
        self.assertTrue(sw["meets_recommended_margin"])
        self.assertGreaterEqual(sw["operating_min_distance_mm"], 2.5)
        self.assertGreaterEqual(sw["calibration_min_distance_mm"], 2.5)
        self.assertTrue(self.val["wheel_hubcap_clearance"]["flush_front_rear_hubcaps_clear_of_rims_and_tyres"])
        self.assertTrue(self.val["gear_mesh_and_wheel_rotation"]["all_gears_and_wheels_clear"])
        self.assertEqual(self.val["electronics_clearance"]["electronics_vs_mario_count"], 0)
        self.assertEqual(self.val["electronics_clearance"]["electronics_vs_bodywork_count"], 0)

    def test_zero_interferences_all_tiers_and_full_connectivity(self):
        # Zero interferences across ALL tiers (severe, moderate, grazing <= 0.4 mm, and containment)
        tiers = self.pen["interference_tiers"]
        self.assertEqual(tiers["severe_gt_1_5mm"], 0)
        self.assertEqual(tiers["moderate_0_4_to_1_5mm"], 0)
        self.assertEqual(tiers["grazing_le_0_4mm"], 0)
        self.assertEqual(tiers["total"], 0)
        self.assertEqual(self.pen["narrow_phase_containment_pairs"], 0)
        self.assertTrue(self.pen["clean_of_all_interferences"])

        # Single connected physical vehicle (0 floating bricks, 0 bad pins/axles/DOFs)
        pg = self.conn["physical_contact_graph"]
        self.assertTrue(pg["fully_physically_connected"])
        self.assertEqual(pg["component_count"], 1)
        self.assertEqual(pg["floating_brick_count"], 0)
        defects = self.conn.get("defects", {})
        self.assertEqual(defects.get("incorrectly_oriented_pins_count", 0), 0)
        self.assertEqual(defects.get("axles_outside_intended_bores_count", 0), 0)
        self.assertEqual(defects.get("unintended_degrees_of_freedom_count", 0), 0)

        # Bore-axis bearings & positive gear engagement
        self.assertTrue(self.mech["mechanical_audit_passed"])
        self.assertEqual(self.mech["shaft_bearings"]["failed_checks"], 0)
        self.assertEqual(self.mech["gear_engagement"]["failed_checks"], 0)

        # Stock-reference audit & regression register closure
        self.assertEqual(self.stock_aud["unresolved_stock_interferences_count"], 0)
        self.assertTrue(self.reg["zero_unresolved_interferences"])
        self.assertTrue(self.reg["m3_final_contact_accounting"]["every_raw_contact_explained"])

    def test_m3_positive_mesh_steering_and_independent_decorative_column(self):
        ssc = self.val["steering_system_and_column"]
        self.assertTrue(ssc["decorative_steering_column_independent"])
        self.assertTrue(ssc["pinion_to_rack_positive_mesh_passed"])
        self.assertGreater(ssc["pinion_to_rack_tooth_overlap_mm"], 1.5)
        self.assertTrue(ssc["symmetric_left_right_transfer"])
        self.assertGreater(ssc["hard_stop_equivalent_deg"], 28.0)

        # Rust physics-config uses actual M3 symmetric Option C steering_transfer (21 samples, strictly monotonic)
        st = self.phys["steering_transfer"]
        self.assertEqual(len(st["motor_rad"]), 21)
        self.assertAlmostEqual(st["hard_stops_motor_rad"][0], -st["hard_stops_motor_rad"][1], places=5)
        self.assertTrue(all(st["equivalent_rad"][i] < st["equivalent_rad"][i + 1] for i in range(20)))

    def test_wiring_and_electronics_service_access(self):
        w = self.val["wiring_and_service_access"]
        self.assertEqual(w["route_crossings_total"], 0)
        self.assertEqual(w["plug_crossings_total"], 0)
        self.assertTrue(w["all_service_access_passed"])
        pb = w["service_access"]["Power button external fingertip actuator (Mario seated)"]
        self.assertEqual(pb["as_assembled_obstructions"], [])
        usb = w["service_access"]["USB-C charging plug insertion and grip"]
        self.assertEqual(usb["after_removing_single_module_mario_and_seat_deck"], [])

    def test_donor_reconciliation_provisional_bom_and_manifest_consistency(self):
        self.assertTrue(self.rec["zero_double_allocations"])
        self.assertTrue(self.rec["mario_all_reconciled"])
        self.assertEqual(self.rec["mario_explicit_donor_pieces"], 795)
        self.assertTrue(self.rec["includes_88013_steering_motor"])
        self.assertEqual(self.rec["total_placements"], len(self.kart.flat()))
        self.assertEqual(self.manifest["exported_model_summary"]["total_cad_placements"], len(self.kart.flat()))

        # Provisional procurement package & valid importable BrickLink XML
        self.assertTrue(self.proc["zero_double_allocations"])
        self.assertIn("PROVISIONAL", self.proc["procurement_status"].upper())
        xml_path = MODEL_DIR / "bricklink-wanted-provisional.xml"
        self.assertTrue(xml_path.is_file())
        root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
        self.assertEqual(root.tag, "INVENTORY")
        self.assertGreater(len(root.findall("ITEM")), 20)

    def test_front_styling_study_and_fcl_conversion_guide(self):
        self.assertEqual(self.styling["selected_variant"], "hybrid")
        for key in ("alt_a", "alt_b", "hybrid"):
            v = self.styling["variants"][key]
            self.assertEqual(v["operating_swept_collisions"], 0)
            self.assertEqual(v["calibration_swept_collisions"], 0)
            self.assertTrue(v["meets_recommended_2_5mm_margin"])

        self.assertTrue(self.conv["starting_from_assembled_original_72037"])
        self.assertTrue(self.conv["all_m3_installs_fcl_clear"])
        self.assertTrue(self.conv["all_stage_prerequisites_satisfied"])
        self.assertTrue(self.conv["all_service_lifts_unobstructed"])
        self.assertGreaterEqual(len(self.conv["original_assembly_retention_map"]), 14)
        self.assertTrue((MODEL_DIR / "conversion-guide.md").is_file())

    def test_step_by_step_assembly_instructions_pdf_and_coverage(self):
        plan = build_plan(self.kart)
        self.assertGreaterEqual(len(plan), 50)
        non_mario = sum(len(v) for s, v in self.kart.sections.items() if s not in MARIO_SECTIONS)
        self.assertEqual(sum(len(new) for _, _, new, _ in plan), non_mario)
        pdf_path = MODEL_DIR / "72037-v5-m3-assembly.pdf"
        idx_path = MODEL_DIR / "construction-steps.json"
        self.assertTrue(pdf_path.is_file())
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        self.assertEqual(idx["total_steps"], len(plan))
        self.assertEqual(idx["non_mario_placements_covered"] + idx["stock_mario_placements"], len(self.kart.flat()))

    def test_mass_and_rust_driving_comparison(self):
        self.assertFalse(self.mass["measured"])
        self.assertGreater(self.mass["estimated_mass_kg"], 1.0)
        self.assertGreater(self.mass["estimated_lateral_tip_threshold_g"], 1.0)
        kart_run = next(r for r in self.drive["runs"] if r["name"] == "Integrated kart shared")
        self.assertEqual(kart_run["track_following"]["status"], "completed")
        self.assertGreaterEqual(kart_run["track_following"]["metrics"]["completed_laps"], 1.0)


if __name__ == "__main__":
    unittest.main()
