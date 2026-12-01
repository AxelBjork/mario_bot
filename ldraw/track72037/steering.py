"""Track axle kinematics. Coordinates in LDU, +Z forwards, +Y down."""
from dataclasses import dataclass
import math

import numpy as np

MM_PER_LDU = 0.4
WHEELBASE_MM = 208.0


def rotate_xz(vector, angle_deg):
    x, z = vector
    angle = math.radians(angle_deg)
    c, s = math.cos(angle), math.sin(angle)
    return np.array([c*x + s*z, -s*x + c*z])


def solve_joint(pivot, arm, anchor, rod_length):
    """Solve the intersection of the steering-arm and tie-rod circles."""
    delta = anchor - pivot
    separation = np.linalg.norm(delta)
    radius = np.linalg.norm(arm)
    if separation == 0 or not abs(radius - rod_length) <= separation <= radius + rod_length:
        raise ValueError("Linkage cannot close at this input")
    unit = delta / separation
    along = (radius**2 + separation**2 - rod_length**2) / (2 * separation)
    height = math.sqrt(max(0, radius**2 - along**2))
    perpendicular = np.array([-unit[1], unit[0]])
    # Track the branch nearest the neutral vector over the screened sweep.
    candidates = [along * unit + sign * height * perpendicular for sign in (-1, 1)]
    end = max(candidates, key=lambda offset: float(offset @ arm))
    angle = math.degrees(math.atan2(end[0] * arm[1] - end[1] * arm[0], float(end @ arm)))
    return angle, pivot + end


def equivalent_angle(left, right):
    if max(abs(left), abs(right)) < 1e-10:
        return 0.0
    tangents = np.tan(np.radians([left, right]))
    if tangents[0] * tangents[1] <= 0.0:
        raise ValueError("Front wheels oppose each other")
    return math.degrees(math.atan(2.0 * math.prod(tangents) / sum(tangents)))


def ideal_angles(equivalent, wheelbase_mm, track_mm):
    if equivalent == 0:
        return 0.0, 0.0
    curvature = math.tan(math.radians(equivalent)) / wheelbase_mm
    return tuple(math.degrees(math.atan(wheelbase_mm * curvature / (1 + sign * track_mm / 2 * curvature)))
                 for sign in (1, -1))


@dataclass(frozen=True)
class Motion:
    left_deg: float
    right_deg: float
    left_end: np.ndarray
    right_end: np.ndarray
    closure_error_ldu: float


class DirectLink:
    """One powered kingpin, two offset keyed arms and a single rigid cross link."""
    half_pivot_ldu = 180.0
    arm_inboard_ldu = 20.0
    arm_rearward_ldu = 40.0
    track_mm = 184.0
    # Positive left motor angle turns the outer wheel on a right-hand bend.
    # Actual end stops and command endpoints are validated separately.
    probe_limits_deg = (-44.0, 28.0)

    @property
    def tie_length_ldu(self):
        return 2 * (self.half_pivot_ldu - self.arm_inboard_ldu)

    def motion(self, degrees):
        left = np.array([-self.half_pivot_ldu, 0.0])
        right = -left
        arm_left = np.array([self.arm_inboard_ldu, -self.arm_rearward_ldu])
        arm_right = np.array([-self.arm_inboard_ldu, -self.arm_rearward_ldu])
        a = left + rotate_xz(arm_left, degrees)
        angle, b = solve_joint(right, arm_right, a, self.tie_length_ldu)
        return Motion(degrees, angle, a, b, abs(np.linalg.norm(b-a) - self.tie_length_ldu))


