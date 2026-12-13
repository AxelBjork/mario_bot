"""Automated unit tests for LEGO 72037 RC V5 M3.1 prototype release corrections & verification."""
import csv
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from ldraw.cad.kart_instructions import PDF_NAME, STEPPED_MPD_NAME
from ldraw.cad.kart_steps import MARIO_SECTIONS, build_plan
from ldraw.cad.paths import source_tree_sha256
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.model import Kart


MODEL_DIR = Path("models/kart") if (Path("models/kart") / "validation.json").is_file() else Path("build/kart")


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

        # Single connected physical vehicle + Category A/B/C/D verified LEGO snap closure
        pg = self.conn["physical_contact_graph"]
        self.assertTrue(pg["fully_physically_connected"])
        self.assertEqual(pg["component_count"], 1)
        self.assertEqual(pg["floating_brick_count"], 0)
        cc = self.conn["connectivity_classification"]
        self.assertEqual(cc["category_d_new_part_defects_count"], 0)
        self.assertTrue(cc["category_d_resolved"])
        self.assertEqual(cc["category_c_interfaces_verified"], "7/7")
        for asm, info in cc["category_c_body_to_chassis_interfaces"].items():
            self.assertTrue(info["verified"], f"Interface {asm} not snap-verified")
        defects = self.conn["mechanical_connectivity_defects"]
        self.assertEqual(defects["incorrectly_oriented_pins_count"], 0)
        self.assertEqual(defects["axles_outside_intended_bores_count"], 0)
        self.assertEqual(defects["axles_inserted_too_deeply_count"], 0)
        self.assertEqual(defects["insufficient_axle_engagement_count"], 0)
        self.assertEqual(defects["unsupported_shafts_count"], 0)
        self.assertEqual(defects["unintended_degrees_of_freedom_count"], 0)

        # Bore-axis bearings & positive gear engagement
        self.assertTrue(self.mech["mechanical_audit_passed"])
        self.assertEqual(self.mech["shaft_bearings"]["failed_checks"], 0)
        self.assertEqual(self.mech["gear_engagement"]["failed_checks"], 0)

        # Stock-reference geometry and contact accounting
        self.assertTrue(self.stock_aud["stock_reference_audit_passed"])
        self.assertEqual(self.stock_aud["unresolved_stock_interferences_count"], 0)
        self.assertEqual(self.stock_aud["non_mario_defects_invalidating_new_mounting_or_removal_count"], 0)
        self.assertTrue(self.reg["zero_unresolved_interferences"])
        self.assertTrue(self.reg["m3_final_contact_accounting"]["every_raw_contact_explained"])

    def test_m3_positive_mesh_steering_and_independent_decorative_column(self):
        ssc = self.val["steering_system_and_column"]
        fix = self.val["standalone_steering_fixture"]
        self.assertTrue(ssc["decorative_steering_column_independent"])
        self.assertTrue(ssc["pinion_to_rack_positive_mesh_passed"])
        self.assertGreater(ssc["pinion_to_rack_tooth_overlap_mm"], 1.5)
        self.assertTrue(ssc["symmetric_left_right_transfer"])
        self.assertGreater(ssc["hard_stop_equivalent_deg"], 26.0)
        self.assertTrue(fix["physical_hard_stop_verified_before_toggle"])
        self.assertGreater(fix["toggle_margin_at_physical_stop_ldu"], 1.5)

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
        ea = json.loads((MODEL_DIR / "electronics-access-spec.json").read_text(encoding="utf-8"))
        cg = ea["power_button_actuator"]["contact_and_travel_geometry"]
        self.assertAlmostEqual(cg["nominal_rest_gap_above_dome_mm"], 0.20, places=2)
        self.assertAlmostEqual(cg["positive_downward_hard_stop_travel_mm"], 2.40, places=2)
        self.assertAlmostEqual(cg["positive_upward_retention_travel_mm"], 1.20, places=2)
        self.assertFalse(ea["open_physical_tests"]["physical_actuation_force_and_tactile_click_tested"])

    def test_donor_reconciliation_provisional_bom_and_manifest_consistency(self):
        self.assertTrue(self.rec["zero_double_allocations"])
        self.assertTrue(self.rec["mario_all_reconciled"])
        self.assertEqual(self.rec["mario_explicit_donor_pieces"], 795)
        self.assertTrue(self.rec["includes_88013_steering_motor"])
        self.assertEqual(self.rec["total_placements"], len(self.kart.flat()))
        self.assertEqual(self.manifest["exported_model_summary"]["total_cad_placements"], len(self.kart.flat()))

        # Strict source-tree SHA-256 consistency: manifest == review.md == live ldraw/cad/
        live_sha, _ = source_tree_sha256()
        self.assertEqual(self.manifest["cad_source_sha256"], live_sha)
        review_text = (MODEL_DIR / "review.md").read_text(encoding="utf-8")
        self.assertIn(self.manifest["cad_source_sha256"], review_text)

        # Prototype procurement package, placement ledger, M3-to-M3.1 delta & BrickLink XML
        self.assertTrue(self.proc["zero_double_allocations"])
        self.assertTrue((MODEL_DIR / "provisional-bom-all.csv").is_file())
        self.assertTrue((MODEL_DIR / "procurement-delta.csv").is_file())
        self.assertTrue((MODEL_DIR / "procurement-delta.json").is_file())
        ledger_path = MODEL_DIR / "donor-allocation-ledger.csv"
        self.assertTrue(ledger_path.is_file())
        with ledger_path.open(encoding="utf-8") as fh:
            ledger_rows = list(csv.DictReader(fh))
        self.assertEqual(len(ledger_rows), len(self.kart.flat()))
        xml_path = MODEL_DIR / "bricklink-wanted-provisional.xml"
        self.assertTrue(xml_path.is_file())
        root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
        self.assertEqual(root.tag, "INVENTORY")
        self.assertGreater(len(root.findall("ITEM")), 20)
        # Check consolidated catalog IDs and flexible color for concealed fasteners.
        xml_items = root.findall("ITEM")
        xml_keys = [(el.findtext("ITEMID"), el.findtext("COLOR")) for el in xml_items]
        self.assertEqual(len(xml_keys), len(set(xml_keys)), "Duplicate lots in bricklink-wanted-provisional.xml")
        self.assertFalse(any(el.findtext("ITEMID") == "4032a" for el in xml_items), "Invalid BrickLink ID 4032a in kart XML")
        pins_89678 = [row for row in ledger_rows if row["ldraw_part"] == "89678.dat"]
        self.assertGreaterEqual(len(pins_89678), 25)
        self.assertTrue(all(row["visible_exact_color_required"] == "False" for row in pins_89678))
        xml_89678 = [el for el in xml_items if el.findtext("ITEMID") == "89678"]
        self.assertEqual(len(xml_89678), 1)
        self.assertIsNone(xml_89678[0].find("COLOR"))
        self.assertEqual(int(xml_89678[0].findtext("MINQTY")),
                         sum(row["source"] == "additional_lego" for row in pins_89678))
        self.assertEqual(self.rec["additional_lego_pieces_total"], self.proc["additional_lego_total_pieces"])
        self.assertEqual(self.rec["donor_72037_total_used"], self.proc["donor_72037_total_used"])

    def test_standalone_steering_fixture_package_and_commissioning_files(self):
        fix_dir = MODEL_DIR / "steering-fixture"
        pkg = json.loads((fix_dir / "fixture-package-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["piece_count"], self.val["standalone_steering_fixture"]["fixture_placements"])
        self.assertTrue(pkg["fixture_passed_digital_validation"])
        self.assertFalse(pkg["fixture_bench_passed"])
        fix_xml = ET.fromstring((fix_dir / "fixture-bricklink-wanted.xml").read_text(encoding="utf-8"))
        fix_keys = [(el.findtext("ITEMID"), el.findtext("COLOR")) for el in fix_xml.findall("ITEM")]
        self.assertEqual(len(fix_keys), len(set(fix_keys)), "Duplicate lots in fixture-bricklink-wanted.xml")
        self.assertFalse(any(k[0] == "4032a" for k in fix_keys), "Invalid BrickLink ID 4032a in fixture XML")
        for fn in (
            "steering-fixture.mpd",
            "fixture-bom.csv",
            "fixture-donor-allocation.csv",
            "fixture-electronics.csv",
            "fixture-bricklink-wanted.xml",
            "fixture-commissioning.md",
            "fixture-commissioning-record.template.json",
            "steering-fixture-assembly.pdf",
        ):
            self.assertTrue((fix_dir / fn).is_file(), f"Missing fixture file {fn}")
        self.assertTrue((fix_dir / "steering-fixture-assembly.pdf").read_bytes().startswith(b"%PDF-"))
        self.assertTrue((MODEL_DIR / "commissioning-checklist.md").is_file())
        comm_rec = json.loads((MODEL_DIR / "commissioning-record.template.json").read_text(encoding="utf-8"))
        self.assertFalse(comm_rec["build_ready"])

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
        pdf_path = MODEL_DIR / PDF_NAME
        idx_path = MODEL_DIR / "construction-steps.json"
        self.assertTrue(pdf_path.is_file())
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        self.assertEqual(idx["total_steps"], len(plan))
        self.assertEqual(idx["disassembly_pages"], 7)
        self.assertEqual(idx["non_mario_placements_covered"] + idx["stock_mario_placements"], len(self.kart.flat()))
        mpd_path = MODEL_DIR / STEPPED_MPD_NAME
        self.assertTrue(mpd_path.is_file())
        mpd_text = mpd_path.read_text(encoding="utf-8")
        self.assertIn("0 STEP", mpd_text)
        self.assertIn("0 ROTSTEP ", mpd_text)

    def test_mass_and_rust_driving_comparison(self):
        self.assertFalse(self.mass["measured"])
        self.assertGreater(self.mass["estimated_mass_kg"], 1.0)
        self.assertGreater(self.mass["estimated_lateral_tip_threshold_g"], 1.0)
        kart_run = next(r for r in self.drive["runs"] if r["name"] == "Integrated kart shared")
        self.assertEqual(kart_run["track_following"]["status"], "completed")
        self.assertGreaterEqual(kart_run["track_following"]["metrics"]["completed_laps"], 1.0)

    def test_positive_mechanical_trail_steering_geometry(self):
        from ldraw.cad.steering import KINGPIN_Z_LDU, MECHANICAL_TRAIL_MM, WHEEL_Z_LDU
        self.assertEqual(KINGPIN_Z_LDU, 500.0)
        self.assertEqual(WHEEL_Z_LDU, 480.0)
        self.assertEqual(MECHANICAL_TRAIL_MM, 8.0)
        fix = self.val["standalone_steering_fixture"]
        self.assertEqual(fix["mechanical_trail_mm"], 8.0)
        self.assertGreater(fix["kingpin_z_ldu"], fix["wheel_z_ldu"])
        sw = self.val["front_wheel_swept_clearance"]
        self.assertGreaterEqual(sw["operating_min_distance_mm"], 12.0)
        self.assertGreaterEqual(sw["calibration_min_distance_mm"], 11.5)

    def test_display_and_commissioning_stand_and_combined_inventory(self):
        stand_dir = MODEL_DIR / "stand"
        val_p = stand_dir / "stand-validation.json"
        rec_p = stand_dir / "combined-inventory-reconciliation.json"
        self.assertTrue(val_p.is_file(), "Missing stand-validation.json")
        self.assertTrue(rec_p.is_file(), "Missing combined-inventory-reconciliation.json")
        self.assertTrue((stand_dir / "72037-kart-stand.mpd").is_file())
        self.assertTrue((stand_dir / "72037-kart-stand-assembly.pdf").read_bytes().startswith(b"%PDF-"))
        sval = json.loads(val_p.read_text(encoding="utf-8"))
        self.assertTrue(sval["stand_cad_validation_passed"])
        self.assertFalse(sval["physical_stability_and_motor_reaction_tested"])
        sa = sval["stand_alone_audit"]
        self.assertEqual(sa["interferences_all_tiers"], 0)
        self.assertEqual(sa["physical_components"], 1)
        self.assertEqual(sa["verified_snap_components"], 1)
        self.assertEqual(sa["floating_parts"], 0)
        ki = sval["kart_integration_audit"]
        self.assertEqual(ki["unwanted_overlaps"], 0)
        self.assertEqual(ki["prohibited_body_or_electronics_contacts"], 0)
        self.assertGreaterEqual(ki["buwizz_hub_bottom_clearance_mm"], 3.0)
        self.assertGreaterEqual(ki["front_tyre_table_clearance_mm"], 10.0)
        self.assertGreaterEqual(ki["rear_tyre_table_clearance_mm"], 10.0)
        self.assertEqual(ki["dynamic_steering_and_wheel_spin_clashes"], 0)
        self.assertEqual(ki["vertical_lift_path_clashes"], 0)
        self.assertTrue(sval["digital_stability_estimates"]["with_mario"]["cg_strictly_inside_footprint"])
        self.assertTrue(sval["digital_stability_estimates"]["without_mario"]["cg_strictly_inside_footprint"])

        crec = json.loads(rec_p.read_text(encoding="utf-8"))
        self.assertEqual(crec["procurement_authority"]["ordered_pieces_available"], 570)
        ic = crec["integrity_checks"]
        self.assertTrue(ic["reconciliation_passed"])
        self.assertTrue(ic["zero_unfulfilled_requirements"])
        self.assertTrue(ic["zero_double_allocations"])
        self.assertLessEqual(crec["allocations"]["combined_ordered_used"], 570)
        self.assertGreater(crec["allocations"]["remaining_ordered_contingency_spares"], 0)


if __name__ == "__main__":
    unittest.main()
