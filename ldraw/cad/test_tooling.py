"""Unit tests for CAD engineering tooling (mechanical audit, penetration calibration, LDCad snaps, instanced GLB, CLI)."""
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np

from ldraw.cad.audit import check_gear_engagement, check_shaft_bearings
from ldraw.cad.cli import build_parser
from ldraw.cad.geometry import I, Placement
from ldraw.cad.glb import write_glb_scene
from ldraw.cad.model import Kart
from ldraw.cad.paths import SHADOW
from ldraw.cad.penetration import (
    build_core_mesh_cache,
    check_straddle,
    expand_ldcad_grid,
    make_bvh,
    monotone_clear_depth_mm,
    parse_shadow_snaps,
)
from ldraw.cad.stock_audit import run_stock_reference_audit
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.validation_infra import shadow_library_record


class ToolingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kart = Kart()
        cls.lib = cls.kart.lib

    def test_stock_mario_cap_seats_on_its_pin_and_axle(self):
        _, parts, _, records, mario, cap, _ = build_stock_reference()
        pivot, pin, axle = (parts[i] for i in (1723, 1592, 1720))
        self.assertEqual(len(mario), 795)
        self.assertEqual(len(cap), 64)
        np.testing.assert_allclose(pivot.p, pin.p, atol=0.01)
        np.testing.assert_allclose(pivot.r[:, 0], pin.r[:, 0], atol=0.001)
        axis = axle.r[:, 0]
        for idx in (1719, 1721):
            brick = parts[idx]
            offset = brick.p + 10 * brick.r[:, 1] - axle.p
            length = float(offset @ axis)
            self.assertLess(float(np.linalg.norm(offset - length * axis)), 0.6)
            self.assertLess(abs(length) + 10, 29.5)
        self.assertEqual(parts[42].part, "e6523155_print.dat")
        self.assertEqual(parts[76].part, "e6540217_print.dat")
        self.assertEqual([records[i]["element_id"] for i in (42, 76)], ["6523155", "6540217"])

    def test_stock_overlap_gate_checks_the_shared_region(self):
        a = Placement("Stock bracket (#1)", "3001.dat", 0, np.zeros(3))
        b = Placement("Stock plate (#2)", "3001.dat", 0, np.array([20., 0., 0.]))
        new = Placement("New mount", "3005.dat", 0, np.array([-50., 0., 0.]))
        kart = SimpleNamespace(lib=self.lib, sections={"pod": [a, b, new]}, service_modules={})
        contact = {
            "ldraw_a": a.part, "ldraw_b": b.part, "part_a": a.name, "part_b": b.name,
            "section_a": "pod", "section_b": "pod", "penetration_mm": 4.0,
            "core_overlap_bounds_ldu": [[-20., 0., -20.], [40., 24., 20.]],
        }
        source = {"_stock_records_all": [contact]}
        result = run_stock_reference_audit(source, kart=kart, quiet=True)
        row, = result["non_mario_source_reconstruction_defects"]
        self.assertIn("pod::New mount", row["adjacent_new_parts"])
        self.assertEqual(row["overlap_bounds_clearance_to_adjacent_parts_mm"]["pod::New mount"], 8.0)
        self.assertTrue(result["stock_reference_audit_passed"])

        new.name = "New plate"
        new.p = np.array([0., 0., 0.])
        result = run_stock_reference_audit(source, kart=kart, quiet=True)
        self.assertFalse(result["stock_reference_audit_passed"])
        row, = result["non_mario_defects_requiring_interface_review"]
        self.assertEqual(row["new_parts_within_overlap_bounds"], ["pod::New plate"])

        result = run_stock_reference_audit(
            {"stock_internal_unchanged_summary": {"top_15": [contact]}}, kart=kart, quiet=True,
        )
        self.assertFalse(result["stock_reference_audit_passed"])

    def test_mechanical_audit_checks_real_bore_axes_and_gear_interlock(self):
        bearings = check_shaft_bearings(self.kart)
        self.assertTrue(bearings["all_bearings_valid"])
        self.assertEqual(bearings["failed_checks"], 0)
        by_pair = {(c["shaft"], c["support"]): c for c in bearings["checks"]}
        # Validated rear 3:1 drive gearboxes, front kingpins & M3 6541 steering pinion bearings must pass
        self.assertTrue(by_pair[("drive-left wheel axle", "drive-left bearing rail 160")]["pass"])
        self.assertTrue(by_pair[("drive-right input axle", "drive-right bearing rail 200")]["pass"])
        self.assertTrue(by_pair[("left kingpin", "left end bearing -20")]["pass"])
        self.assertTrue(by_pair[("right kingpin", "right end bearing 20")]["pass"])
        self.assertTrue(by_pair[("steering primary shaft", "pinion front bearing brick")]["pass"])
        self.assertTrue(by_pair[("steering primary shaft", "pinion rear bearing brick")]["pass"])

        # Gear engagement must prove positive radial tooth interlock (>1.5 mm) on BOTH rear 3:1 & steering 8T:3743 rack!
        gears = check_gear_engagement(self.kart)
        self.assertTrue(gears["all_gears_engaged"])
        g_by_name = {c["pair"]: c for c in gears["checks"]}
        self.assertTrue(g_by_name["drive-left 8T:24T gearbox"]["pass"])
        self.assertGreater(g_by_name["drive-left 8T:24T gearbox"]["radial_tooth_overlap_mm"], 1.5)
        self.assertTrue(g_by_name["drive-right 8T:24T gearbox"]["pass"])
        self.assertGreater(g_by_name["drive-right 8T:24T gearbox"]["radial_tooth_overlap_mm"], 1.5)
        self.assertTrue(g_by_name["steering 8T pinion to 3743 rack"]["pass"])
        self.assertGreater(g_by_name["steering 8T pinion to 3743 rack"]["radial_tooth_overlap_mm"], 1.5)
        # Must serialize cleanly to JSON without NumPy scalar errors
        self.assertIsInstance(json.dumps({"b": bearings, "g": gears}), str)

    def test_penetration_depth_calibration_on_lego_bricks(self):
        core = build_core_mesh_cache(self.lib)
        m3001 = core("3001.dat")

        def measure(pos_b):
            wa = m3001
            wb = m3001 + np.array(pos_b, float)
            oa, ob = make_bvh(wa), make_bvh(wb)
            hit, _ = check_straddle(wa, wb, oa, ob)
            if not hit:
                return 0.0
            loa, hia = wa.reshape(-1, 3).min(0), wa.reshape(-1, 3).max(0)
            lob, hib = wb.reshape(-1, 3).min(0), wb.reshape(-1, 3).max(0)
            ov = np.maximum(0.0, np.minimum(hia, hib) - np.maximum(loa, lob))
            depth_mm, _ = monotone_clear_depth_mm(wa, wb, oa, ob, I, I, ov)
            return depth_mm

        # Legal stacked stud-on-antistud and legal flush side-by-side contact must both measure 0.0 mm
        self.assertEqual(measure([0.0, -24.0, 0.0]), 0.0)
        self.assertEqual(measure([80.0, 0.0, 0.0]), 0.0)
        # Illegal 2.0 mm (5 LDU) and 8.0 mm (20 LDU) overlaps must not be under-reported by hollow cavities
        d2 = measure([75.0, 0.0, 0.0])
        d8 = measure([60.0, 0.0, 0.0])
        self.assertGreater(d2, 1.5)
        self.assertLess(d2, 2.5)
        self.assertGreater(d8, 7.2)
        self.assertLess(d8, 8.6)

    def test_ldcad_shadow_grid_snap_parsing_and_provenance(self):
        g2 = expand_ldcad_grid("1 C 2 0 20")
        self.assertEqual(len(g2), 2)
        self.assertAlmostEqual(float(g2[0][2]), -10.0)
        self.assertAlmostEqual(float(g2[1][2]), +10.0)
        g8 = expand_ldcad_grid("C 4 C 2 20 20")
        self.assertEqual(len(g8), 8)
        if SHADOW.is_dir():
            snaps_beam = parse_shadow_snaps(self.lib, "43857.dat", shadow_root=SHADOW)
            snaps_pin = parse_shadow_snaps(self.lib, "61332.dat", shadow_root=SHADOW)
            self.assertTrue(any(g == "F" for g, _, _ in snaps_beam))
            self.assertTrue(any(g == "M" for g, _, _ in snaps_pin))
            rec = shadow_library_record(self.lib, self.kart.flat(0.0), shadow_root=SHADOW)
            self.assertTrue(rec["installed"])
            self.assertGreater(rec["coverage"]["direct_shadow_coverage_pct"], 50.0)

    def test_instanced_glb_deduplication_and_gltf_header(self):
        p1 = Placement("brick A", "3001.dat", 4, np.array([0.0, 0.0, 0.0]), I)
        p2 = Placement("brick B", "3001.dat", 4, np.array([80.0, 0.0, 0.0]), I)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "test.glb"
            info = write_glb_scene(out, self.lib, [("TestGroup", {"bricks": [p1, p2]}, 0.0, 24.0, 0.0)])
            # Both identical bricks must share exactly 1 instanced glTF mesh
            self.assertEqual(info["unique_meshes"], 1)
            raw = out.read_bytes()
            magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
            self.assertEqual(magic, b"glTF")
            self.assertEqual(version, 2)
            self.assertEqual(total_len, len(raw))
            jlen, jtype = struct.unpack_from("<I4s", raw, 12)
            self.assertEqual(jtype, b"JSON")
            doc = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
            self.assertEqual(len(doc["meshes"]), 1)
            self.assertTrue(all(m["doubleSided"] for m in doc["materials"]))

    def test_cli_parser_subcommands(self):
        parser = build_parser()
        for argv in (
            ["setup"],
            ["status"],
            ["check", "--fast"],
            ["report", "--models-3d", "--no-render"],
            ["3d"],
            ["instructions"],
            ["test", "--python-only"],
        ):
            ns = parser.parse_args(argv)
            self.assertTrue(callable(ns.func))


if __name__ == "__main__":
    unittest.main()
