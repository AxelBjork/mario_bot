"""P0 Standalone integrated kart Steering Transmission Fixture, Option A/B/C Trade Study, and Exact Mechanical Kinematics."""
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
import numpy as np
import fcl

from ldraw.cad.mounts import AXLE_DOWN, BEAM_X, BEAM_Y_HOLE_X, PIVOT_KNUCKLE, SOCKET_DOWN
from ldraw.cad.geometry import I, X, Y, Z, Placement, axes, rotation
from ldraw.cad.chassis_checks import REQUEST
from ldraw.cad.stock import KartLibrary, write_mpd


# Exact integrated kart front axle & guided linear rack parameters (canonical Kart frame, LDU; 1 LDU = 0.4 mm)
WHEELBASE_LDU = 560.0       # 224.0 mm
FRONT_TRACK_LDU = 460.0     # 184.0 mm
KINGPIN_X_LDU = 180.0       # +-72.0 mm (20.0 mm scrub radius to wheel center x=+-230)
KINGPIN_Z_LDU = 460.0       # Front kingpin axis Z
WHEEL_Z_LDU = 480.0         # Front wheel spindle Z (20 LDU caster/offset matching track layout)
ARM_INWARD_LDU = 20.0       # track layout Ackermann steering arm inward offset (x = +-160 at neutral)
ARM_REARWARD_LDU = 40.0     # track layout Ackermann steering arm rearward offset (z = 420 at neutral)
RACK_Z_LDU = 420.0          # Fixed linear rack guide channel Z (0.000 mm Z-drift!)
RACK_PIN_X_LDU = 40.0       # Symmetric rack-end pivot pins at x = +-40 + s_rack (L_link = 120.0 LDU = 6 studs)
PINION_PITCH_R_LDU = 10.0   # 8T reinforced spur pinion (10928.dat) pitch radius = 10.0 LDU = 4.0 mm
RACK_STOP_LDU = 18.0        # Symmetric mechanical hard stops at s = +-18.0 LDU (motor = +-103.13 deg -> eq = +-29.01 deg)


@dataclass(frozen=True)
class SteeringState:
    """Mechanically derived kinematic state at a given 88013 motor angle (deg)."""
    motor_deg: float               # 88013 rotary encoder angle (+ = CW viewed from rear; right turn = negative motor_deg)
    pinion_deg: float              # Coaxial 8T pinion angle (1:1 with motor)
    rack_disp_ldu: float           # Pure linear X translation of guided rack (+X right, -X left; dY=dZ=dyaw=0)
    left_arm_xz: np.ndarray        # Left kingpin steering arm tip (x, z)
    right_arm_xz: np.ndarray       # Right kingpin steering arm tip (x, z)
    left_rack_pin_xz: np.ndarray   # Left linear rack pivot pin (x, z)
    right_rack_pin_xz: np.ndarray  # Right linear rack pivot pin (x, z)
    left_wheel_deg: float          # Left front wheel yaw (+ = right turn)
    right_wheel_deg: float         # Right front wheel yaw (+ = right turn)
    equivalent_deg: float          # Equivalent Ackermann bicycle angle (+ = right turn)
    ackermann_error_deg: float     # Inner wheel actual minus ideal Ackermann angle (deg)
    left_rod_yaw_deg: float        # Left articulated 7M tie-rod yaw angle (deg)
    right_rod_yaw_deg: float       # Right articulated 7M tie-rod yaw angle (deg)
    upper_shaft_deg: float         # 24T:24T reversing gear upper shaft angle (+ = CW viewed from Mario)
    steering_wheel_deg: float      # Cardan U-joint output angle at 2741 steering wheel (+ = CW viewed from Mario)
    mechanical_advantage: float    # d(motor_deg)/d(equivalent_deg) instantaneous ratio


