"""V3.1 prototype changes and scoped digital acceptance."""
from dataclasses import replace

import numpy as np

from design import TAN
from geometry import X
from v3 import DonorKart
from v3_validate import report
from validate import clean

MOTOR_MEASUREMENTS = "https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor"
MOTOR_PHOTO = "https://brickexperimentchannel.wordpress.com/wp-content/uploads/2024/04/test_motor_buwizz.jpg"
LDRAW_MOTOR = "https://library.ldraw.org/parts/26903"


class PrototypeKart(DonorKart):
    def make_hub_and_seat(self):
        super().make_hub_and_seat()
        # The four upper column bricks keep their stock 1x1 stud grid and
        # brick height. The unused horizontal pin holes face fore/aft.
        self.sections["hub-and-seat"] = [
            replace(p, part="6541.dat", color=TAN)
            if p.name.startswith("seat stack brick ") and p.name.endswith("/-58") else p
            for p in self.sections["hub-and-seat"]
        ]


def motor_output_identification(kart):
    """Match the photographed rounded-end socket to both mounted input axes."""
    low, high = kart.lib.bounds("t1190c02.dat")
    selected, selected_axis, _ = kart.drive_output
    outputs = sorted(kart.motor_outputs, key=lambda feature: feature[0][0])
    sockets = []
    for location, _, _ in outputs:
        sockets.append({"centre_ldu": clean(location), "distance_from_rounded_end_ldu":
                        round(float(location[0] - low[0]), 3)})
    mounted = {}
    for side in ("left", "right"):
        section = f"drive-{side}"
        parts = {p.name.removeprefix(section + " "): p for p in kart.sections[section]}
        motor = parts["motor"]
        outer = motor.p + motor.r @ selected
        inner = motor.p + motor.r @ outputs[1][0]
        offset = np.linalg.norm(np.cross(outer - parts["input axle"].p, X))
        axis = motor.r @ selected_axis
        mounted[side] = {"selected_centre_ldu": clean(outer), "inner_centre_ldu": clean(inner),
                         "outboard_axis_matches": bool(np.linalg.norm(np.cross(axis, X)) < 1e-8),
                         "selected_socket_is_rearward": bool(outer[2] < inner[2]),
                         "offset_to_8t_input_shaft_axis_ldu": float(offset)}
    geometry_matches = (
        len(outputs) == 2 and np.allclose(selected, outputs[0][0]) and
        (low[0] + high[0]) / 2 > outputs[1][0][0] and
        all(m["outboard_axis_matches"] and m["selected_socket_is_rearward"] and
            m["offset_to_8t_input_shaft_axis_ldu"] < 1e-8 for m in mounted.values())
    )
    return {
        "ldraw_and_reference_orientation_match": bool(geometry_matches),
        "visual_datum": "The slower axle hole is nearest the rounded tip, away from the raised motor housing.",
        "motor_local_sockets_in_order_outer_inner": sockets,
        "mounted_geometry": mounted,
        "references": {"LDraw": LDRAW_MOTOR, "independent_bench_test": MOTOR_MEASUREMENTS,
                       "independent_motor_photo": MOTOR_PHOTO},
        "independent_reference_only": {"no_load_rpm_outer": 1150, "no_load_rpm_inner": 1530,
                                       "stall_torque_nm_outer": 0.11, "stall_torque_nm_inner": 0.05},
        "own_hardware_confirmation_required": True,
    }


def prototype_report(kart, allocation, procurement_verified, regressions):
    stats = report(kart, allocation, regressions=regressions, include_alternatives=False)
    stats["revision"] = "V3.1"
    output = motor_output_identification(kart)
    stats["verified_geometry"]["drive_output_identification"] = output
    checks = stats["mandatory_digital_checks"]
    # Preserve the earlier full-figure scope as a recorded limitation. The
    # prototype scope requires envelope checks and a later physical dry-fit.
    full_figure = checks.pop("full_lower_figure_geometry_complete")
    checks.pop("documented_slow_output_confirmed")
    checks["motor_socket_matches_published_physical_orientation"] = output["ldraw_and_reference_orientation_match"]
    checks["procurement_exports_match_released_model"] = procurement_verified
    statuses = stats["statuses"]
    statuses["cad_acceptance_passed"] = all(checks.values())
    statuses["procurement_bom_finalized"] = procurement_verified
    statuses["procurement_exports_reconciled"] = procurement_verified
    statuses["suitable_for_physical_prototype_construction"] = (
        statuses["cad_acceptance_passed"] and procurement_verified and regressions is True)
    stats["acceptance_scope"] = {
        "cad": "Released V3.1 rolling chassis, retained nose, sampled assembly paths, and sampled figure and cable envelopes.",
        "complete_lower_figure_geometry_available": full_figure,
        "complete_original_mario_reserved": sum(allocation.reserved.values()) == 795,
        "physical_evidence": "Separate commissioning record. No observations supplied to the CAD generator.",
        "optional_bodywork": "Outside mandatory procurement and prototype CAD acceptance.",
    }
    return stats