@dataclass(frozen=True)
class SocketLink:
    """A/B linkage layout screen based on a 40 LDU hub arm and 6L socket rod."""
    mode: str
    half_pivot_ldu: int
    inner_span_ldu: int
    rack_offset_ldu: int
    crank_reach_ldu: int = 0
    crank_ratio: float = 1.0
    rod_length_ldu: int = 100
    pinion_pitch_radius_ldu: int = 15
    track_mm: float = 176.0

    def motion(self, motor_deg):
        arms, anchors, angles = [], [], []
        for side in (-1, 1):
            pivot = np.array([side*self.half_pivot_ldu, 0.0])
            arm = np.array([0.0, -40.0])
            inner = np.array([side*self.inner_span_ldu, self.rack_offset_ldu], dtype=float)
            if self.mode == "rack":
                inner[0] -= math.radians(motor_deg) * self.pinion_pitch_radius_ldu
            else:
                reach = np.array([0.0, -float(self.crank_reach_ldu)])
                inner += rotate_xz(np.array([inner[0], reach[1]]), motor_deg / self.crank_ratio) - [inner[0], reach[1]]
            angle, end = solve_joint(pivot, arm, inner, self.rod_length_ldu)
            arms.append(end)
            anchors.append(inner)
            angles.append(angle)
        error = max(abs(np.linalg.norm(a-b)-self.rod_length_ldu) for a,b in zip(arms,anchors))
        return Motion(*angles, *arms, error)


def bisect_angle(link, target, limits):
    low, high = limits
    for _ in range(40):
        middle = (low + high) / 2
        motion = link.motion(middle)
        if equivalent_angle(motion.left_deg, motion.right_deg) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def sweep_row(link, motor_deg, wheelbase_mm=WHEELBASE_MM):
    motion = link.motion(motor_deg)
    angles = (motion.left_deg, motion.right_deg)
    equivalent = equivalent_angle(*angles)
    ideal = ideal_angles(equivalent, wheelbase_mm, link.track_mm)
    dt = .001
    low, high = link.motion(motor_deg - dt), link.motion(motor_deg + dt)
    left_gain = (high.left_deg - low.left_deg) / (2 * dt)
    right_gain = (high.right_deg - low.right_deg) / (2 * dt)
    gain = (equivalent_angle(high.left_deg, high.right_deg) -
            equivalent_angle(low.left_deg, low.right_deg)) / (2 * dt)
    if abs(gain) < 1e-10:
        raise ValueError("Steering output is stationary")
    return {
        "motor_deg": motor_deg, "left_deg": angles[0], "right_deg": angles[1],
        "equivalent_deg": equivalent, "ideal_left_deg": ideal[0], "ideal_right_deg": ideal[1],
        "left_error_deg": angles[0] - ideal[0], "right_error_deg": angles[1] - ideal[1],
        "turn_radius_mm": (wheelbase_mm / abs(math.tan(math.radians(equivalent))) if equivalent else None),
        "wheel_deg_per_motor_deg": gain,
        "angular_mechanical_advantage": 1.0 / abs(gain),
        "left_deg_per_motor_deg": left_gain,
        "right_deg_per_motor_deg": right_gain,
        "linkage_closure_error_ldu": motion.closure_error_ldu,
    }


def socket_family_screen(mode):
    # A 6L link has 100 LDU centre spacing. The legal 80/60 stud-grid
    # diagonals and zero-offset cases are the only screened neutral layouts.
    ranges = []
    for pivot in (160, 180):
        for inward, offset in ((100, 0), (80, -60), (80, 60), (60, -80), (60, 80)):
            for crank in ((0,) if mode == "rack" else (20, 40, 60, 80, 100)):
                link = SocketLink(mode, pivot, pivot-inward, offset-40, crank)
                try:
                    rows = [sweep_row(link, 0.0)]
                except ValueError:
                    continue
                for angle in np.linspace(.25, 100 if mode == "rack" else 60, 240):
                    try:
                        row = sweep_row(link, float(angle))
                    except ValueError:
                        break
                    if row["equivalent_deg"] <= rows[-1]["equivalent_deg"] or max(
                            abs(row["left_deg"]), abs(row["right_deg"])) > 50:
                        break
                    rows.append(row)
                    if row["equivalent_deg"] >= 30:
                        break
                ranges.append((link, rows))
    def rank(candidate):
        _, rows = candidate
        e = [max(abs(r["left_error_deg"]), abs(r["right_error_deg"])) for r in rows]
        return (-min(30.0, rows[-1]["equivalent_deg"]), math.sqrt(np.mean(np.square(e))))
    return min(ranges, key=rank), len(ranges)