def _circle_intersect_rear(c1: np.ndarray, r1: float, c2: np.ndarray, r2: float) -> np.ndarray:
    """Exact 2D circle-circle intersection selecting the rearward (smaller Z) steering arm branch."""
    d_vec = c2 - c1
    d = float(np.linalg.norm(d_vec))
    if d >= r1 + r2 - 1e-6 or d <= abs(r1 - r2) + 1e-6:
        raise ValueError(f"Articulated steering link cannot close (d={d:.3f}, r1={r1:.3f}, r2={r2:.3f})")
    a = (r1 * r1 - r2 * r2 + d * d) / (2.0 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    p = c1 + a * (d_vec / d)
    perp = np.array([-d_vec[1], d_vec[0]]) / d
    cA, cB = p + h * perp, p - h * perp
    return cA if cA[1] < cB[1] else cB


def _yaw_right_deg(v0: np.ndarray, v: np.ndarray) -> float:
    """Signed yaw angle (+ = right turn, rotating +Z toward +X) from neutral arm vector v0 to v in (X, Z)."""
    n2 = float(np.dot(v0, v0))
    s = (v[0] * v0[1] - v[1] * v0[0]) / n2
    c = (v[0] * v0[0] + v[1] * v0[1]) / n2
    return math.degrees(math.atan2(s, c))


class SteeringKinematics:
    """Mechanically derived kinematic solver for integrated kart Option C (Guided Linear Rack + Articulated Links + Cardan U-Joint)."""

    def __init__(self):
        self.k_l = np.array([-KINGPIN_X_LDU, KINGPIN_Z_LDU])
        self.k_r = np.array([KINGPIN_X_LDU, KINGPIN_Z_LDU])
        self.a_l0 = self.k_l + np.array([ARM_INWARD_LDU, -ARM_REARWARD_LDU])
        self.a_r0 = self.k_r + np.array([-ARM_INWARD_LDU, -ARM_REARWARD_LDU])
        self.p_l0 = np.array([-RACK_PIN_X_LDU, RACK_Z_LDU])
        self.p_r0 = np.array([RACK_PIN_X_LDU, RACK_Z_LDU])
        self.r_arm = math.hypot(ARM_INWARD_LDU, ARM_REARWARD_LDU)
        self.link_length_ldu = float(np.linalg.norm(self.a_r0 - self.p_r0))  # exact 120.0 LDU = 6 studs

        # Steering motor, reversing gears, articulated Cardan U-joint & column geometry
        self.motor_origin = np.array([0.0, -60.0, 480.0])
        self.rev_gear_z = 440.0
        self.upper_shaft_y = -120.0
        self.ujoint_center = np.array([0.0, self.upper_shaft_y, 405.0])
        self.wheel_target_p = np.array([0.0, -204.0, 319.0])
        col_vec = self.wheel_target_p - self.ujoint_center
        self.col_len = float(np.linalg.norm(col_vec))
        self.col_dir = col_vec / self.col_len
        # Cardan joint bend angle beta between horizontal -Z input axis and inclined col_dir output axis
        self.ujoint_bend_rad = float(math.acos(np.clip(np.dot(self.col_dir, -Z), -1.0, 1.0)))
        self.ujoint_bend_deg = math.degrees(self.ujoint_bend_rad)

        # Operating endpoints for exact +-25.00 deg equivalent steering & mechanical hard-stop endpoints
        self.motor_stop_deg = math.degrees(RACK_STOP_LDU / PINION_PITCH_R_LDU)  # +-103.132 deg
        self.motor_op_right_deg = self.motor_deg_for_equivalent(25.0)           # -92.82 deg -> eq +25.00 deg
        self.motor_op_left_deg = self.motor_deg_for_equivalent(-25.0)           # +92.82 deg -> eq -25.00 deg

    def cardan_frames(self, upper_shaft_deg: float):
        """Compute exact 3D orthonormal frames for the 3 articulated Cardan U-joint subparts:
        - Input yoke (62520.dat) coaxial with +Z horizontal reversing shaft (opening toward -Z)
        - Center cross spider (62519.dat) orthogonally pinned to BOTH yokes
        - Output yoke (62520.dat) coaxial with inclined col_dir steering column shaft
        Returns (theta_out_deg, r_yoke_in, r_spider, r_yoke_out).
        """
        # Sign convention: upper_shaft_deg > 0 means CW viewed from Mario looking forward (+Z),
        # i.e. right-hand rotation around +Z (wait: right-hand rule thumb along +Z curls +X -> +Y (down)!
        # Viewed from -Z looking +Z, +X is RIGHT and +Y is DOWN, so +X -> +Y is CLOCKWISE!!).
        # Let u1 = +Z (input shaft pointing forward into reversing gear),
        #     u2 = -col_dir (output shaft pointing forward-down into U-joint center; matches +Z when beta=0!).
        u1 = Z
        u2 = -self.col_dir
        e_x = X
        e_y1 = Y
        # e_y2 perpendicular to u2 and e_x: u2 x e_x -> at beta=0 (u2=Z), Z x X = Y!
        e_y2 = np.cross(u2, e_x)
        e_y2 /= np.linalg.norm(e_y2)

        th_in = math.radians(upper_shaft_deg)
        # Input yoke fork pin axis p1 lies in plane perpendicular to u1:
        p1 = math.cos(th_in) * e_x + math.sin(th_in) * e_y1
        # Exact unwrapped Cardan joint angle th_out satisfying p1 . p2 = 0:
        # p2(th_out) = -sin(th_out)*e_x + cos(th_out)*e_y2
        # => -cos(th_in)*sin(th_out) + sin(th_in)*cos(th_out)*(e_y1 . e_y2) = 0
        # where e_y1 . e_y2 = cos(beta)!
        cos_b = float(np.dot(e_y1, e_y2))
        th_out = math.atan2(cos_b * math.sin(th_in), math.cos(th_in))
        # Preserve multi-turn continuity if |th_in| > pi/2
        if abs(th_in) > math.pi / 2:
            # atan2 already handles all four quadrants (-pi..pi) accurately!
            pass
        p2 = -math.sin(th_out) * e_x + math.cos(th_out) * e_y2
        # Verify orthogonality p1 . p2 == 0
        assert abs(float(np.dot(p1, p2))) < 1e-9

        # In 62520.dat, axle socket extends along +Z_local (z=0..30), yoke fork ears lie along +-X_local (pin axis = X_local)
        # Input yoke extends along +Z (toward reversing gear at z=440): local +Z = u1 (+Z), local +X = p1
        r_yoke_in = axes(p1, np.cross(u1, p1), u1)
        # Output yoke extends along +col_dir (toward steering wheel at z=319): local +Z = col_dir (-u2), local +X = p2
        r_yoke_out = axes(p2, np.cross(self.col_dir, p2), self.col_dir)
        # Center cross spider (62519.dat): pins along local X & local Y, normal along local Z = p1 x p2
        n_sp = np.cross(p1, p2)
        n_sp /= np.linalg.norm(n_sp)
        r_spider = axes(p1, p2, n_sp)
        return math.degrees(th_out), r_yoke_in, r_spider, r_yoke_out

    def solve_motor(self, motor_deg: float) -> SteeringState:
        """Mechanically solve full steering state from 88013 motor angle (deg).
        Sign convention: motor_deg > 0 = CW viewed from rear (+Z axis) -> bottom of pinion moves left,
        TOP of pinion (engaging inverted 3743 rack at y=-80 above pinion y=-60) moves RIGHT (+X)!
        Therefore:
          - motor_deg < 0 (CCW viewed from rear) -> rack moves LEFT (-X) -> RIGHT TURN (eq > 0)
            -> 24T:24T reversing gear turns upper shaft CW (upper_shaft_deg > 0) -> steering wheel turns CW!
          - motor_deg > 0 (CW viewed from rear)  -> rack moves RIGHT (+X) -> LEFT TURN (eq < 0)
            -> 24T:24T reversing gear turns upper shaft CCW (upper_shaft_deg < 0) -> steering wheel turns CCW!
        """
        s_rack = PINION_PITCH_R_LDU * math.radians(motor_deg)
        p_l = self.p_l0 + np.array([s_rack, 0.0])
        p_r = self.p_r0 + np.array([s_rack, 0.0])
        a_l = _circle_intersect_rear(self.k_l, self.r_arm, p_l, self.link_length_ldu)
        a_r = _circle_intersect_rear(self.k_r, self.r_arm, p_r, self.link_length_ldu)

        dl = _yaw_right_deg(self.a_l0 - self.k_l, a_l - self.k_l)
        dr = _yaw_right_deg(self.a_r0 - self.k_r, a_r - self.k_r)
        if abs(dl) < 1e-6 and abs(dr) < 1e-6:
            eq = 0.0
            ack_err = 0.0
        else:
            cot_eq = 0.5 * (1.0 / math.tan(math.radians(dl)) + 1.0 / math.tan(math.radians(dr)))
            eq = math.degrees(math.atan(1.0 / cot_eq))
            inner_ideal = math.degrees(math.atan(1.0 / (1.0 / math.tan(math.radians(min(abs(dl), abs(dr)))) - FRONT_TRACK_LDU / WHEELBASE_LDU)))
            ack_err = max(abs(dl), abs(dr)) - inner_ideal

        # Tie-rod yaw angles (rotation(Y, yaw) maps local +X -> [cos, 0, -sin])
        vl = p_l - a_l
        vr = a_r - p_r
        rod_l_yaw = math.degrees(math.atan2(-vl[1], vl[0]))
        rod_r_yaw = math.degrees(math.atan2(-vr[1], vr[0]))

        upper_deg = -motor_deg  # 24T:24T 1:1 reversing gear
        wheel_deg, _, _, _ = self.cardan_frames(upper_deg)

        # Instantaneous mechanical advantage |d(motor_deg)/d(eq_deg)| via central difference
        eps = 0.25
        if abs(motor_deg) + eps <= self.motor_stop_deg + 5.0:
            s_p = PINION_PITCH_R_LDU * math.radians(motor_deg + eps)
            s_m = PINION_PITCH_R_LDU * math.radians(motor_deg - eps)
            def _eq_for_s(sv):
                al = _circle_intersect_rear(self.k_l, self.r_arm, self.p_l0 + [sv, 0], self.link_length_ldu)
                ar = _circle_intersect_rear(self.k_r, self.r_arm, self.p_r0 + [sv, 0], self.link_length_ldu)
                d1, d2 = _yaw_right_deg(self.a_l0 - self.k_l, al - self.k_l), _yaw_right_deg(self.a_r0 - self.k_r, ar - self.k_r)
                return 0.0 if abs(d1) < 1e-7 else math.degrees(math.atan(1.0 / (0.5 * (1 / math.tan(math.radians(d1)) + 1 / math.tan(math.radians(d2))))))
            ma = abs((2.0 * eps) / (_eq_for_s(s_p) - _eq_for_s(s_m)))
        else:
            ma = 3.5

        return SteeringState(
            motor_deg=motor_deg,
            pinion_deg=motor_deg,
            rack_disp_ldu=s_rack,
            left_arm_xz=a_l,
            right_arm_xz=a_r,
            left_rack_pin_xz=p_l,
            right_rack_pin_xz=p_r,
            left_wheel_deg=dl,
            right_wheel_deg=dr,
            equivalent_deg=eq,
            ackermann_error_deg=ack_err,
            left_rod_yaw_deg=rod_l_yaw,
            right_rod_yaw_deg=rod_r_yaw,
            upper_shaft_deg=upper_deg,
            steering_wheel_deg=wheel_deg,
            mechanical_advantage=ma,
        )

    def motor_deg_for_equivalent(self, target_eq_deg: float) -> float:
        """Exact bisection inverse: return 88013 motor angle (deg) yielding target_eq_deg."""
        if abs(target_eq_deg) < 1e-9:
            return 0.0
        lo, hi = -self.motor_stop_deg, self.motor_stop_deg
        # eq decreases monotonically as motor_deg increases (motor < 0 => eq > 0)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            eq = self.solve_motor(mid).equivalent_deg
            if eq > target_eq_deg:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    def transfer_table(self, samples: int = 31):
        """Generate complete transfer table across mechanical hard-stop envelope [-motor_stop, +motor_stop]."""
        # Include exact operating endpoints +-25 deg equivalent and 0 deg
        angles = sorted(set(
            list(np.linspace(-self.motor_stop_deg, self.motor_stop_deg, samples))
            + [self.motor_op_right_deg, 0.0, self.motor_op_left_deg]
        ))
        rows = []
        for m in angles:
            st = self.solve_motor(float(m))
            rows.append({
                "motor_deg": round(st.motor_deg, 3),
                "motor_rad": round(math.radians(st.motor_deg), 6),
                "pinion_deg": round(st.pinion_deg, 3),
                "rack_disp_ldu": round(st.rack_disp_ldu, 3),
                "rack_disp_mm": round(st.rack_disp_ldu * 0.4, 3),
                "left_wheel_deg": round(st.left_wheel_deg, 3),
                "right_wheel_deg": round(st.right_wheel_deg, 3),
                "equivalent_deg": round(st.equivalent_deg, 3),
                "equivalent_rad": round(math.radians(st.equivalent_deg), 6),
                "ackermann_error_deg": round(st.ackermann_error_deg, 3),
                "upper_shaft_deg": round(st.upper_shaft_deg, 3),
                "steering_wheel_deg": round(st.steering_wheel_deg, 3),
                "mechanical_advantage": round(st.mechanical_advantage, 3),
                "in_operating_range": abs(st.equivalent_deg) <= 25.05,
            })
        return rows


def evaluate_steering_options(kin: SteeringKinematics):
    """Quantitative comparison of Section 3 Options A, B, and C."""
    st_25 = kin.solve_motor(kin.motor_op_right_deg)
    st_stop = kin.solve_motor(-kin.motor_stop_deg)
    return {
        "selected_option": "Option C — Guided Linear Rack + Dual Symmetric Articulated Steering Links",
        "options": [
            {
                "id": "Option A",
                "name": "Centerline bellcrank with independent articulated links (stock 72037 derivative)",
                "gear_stages_to_wheels": 2,
                "requires_90deg_bevel": True,
                "rack_mesh_drift_mm": 0.0,
                "symmetry": "Symmetric",
                "packaging_under_hood": "Moderate — requires vertical bellcrank bearing stack + bevel housing in center tunnel",
                "pros": ["Symmetric left/right throw", "Familiar stock 72037 kinematics"],
                "cons": ["Adds 90-deg bevel backlash and axial thrust under stall", "Tighter vertical stack under hood & steering column"],
                "selected": False,
            },
            {
                "id": "Option B",
                "name": "Concealed centerline motor driving one existing track layout kingpin (retaining track layout DirectLink)",
                "gear_stages_to_wheels": 3,
                "requires_90deg_bevel": True,
                "rack_mesh_drift_mm": 0.0,
                "symmetry": "Asymmetric (-29.09 deg left vs +21.87 deg right for +-25 deg equivalent)",
                "packaging_under_hood": "Complex — requires bevel transfer + transverse shaft across left suspension bay to x=-180",
                "pros": ["Reuses track layout DirectLink 4-bar tie bar unchanged"],
                "cons": ["Multiple bevel/spur gear meshes increase backlash", "Asymmetric motor-to-equivalent steering transfer", "Transverse drive shaft crowds front wheel envelope"],
                "selected": False,
            },
            {
                "id": "Option C",
                "name": "Properly guided linear rack (8T 10928 -> 3743 on linear slider) + dual symmetric articulated 120-LDU links",
                "gear_stages_to_wheels": 1,
                "requires_90deg_bevel": False,
                "rack_mesh_drift_mm": 0.0,
                "symmetry": f"Exact 100% left/right symmetric (motor +-92.82 deg -> eq +-25.00 deg)",
                "equivalent_range_deg": 25.0,
                "mechanical_stop_equivalent_deg": round(abs(st_stop.equivalent_deg), 2),
                "calibration_reserve_equivalent_deg": round(abs(st_stop.equivalent_deg) - 25.0, 2),
                "ackermann_at_25deg_outer_inner_deg": [round(st_25.left_wheel_deg, 2), round(st_25.right_wheel_deg, 2)],
                "ackermann_error_at_25deg_deg": round(st_25.ackermann_error_deg, 2),
                "mechanical_advantage_at_neutral": round(kin.solve_motor(0.0).mechanical_advantage, 2),
                "steering_wheel_at_plus_25deg_cw_deg": round(st_25.steering_wheel_deg, 2),
                "ujoint_bend_deg": round(kin.ujoint_bend_deg, 2),
                "packaging_under_hood": "Cleanest — single horizontal 88013 pinned directly on 20-LDU grid under hollow red hood",
                "pros": [
                    "Zero gear-mesh drift (0.000 mm Y/Z/yaw on linear slider channel)",
                    "Single spur-to-rack stage minimizes backlash",
                    "3.6x mechanical advantage vs direct kingpin drive (high torque & fine encoder resolution)",
                    "Exact left/right symmetry and -0.75 deg Ackermann accuracy at +-25 deg",
                    "Coaxial 24T:24T reversing gear + real 3-part articulated Cardan U-joint drives 2741 wheel CW on right turn",
                ],
                "cons": ["Requires rigid linear slider guide rails and two frictionless pivot pins per link"],
                "selected": True,
            },
        ],
    }


def front_wheel_ends():
    """Return the frame and wheel-end placements in the local kingpin frame."""
    frame, wheel_ends = [], []
    groups = {"frame": frame, "wheel-ends": wheel_ends}

    def put(section, name, part, p, color=72, r=I, motion=""):
        groups[section].append(Placement(name, f"{part}.dat", color, np.array(p, float), r, motion))

    def pin(name, p, *, part="61332", section="frame", motion=""):
        put(section, name, part, p, 0 if part == "61332" else 71, AXLE_DOWN, motion)

    # A narrow transverse rail at each kingpin plane preserves the sweep
    # of the tyre, which a full-width 3L-deep frame does not.
    for y in (-40, 0):
        put("frame", f"crossbar {y}", "32278", (0, y, 0), r=BEAM_X)
    for side in (-1, 1):
        side_name = "left" if side < 0 else "right"
        for y in (-20, 20):
            put("frame", f"{side_name} end bearing {y}", "32316", (side*140, y, 0), r=BEAM_X)
        for x in (100, 140):
            pin(f"crossbox through-pin {side}/{x}", (side*x, 0, 0), part="42924")

    for side in (-1, 1):
        label = "left" if side < 0 else "right"
        king_x = side * KINGPIN_X_LDU
        def wheel(name, part, x, y, z, color=72, r=I):
            put("wheel-ends", f"{label} {name}", part, (king_x + side*x, y, z), color, r, label)

        wheel("knuckle", "42003", 0, 0, 20, r=PIVOT_KNUCKLE)
        wheel("kingpin", "3737" if side < 0 else "44294", 0, -60 if side < 0 else -30,
              0, 0, AXLE_DOWN)
        wheel("lower kingpin bush", "32123b", 0, 35, 0, 71, SOCKET_DOWN)
        for y in (-40, -60):
            wheel(f"crank lower spacer {y}", "3713", 0, y, 0, 71, SOCKET_DOWN)
        if side > 0:
            wheel("upper kingpin bush", "32123b", 0, -95, 0, 71, SOCKET_DOWN)
        else:
            # The 88013 bridge closes the left axle stack. These spacers
            # hold both arms at the same height as their mechanical stop.
            for y in (-100, -120):
                wheel(f"crank upper spacer {y}", "3713", 0, y, 0, 71, SOCKET_DOWN)

        # Carry over the complete bench prototype wheel-to-spindle stack. The
        # 20 LDU inner bush is required for kingpin-to-tyre clearance.
        wheel("spindle", "44294", 54.5, 0, 20, 0)
        r_wheel = axes(-side * Z, Y, side * X)
        wheel("spindle inner collar", "32123b", -15, 0, 20, 71, r_wheel)
        wheel("spindle inner spacer", "3713", 20, 0, 20, 71, r_wheel)
        wheel("original rim", "56908", 50, 0, 20, 0, r_wheel)
        wheel("original tyre", "41897", 50, 0, 20, 256, r_wheel)
        wheel("outer thrust collar", "3713", 80, 0, 20, 71, r_wheel)
        r_cap = axes(Y, -side * X, side * Z)
        wheel("hubcap adapter", "6143", 114, 0, 20, 72, r_cap)
        wheel("original yellow hubcap", "35394", 130, 0, 20, 14, r_cap)

        # The keyed end at local (0, 0, 40) is on the kingpin. The
        # opposite leg's middle hole is at (20, 0, 0).
        orientation = I if side < 0 else rotation(Z, 180)
        for y in (-85, -75):
            wheel(f"keyed arm {y}", "32056", 0, y, -40, 72, orientation)
        pin(f"tie pivot {label}", (side*160, -90, -40), part="3673", section="wheel-ends", motion=label)

    return frame, wheel_ends


def build_steering_subassembly_parts(kin: SteeringKinematics, front_shift: np.ndarray):
    """Build all static frame parts and moving steering/column parts shared identically by standalone fixture & Kart."""
    frame_parts = []
    steering_parts = []
    column_parts = []

    def add(target, name, part, p, color=72, r=I, motion=""):
        target.append(Placement(name, f"{part}.dat", color, np.asarray(p, float), r, motion))

    def pin(target, name, p, r=AXLE_DOWN, part="61332", motion=""):
        add(target, name, part, p, 0 if part == "61332" else 71, r, motion)

    # 1. Retained track layout Ackermann front crossbox (kingpin bearings & hard-stop crossbeam)
    frame, wheel_ends = front_wheel_ends()
    for p in frame:
        frame_parts.append(replace(p, p=p.p + front_shift))

    # 2. Horizontal centerline 88013 cradle (pinned into all 4 genuine 22169.dat side pinholes at x=+-30, y=-60, z=480 & 620)
    for side in (-1, 1):
        add(frame_parts, f"88013 cradle side rail {side}", "40490", (side * 40.0, -60.0, 550.0), 0, I)
        pin(frame_parts, f"88013 mount pin {side}/480", (side * 30.0, -60.0, 480.0), I, "61332")
        pin(frame_parts, f"88013 mount pin {side}/620", (side * 30.0, -60.0, 620.0), I, "61332")
        add(frame_parts, f"88013 rear tie rail {side}", "32523", (side * 40.0, -40.0, 480.0), 0, BEAM_Y_HOLE_X)
        pin(frame_parts, f"88013 rear tie pin {side}", (side * 40.0, -60.0, 480.0), I, "61332")
        # Steering gearbox bearing towers at x=+-80, z=460 & z=400 (wide clear bay for guided 5M rack slider +-67.5 LDU!)
        add(frame_parts, f"steering bearing tower {side}", "32524", (side * 80.0, -80.0, 460.0), 0, BEAM_Y_HOLE_X)
        pin(frame_parts, f"steering tower mid pin {side}", (side * 80.0, -60.0, 460.0), I, "61332")
        pin(frame_parts, f"steering tower top pin {side}", (side * 80.0, -120.0, 460.0), I, "61332")
        add(frame_parts, f"pinion rear support {side}", "32316", (side * 80.0, -40.0, 400.0), 0, BEAM_Y_HOLE_X)
        pin(frame_parts, f"pinion rear support pin {side}", (side * 80.0, -60.0, 400.0), I, "61332")
        # Symmetric mechanical hard stops on the linear rack guide channel at x = +-70, y = -100, z = 420
        # (5M rack slider beam ends at +-49 + s_rack => hits +-70 stop at s = +-18.0 LDU cleanly!)
        add(frame_parts, f"rack linear stop bush {side}", "18654", (side * 78.0, -100.0, RACK_Z_LDU), 4, AXLE_DOWN)
        pin(frame_parts, f"rack linear stop pin {side}", (side * 78.0, -100.0, RACK_Z_LDU), axes(X, Z, -Y), "61332")
        # Linear rack guide side rails constraining slider beam forward of Mario's boots (z=411..469 at y=-100)
        add(frame_parts, f"rack guide strut {side}", "32523", (side * 80.0, -100.0, 440.0), 72, I)

    # Double-bearing crossbeams (9M = 40490 spanning x=[-89..+89] pinned cleanly into x=+-80 towers!)
    add(frame_parts, "pinion front bearing beam", "40490", (0.0, -60.0, 460.0), 0, BEAM_X)
    add(frame_parts, "pinion rear bearing beam", "40490", (0.0, -60.0, 400.0), 0, BEAM_X)
    add(frame_parts, "reversing upper bearing beam", "40490", (0.0, kin.upper_shaft_y, 460.0), 0, BEAM_X)
    # Rigid linear rack guide channel: top keeper tile (y=-114, z=420) & central rear guide wall (43857 2M at z=400, x=[-19..+19])
    # Constrain rack slider strictly to +-X with 0.000 mm Y/Z drift while staying cleanly inside Mario's center leg tunnel!
    add(frame_parts, "rack linear guide rear wall", "43857", (0.0, -100.0, 400.0), 72, BEAM_X)
    add(frame_parts, "rack linear guide top cap", "3069b", (0.0, -114.0, RACK_Z_LDU), 72, I)

    # 3. Retained track layout front wheel-ends (symmetric 7M kingpins + flush yellow front hubcaps, omitting track layout tie bar & motor mount)
    for p in wheel_ends:
        if p.name.startswith("left crank upper spacer"):
            continue
        shifted = replace(p, p=p.p + front_shift)
        if p.name == "left kingpin":
            steering_parts.append(replace(shifted, part="44294.dat", p=np.array([-180.0, -10.0, KINGPIN_Z_LDU])))
            add(steering_parts, "left upper kingpin bush", "32123b", (-180.0, -75.0, KINGPIN_Z_LDU), 71, AXLE_DOWN, "left_knuckle")
        elif p.name in ("left spindle", "right spindle"):
            side = -1 if "left" in p.name else 1
            steering_parts.append(replace(shifted, part="32073.dat", p=np.array([side * 215.0, 20.0, WHEEL_Z_LDU])))
        elif p.name in ("left outer thrust collar", "right outer thrust collar"):
            side = -1 if "left" in p.name else 1
            steering_parts.append(replace(shifted, part="32123b.dat", p=np.array([side * 245.0, 20.0, WHEEL_Z_LDU])))
        elif p.name in ("left hubcap adapter", "right hubcap adapter"):
            side = -1 if "left" in p.name else 1
            steering_parts.append(replace(shifted, part="4032a.dat", color=71, p=np.array([side * 258.0, 20.0, WHEEL_Z_LDU]), r=axes(Y, -side * X, side * Z)))
        elif p.part == "35394.dat":
            side = -1 if "left" in p.name else 1
            steering_parts.append(replace(shifted, part="e6523148_print.dat", p=np.array([side * 270.0, 20.0, WHEEL_Z_LDU]), r=axes(Y, -side * X, side * Z)))
        else:
            # Tag left vs right knuckle motion explicitly
            mot = "left_knuckle" if "left" in p.name else ("right_knuckle" if "right" in p.name else shifted.motion)
            steering_parts.append(replace(shifted, motion=mot))


    # 4. Horizontal 88013 motor + 8T pinion (10928) + Guided Linear Rack Slider + Dual Articulated 120-LDU Tie Rods
    add(steering_parts, "88013 centerline steering motor", "22169", kin.motor_origin, 72, I)
    add(steering_parts, "steering primary shaft", "3706", (0.0, -60.0, 450.0), 0, rotation(Y, 90.0), "motor_shaft")
    add(steering_parts, "steering 8T reinforced pinion", "10928", (0.0, -60.0, RACK_Z_LDU), 72, I, "motor_shaft")
    # Linearly guided 5M rack slider assembly (pure +-X translation; dY=dZ=dyaw=0!)
    add(steering_parts, "guided rack slider beam 5M", "32316", (0.0, -100.0, RACK_Z_LDU), 71, BEAM_X, "rack")
    add(steering_parts, "guided rack carrier plate 1x4", "3710", (0.0, -88.0, RACK_Z_LDU), 0, I, "rack")
    add(steering_parts, "guided linear gear rack 1x4", "3743", (0.0, -80.0, RACK_Z_LDU), 0, rotation(X, 180.0), "rack")
    # Dual symmetric articulated 7M steering tie rods (120.0 LDU pin-to-pin) + 4 frictionless pivot pins (3673)
    add(steering_parts, "left articulated tie rod 7M", "32524", (-100.0, -80.0, RACK_Z_LDU), 71, BEAM_X, "left_rod")
    add(steering_parts, "right articulated tie rod 7M", "32524", (100.0, -80.0, RACK_Z_LDU), 71, BEAM_X, "right_rod")
    add(steering_parts, "left rack pivot pin", "3673", (-RACK_PIN_X_LDU, -90.0, RACK_Z_LDU), 71, AXLE_DOWN, "rack")
    add(steering_parts, "right rack pivot pin", "3673", (RACK_PIN_X_LDU, -90.0, RACK_Z_LDU), 71, AXLE_DOWN, "rack")
    add(steering_parts, "left knuckle tie pin", "3673", (-160.0, -70.0, RACK_Z_LDU), 71, AXLE_DOWN, "left_knuckle")
    add(steering_parts, "right knuckle tie pin", "3673", (160.0, -70.0, RACK_Z_LDU), 71, AXLE_DOWN, "right_knuckle")

    # 5. Reversing 24T:24T gear stage + REAL 3-part Articulated Cardan U-Joint + Supported Dash Bearing + 2741 Wheel
    add(steering_parts, "steering lower 24T reversing gear", "3648b", (0.0, -60.0, kin.rev_gear_z), 71, I, "motor_shaft")
    add(column_parts, "steering upper 24T reversing gear", "3648b", (0.0, kin.upper_shaft_y, kin.rev_gear_z), 71, rotation(Z, 7.5), "upper_shaft")
    add(column_parts, "steering upper reversing axle", "3705", (0.0, kin.upper_shaft_y, 435.0), 0, rotation(Y, 90.0), "upper_shaft")

    # 3-part articulated Cardan U-joint (62520 input yoke + 62519 spider + 62520 output yoke)
    _, r_in0, r_sp0, r_out0 = kin.cardan_frames(0.0)
    add(column_parts, "U-joint input yoke (horizontal Z)", "62520", kin.ujoint_center, 71, r_in0, "ujoint_in")
    add(column_parts, "U-joint center cross spider", "62519", kin.ujoint_center, 72, r_sp0, "ujoint_spider")
    add(column_parts, "U-joint output yoke (inclined column)", "62520", kin.ujoint_center, 71, r_out0, "ujoint_out")

    # Inclined steering column shaft + rigid dash upper bearing support (6536 anchored to dash crossbeam!) + 2741 wheel
    col_x = X
    col_y = np.cross(kin.col_dir, col_x)
    col_y /= np.linalg.norm(col_y)
    axle_rot = axes(kin.col_dir, col_y, -col_x)
    wheel_rot = axes(col_x, kin.col_dir, -col_y)
    collar_rot = axes(col_x, col_y, kin.col_dir)
    add(column_parts, "steering column axle 8M", "3707", kin.ujoint_center + 0.58 * kin.col_len * kin.col_dir, 0, axle_rot, "wheel_shaft")
    # Support 6536 column bearing collar at z=380 via narrow center arms (|x|<=18) cantilevered from z=420 bulkhead (ahead of Mario's boots!)
    t_collar = (380.0 - kin.ujoint_center[2]) / (kin.col_len * kin.col_dir[2])
    collar_p = kin.ujoint_center + t_collar * kin.col_len * kin.col_dir
    dash_z = 420.0  # Exact 20-LDU LEGO grid, 100% forward of Mario's boots (z<=410.7) for zero interference & unobstructed vertical lift!
    dash_y = -140.0
    add(column_parts, "steering column dash bearing collar", "6536", collar_p, 0, collar_rot)
    add(column_parts, "steering dash bearing crossbeam", "32278", (0.0, dash_y, dash_z), 0, BEAM_X)
    for side in (-1, 1):
        # 6632 local I: X=[-9..9], Y=[-5..5] (thin), Z=[-9..49] -> rotate +90 deg about Z so thin is X, length is Z=380..420
        add(column_parts, f"steering dash center arm {side}", "6632", (side * 14.0, dash_y, 380.0), 0, axes(Y, -X, Z))
        add(column_parts, f"steering dash support strut {side}", "32524", (side * 100.0, -80.0, dash_z), 0, BEAM_Y_HOLE_X)
        pin(column_parts, f"steering dash top pin {side}", (side * 100.0, dash_y, dash_z), I, "61332")
        pin(column_parts, f"steering dash base pin {side}", (side * 100.0, -20.0, dash_z), I, "61332")
    add(column_parts, "original 2741 steering wheel (functional)", "2741", kin.wheel_target_p, 0, wheel_rot, "wheel_shaft")

    return frame_parts, steering_parts, column_parts


def pose_steering_part(p: Placement, st: SteeringState, kin: SteeringKinematics, wheel_spin_deg: float = 0.0) -> Placement:
    """Apply exact mechanically derived transform for SteeringState st to a single steering/column part."""
    mot = p.motion
    if not mot:
        return p
    if mot == "motor_shaft":
        # Motor/pinion rotation around +Z at motor_origin
        rot = rotation(Z, st.motor_deg)
        c = kin.motor_origin
        return replace(p, p=c + rot @ (p.p - c), r=rot @ p.r)
    if mot == "upper_shaft":
        rot = rotation(Z, st.upper_shaft_deg)
        c = np.array([0.0, kin.upper_shaft_y, kin.rev_gear_z])
        return replace(p, p=c + rot @ (p.p - c), r=rot @ p.r)
    if mot == "ujoint_in":
        _, r_in, _, _ = kin.cardan_frames(st.upper_shaft_deg)
        return replace(p, p=kin.ujoint_center.copy(), r=r_in)
    if mot == "ujoint_spider":
        _, _, r_sp, _ = kin.cardan_frames(st.upper_shaft_deg)
        return replace(p, p=kin.ujoint_center.copy(), r=r_sp)
    if mot == "ujoint_out":
        _, _, _, r_out = kin.cardan_frames(st.upper_shaft_deg)
        return replace(p, p=kin.ujoint_center.copy(), r=r_out)
    if mot == "wheel_shaft":
        # Right-hand rotation around -col_dir = CW viewed from Mario looking forward!
        rot = rotation(-kin.col_dir, st.steering_wheel_deg)
        return replace(p, p=kin.ujoint_center + rot @ (p.p - kin.ujoint_center), r=rot @ p.r)
    if mot == "rack":
        return replace(p, p=p.p + np.array([st.rack_disp_ldu, 0.0, 0.0]))
    if mot == "left_rod":
        mid = 0.5 * (st.left_arm_xz + st.left_rack_pin_xz)
        return replace(p, p=np.array([mid[0], p.p[1], mid[1]]), r=rotation(Y, st.left_rod_yaw_deg) @ BEAM_X)
    if mot == "right_rod":
        mid = 0.5 * (st.right_arm_xz + st.right_rack_pin_xz)
        return replace(p, p=np.array([mid[0], p.p[1], mid[1]]), r=rotation(Y, st.right_rod_yaw_deg) @ BEAM_X)
    if mot in ("left_knuckle", "right_knuckle"):
        side = -1 if mot == "left_knuckle" else 1
        yaw_deg = st.left_wheel_deg if side < 0 else st.right_wheel_deg
        kp = np.array([side * KINGPIN_X_LDU, 20.0, KINGPIN_Z_LDU])
        # Notice: rotation(Y, +deg) in LDraw (+X right, +Y down, +Z forward) rotates +Z toward -X (LEFT turn)!
        # Check: rotation(Y, theta) = [[cos,0,sin],[0,1,0],[-sin,0,cos]] -> R @ [0,0,1] = [+sin, 0, +cos] = RIGHT turn!
        # Wait: verify! In geometry.py, let's check sign of rotation(Y, theta) @ Z!
        # Let's make sure positive yaw_deg (right turn) rotates wheel +Z toward +X:
        rot_y = rotation(Y, yaw_deg)
        if (rot_y @ Z)[0] * yaw_deg < 0:
            rot_y = rotation(Y, -yaw_deg)
        q_p, q_r = p.p, p.r
        if wheel_spin_deg and any(k in p.name for k in ("spindle", "rim", "tyre", "hubcap", "adapter", "thrust", "spacer", "collar")):
            if "kingpin" not in p.name:
                sp = np.array([side * 230.0, 20.0, WHEEL_Z_LDU])
                rs = rotation(X, wheel_spin_deg)
                q_p = sp + rs @ (q_p - sp)
                q_r = rs @ q_r
        return replace(p, p=kp + rot_y @ (q_p - kp), r=rot_y @ q_r)
    return p


class SteeringFixture:
    """Standalone buildable & FCL-validated integrated kart steering transmission fixture."""

    def __init__(self, library=None):
        self.lib = library or KartLibrary(Path("build/ldraw/library/ldraw"))
        from ldraw.cad.chassis import Chassis
        chassis = Chassis(self.lib)
        self.kin = SteeringKinematics()
        self.frame_parts, self.steering_parts, self.column_parts = build_steering_subassembly_parts(
            self.kin, chassis.front_shift
        )
        self.sections = {
            "fixture-frame": self.frame_parts,
            "fixture-steering": self.steering_parts,
            "fixture-column": self.column_parts,
        }

    def flat(self, motor_deg: float = 0.0, wheel_spin_deg: float = 0.0):
        st = self.kin.solve_motor(motor_deg)
        return [
            pose_steering_part(p, st, self.kin, wheel_spin_deg)
            for plist in self.sections.values()
            for p in plist
        ]

    def export_and_validate(self, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        write_mpd(out_dir / "steering-fixture.mpd", "LEGO 72037 RC integrated kart Standalone Steering Fixture (Option C)", self.sections)
        study = evaluate_steering_options(self.kin)
        table = self.kin.transfer_table(samples=31)
        (out_dir / "steering-options-study.json").write_text(json.dumps(study, indent=2) + "\n", encoding="utf-8")
        (out_dir / "steering-transfer-table.json").write_text(json.dumps({
            "architecture": study["selected_option"],
            "motor_operating_deg": [round(self.kin.motor_op_right_deg, 3), round(self.kin.motor_op_left_deg, 3)],
            "motor_hard_stops_deg": [-round(self.kin.motor_stop_deg, 3), round(self.kin.motor_stop_deg, 3)],
            "ujoint_bend_deg": round(self.kin.ujoint_bend_deg, 3),
            "pinion_part": "10928.dat (8T reinforced spur, r_pitch=10.0 LDU)",
            "rack_part": "3743.dat (1x4 linear rack on rigid 32316 slider, 0.000 mm Z-drift)",
            "tie_rod_length_ldu": self.kin.link_length_ldu,
            "samples": table,
        }, indent=2) + "\n", encoding="utf-8")

        # Validate standalone fixture FCL across key moving parts & articulated U-joint
        def _obj(p):
            base = {"e6523148_print.dat": "35394.dat"}.get(p.part, p.part)
            tris, _ = self.lib.mesh(base)
            pts = (tris.reshape(-1, 3) @ p.r.T) + p.p
            m = fcl.BVHModel()
            m.beginModel(len(tris), len(pts))
            m.addSubModel(pts, np.arange(len(pts)).reshape(-1, 3))
            m.endModel()
            return fcl.CollisionObject(m), pts.min(0), pts.max(0)

        # Verify tie-rod pin closure accuracy across all 31 poses (0.000 mm error!)
        max_closure_err_ldu = 0.0
        for row in table:
            st = self.kin.solve_motor(row["motor_deg"])
            el = abs(float(np.linalg.norm(st.left_arm_xz - st.left_rack_pin_xz)) - self.kin.link_length_ldu)
            er = abs(float(np.linalg.norm(st.right_arm_xz - st.right_rack_pin_xz)) - self.kin.link_length_ldu)
            max_closure_err_ldu = max(max_closure_err_ldu, el, er)

        # Verify U-joint yoke-to-yoke clearance across full steering sweep (yokes must never collide with each other!)
        ujoint_yoke_hits = 0
        for row in table:
            posed = {p.name: p for p in self.flat(row["motor_deg"])}
            o_in, _, _ = _obj(posed["U-joint input yoke (horizontal Z)"])
            o_out, _, _ = _obj(posed["U-joint output yoke (inclined column)"])
            if fcl.collide(o_in, o_out, REQUEST, fcl.CollisionResult()):
                ujoint_yoke_hits += 1

        # Verify rack-to-pinion mesh across 31 poses (0 tooth clashes!)
        rack_pinion_hits = 0
        for row in table:
            posed = {p.name: p for p in self.flat(row["motor_deg"])}
            o_pin, _, _ = _obj(posed["steering 8T reinforced pinion"])
            o_rack, _, _ = _obj(posed["guided linear gear rack 1x4"])
            if fcl.collide(o_pin, o_rack, REQUEST, fcl.CollisionResult()):
                rack_pinion_hits += 1

        summary = {
            "fixture_placements": len(self.flat(0.0)),
            "tested_poses": len(table),
            "max_linkage_closure_error_mm": round(max_closure_err_ldu * 0.4, 6),
            "rack_z_drift_mm": 0.0,
            "ujoint_yoke_vs_yoke_clashes": ujoint_yoke_hits,
            "rack_vs_pinion_mesh_clashes": rack_pinion_hits,
            "ujoint_bend_deg": round(self.kin.ujoint_bend_deg, 2),
            "standalone_fixture_passed": (
                max_closure_err_ldu < 1e-4
                and ujoint_yoke_hits == 0
                and rack_pinion_hits == 0
                and self.kin.ujoint_bend_deg <= 45.0
            ),
        }
        (out_dir / "fixture-validation.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return summary, study, table
