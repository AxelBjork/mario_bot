"""Regressions for the frozen prototype interfaces and purchase release."""
from pathlib import Path
import tempfile
import unittest

from ldraw.cad.export import export_models
from ldraw.cad.paths import LIBRARY
from ldraw.cad.geometry import Library
from ldraw.cad.inventory import Allocation
from ldraw.cad.prototype_checks import DonorInspection
from ldraw.cad.prototype import PrototypeKart, motor_output_identification
from ldraw.cad.procurement import read_csv, reconcile_procurement, release_purchasing


class PrototypeReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = Library(LIBRARY)

    def test_donor_seat_bricks_keep_both_stud_connections(self):
        release = PrototypeKart(self.library)
        names = {f"seat stack brick {side}/{z}/-58" for side in (-1, 1) for z in (240, 300)}
        parts = {p.name: p for p in release.flat()}
        self.assertTrue(all(parts[name].part == "6541.dat" for name in names))
        self.assertEqual(release.steer_limit, 22)
        self.assertEqual(release.spur_teeth, (8, 24))
        self.assertEqual(release.rear_bearings, (160, 200, 220))
        seats = DonorInspection(release).stud_mates()
        for name in names:
            self.assertEqual([row["studs"] for row in seats if name in (row["lower"], row["upper"])],
                             [1, 1], name)

    def test_outer_output_is_both_rearward_and_coaxial(self):
        output = motor_output_identification(PrototypeKart(self.library))
        self.assertTrue(output["ldraw_and_reference_orientation_match"])
        self.assertTrue(output["own_hardware_confirmation_required"])
        self.assertEqual([s["centre_ldu"][0] for s in output["motor_local_sockets_in_order_outer_inner"]],
                         [-40, 0])
        for mounted in output["mounted_geometry"].values():
            self.assertTrue(mounted["selected_socket_is_rearward"])
            self.assertLess(mounted["offset_to_8t_input_shaft_axis_ldu"], 1e-8)

    def test_release_procurement_and_tampered_export(self):
        release = PrototypeKart(self.library)
        allocated = Allocation(release)
        counts = allocated.metrics()
        self.assertEqual(counts["mechanical_lego_pieces"], 167)
        self.assertEqual(counts["bricklink_purchase_lines"], 22)
        self.assertEqual(counts["donor_reused"] - 795, 97)
        self.assertEqual(sum(allocated.reserved.values()), 795)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            allocated.export(out)
            export_models(release, out)
            release_purchasing(out)
            self.assertTrue(reconcile_procurement(out, allocated))
            mandatory = read_csv(out / "additional-parts.csv")
            self.assertTrue({"10928", "3648"} <= {r["bricklink_part"] for r in mandatory})
            self.assertFalse({"69778", "87761", "88013-1", "3005"} &
                             {r["bricklink_part"] for r in mandatory})
            motors = [r for r in read_csv(out / "electronics.csv") if r["purchase_id"] == "88013-1"]
            self.assertEqual([r["quantity"] for r in motors], ["1"])
            xml = out / "bricklink-wanted.xml"
            xml.write_text(xml.read_text().replace("<MINQTY>2</MINQTY>", "<MINQTY>3</MINQTY>", 1))
            with self.assertRaisesRegex(ValueError, "XML disagrees"):
                reconcile_procurement(out, allocated)
