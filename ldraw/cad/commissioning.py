"""Vehicle-level physical commissioning checklist and machine-readable test record template."""
import json
from pathlib import Path


def export_vehicle_commissioning(kart, val_report: dict, out_dir: Path) -> dict:
    """Export commissioning-checklist.md and commissioning-record.template.json (build_ready remains false)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dim = val_report["dimensions_and_baseline"]
    gc = val_report["ground_clearance"]
    sw = val_report["front_wheel_swept_clearance"]
    fix = val_report["standalone_steering_fixture"]

    record_template = {
        "record_type": "LEGO 72037 RC Full-Vehicle Physical Commissioning Record",
        "release_stage": "M3.1 Prototype Release",
        "build_ready": False,
        "physical_assembly_validated": False,
        "physical_calibration_validated": False,
        "physical_driving_validated": False,
        "prerequisite_steering_fixture_bench_passed": False,
        "tester_metadata": {
            "date_utc": None,
            "builder": None,
            "buwizz_firmware_version": None,
            "buwizz_battery_voltage_v": None,
            "donor_72037_built_first": None,
        },
        "cad_reference_targets": {
            "wheelbase_mm": dim["wheelbase_mm"],
            "front_track_mm": dim["front_track_mm"],
            "rear_track_mm": dim["rear_track_mm"],
            "equivalent_steering_deg": dim["equivalent_steering_range_deg"],
            "motor_operating_deg": dim["motor_operating_deg"],
            "motor_hard_stop_deg": dim["motor_hard_stop_deg"],
            "hard_stop_equivalent_deg": dim["hard_stop_equivalent_deg"],
            "pinion_to_rack_overlap_mm": fix["pinion_to_rack_tooth_overlap_mm"],
            "overall_ground_clearance_mm": gc["minimum_mm"],
            "body_chassis_ground_clearance_mm": gc["body_and_chassis_minimum_mm"],
            "calibration_swept_min_clearance_mm": sw["calibration_min_distance_mm"],
        },
        "gate_1_standalone_steering_fixture": {
            "status": "OPEN",
            "fixture_record_completed": None,
            "measured_backlash_deg": None,
            "no_tooth_skip_at_stall": None,
            "notes": "",
        },
        "gate_2_donor_conversion_and_structural_assembly": {
            "status": "OPEN",
            "state_zero_disassembly_matched_chapter_0": None,
            "intact_shells_retained_without_damage": None,
            "all_7_body_to_chassis_interfaces_secure": None,
            "measured_wheelbase_mm": None,
            "measured_front_track_mm": None,
            "measured_rear_track_mm": None,
            "measured_min_ground_clearance_mm": None,
            "measured_total_mass_kg": None,
            "notes": "",
        },
        "gate_3_electronics_power_actuator_and_service_access": {
            "status": "OPEN",
            "power_actuator_press_force_acceptable_mario_seated": None,
            "power_actuator_tactile_click_and_clean_return": None,
            "power_actuator_downward_stop_prevents_overtravel": None,
            "power_actuator_retainer_prevents_fallout_inverted": None,
            "usb_c_single_module_seat_lift_unobstructed": None,
            "pf_pu_cable_flexibility_and_strain_relief_clear": None,
            "left_right_drive_direction_and_gearbox_smooth": None,
            "notes": "",
        },
        "gate_4_raised_wheel_steering_calibration": {
            "status": "OPEN",
            "conservative_15deg_check_clear": None,
            "full_25deg_motor_left_deg": None,
            "full_25deg_motor_right_deg": None,
            "hard_stop_contact_left_deg": None,
            "hard_stop_contact_right_deg": None,
            "tyre_clearance_to_fairings_at_full_lock_mm": None,
            "zero_rub_across_360deg_wheel_spin_at_lock": None,
            "notes": "",
        },
        "gate_5_low_speed_floor_commissioning": {
            "status": "OPEN",
            "surface_type": None,
            "straight_line_tracking_trim_deg": None,
            "measured_min_turn_radius_left_m": None,
            "measured_min_turn_radius_right_m": None,
            "flush_yellow_hubcaps_retained_under_drive": None,
            "quick_lift_seat_pan_retained_under_accel_brake": None,
            "zero_gear_skip_under_full_throttle_start": None,
            "ble_watchdog_stop_verified": None,
            "notes": "",
        },
    }

    checklist_md = [
        "# LEGO 72037 RC — Full-Vehicle Physical Commissioning Checklist",
        "",
        "> [!IMPORTANT]",
        "> **`build_ready = false`** until all five commissioning gates below pass on real hardware and measurements",
        "> are recorded in a filled copy of `commissioning-record.template.json`.",
        "",
        "## Gate 1 — Standalone Steering Fixture Prerequisite (`steering-fixture/`)",
        "",
        f"- [ ] Construct and bench-test the standalone {fix['fixture_placements']}-piece steering fixture using `steering-fixture/steering-fixture-assembly.pdf` and `steering-fixture/fixture-commissioning.md`.",
        f"- [ ] Confirm `+{fix['pinion_to_rack_tooth_overlap_mm']:.3f} mm` 8T:3743 engagement holds stall torque at `±{abs(fix['physical_hard_stop_motor_deg'][1]):.2f}°` shaft-keyed hard stops (`6536` arm vs `61332` pins on `32140` L-brackets at `Z=370`) without tooth skip or linkage toggle.",
        "- [ ] Record backlash and centering repeatability in `steering-fixture/fixture-commissioning-record.template.json`.",
        "",
        "## Gate 2 — State-Zero Disassembly & Full-Vehicle Mechanical Build (`72037-kart-assembly.pdf`)",
        "",
        "- [ ] Follow Chapter 0 (Stages D1–D7) to release stock fasteners FIRST and lift intact Mario, exhausts, hood, side pods, bumper/shoulders, rear engine, and seat backrest.",
        "- [ ] Complete the numbered build steps, including preassembling the BuWizz with all forks and docks and lifting it from below. Fit the plunger before capping the guides. Fit the bumper locks with the right side open and release both hood ball joints before removal. Verify all 7 body-to-chassis interfaces (hood towball hinge, bumper dual 5L lock axles, left/right pod L-beam + 15573 jumper mounts, 4-point jumper seat pan + donor #101/#102/#1066 backrest clips, rear engine transom bridge, symmetric twin exhaust manifolds).",
        f"- [ ] Measure physical dimensions against CAD targets: wheelbase `{dim['wheelbase_mm']:.1f} mm`, front track `{dim['front_track_mm']:.1f} mm`, rear track `{dim['rear_track_mm']:.1f} mm`, ground clearance `>= {gc['minimum_mm']:.1f} mm`.",
        "- [ ] Weigh the completed vehicle with Mario seated and record actual mass (CAD unmeasured estimate is in `mass-properties.json`).",
        "",
        "## Gate 3 — Electronics, Power-Button Actuator & Cable Strain Relief (`electronics-access-spec.json`)",
        "",
        "- [ ] With Mario seated, press the left-side yellow `3713` thumb pad: verify crisp tactile BuWizz click (~1.0–1.2 mm), clean self-return to `0.20 mm` rest gap, positive downward plunger drive via clamped dual collars, firm hard stop at `2.40 mm` on the dual stop collars, zero yaw twist on the 2-post `32140` guide, and positive upward stop on the top `32123b` retainers when inverted.",
        "- [ ] Lift the unified `mario-and-seat-deck` as one module and insert a physical USB-C charging cable cleanly without fouling surrounding bodywork.",
        "- [ ] Check the actual plug boots, available slack and cable restraint before replacing the seat. The closed `6536` holes do not clamp the cables. Keep the leads clear of the moving button bar and steering at both locks.",
        "- [ ] Lift the rear wheels off the bench and test independent left/right BuWizz drive motors at low PWM (`20% -> 50% -> 100%`) for smooth 3:1 mesh without rattle or bearing binding.",
        "",
        "## Gate 4 — Raised-Wheel Powered Steering Calibration (Never Exceed ±25° Commanded)",
        "",
        "- [ ] Begin calibration conservatively at **±15° equivalent** before stepping outward to **±25.0° equivalent** (`±92.22°` motor).",
        f"- [ ] Confirm the keyed `6536` stop arm reaches the stationary `61332` cradle pins near `±{abs(fix['physical_hard_stop_motor_deg'][1]):.2f}°` motor. Check gently before powering the steering.",
        f"- [ ] Spin both front wheels 360° at full left and full right lock and confirm clear visual tyre clearance to the M3.1 red/white nose fairings and side-pod leading edges (CAD minimum calibration margin: `{sw['calibration_min_distance_mm']:.2f} mm`).",
        "",
        "## Gate 5 — Low-Speed Floor Commissioning & Acceptance Sign-Off",
        "",
        "- [ ] Perform slow straight-line runs, figure-8 turns, and emergency-stop / BLE-watchdog dropouts on a smooth floor.",
        "- [ ] Verify flush yellow hubcaps stay seated, quick-lift Mario seat pan does not shift under braking/acceleration, and rear 3:1 gears do not skip under launch torque.",
        "- [ ] Measure actual left/right minimum turning radii, record all results in `commissioning-record.template.json`, and only then evaluate setting `build_ready = true`.",
        "",
    ]

    (out_dir / "commissioning-checklist.md").write_text("\n".join(checklist_md), encoding="utf-8")
    (out_dir / "commissioning-record.template.json").write_text(
        json.dumps(record_template, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "checklist_md": "commissioning-checklist.md",
        "record_template_json": "commissioning-record.template.json",
        "build_ready": False,
    }
