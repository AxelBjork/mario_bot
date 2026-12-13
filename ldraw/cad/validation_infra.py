"""Permanent full-vehicle CAD validation metadata, manual connection definitions, and regression tracking.

Provides:
  - LDCad shadow library provenance, revision, coverage, missing-part list, and dependency versions.
  - Verified manual connection metadata for genuine LEGO/BuWizz parts lacking LDCad shadow definitions
    (never silently excluding unsupported parts).
  - Deterministic stable placement identifiers for tracking defects across milestone stages.
"""
from dataclasses import dataclass
import importlib.metadata
import platform
import shutil
import subprocess
from pathlib import Path
import numpy as np

from ldraw.cad.geometry import I, X, Y, Z
from ldraw.cad.paths import LIBRARY, PACKAGE, ROOT, SHADOW

SHADOW_REPO_URL = "https://github.com/RolandMelkert/LDCadShadowLibrary.git"
SHADOW_INSTALL_PROCEDURE = "scripts/setup-ldraw.sh (clones LDCadShadowLibrary into build/ldraw/shadow alongside official LDraw complete.zip)"

# Custom print overlays in ldraw/cad/parts/ map directly to their genuine LEGO base geometries.
PRINT_OVERLAY_BASE = {
    "e6523148_print.dat": "35394.dat",
    "e6523149_print.dat": "44375b.dat",
    "e6523150_print.dat": "6957.dat",
    "e6523152_print.dat": "87079.dat",
    "e6523153_print.dat": "87079.dat",
    "e6523155_print.dat": "5520.dat",
    "e6540217_print.dat": "5520.dat",
    "e6559604_print.dat": "24593.dat",
}


@dataclass(frozen=True)
class ManualFeature:
    """Verified local connection feature derived directly from inspected LDraw part geometry."""
    kind: str            # "cyl_female", "cyl_male", "axle_female", "axle_male", "ball_male", "ball_female", "stud_male", "anti_stud"
    pos: tuple[float, float, float]
    axis: tuple[float, float, float]
    half_length: float   # LDU along axis (radius for balls)
    mode: str            # "round", "keyed", "ball", "stud"
    note: str


# Verified manual connection metadata for parts missing direct LDCad shadow files or needing
# explicit mechanical semantics (motor sockets, hub pinholes, custom overlays, ball joints, racks).
MANUAL_CONNECTION_METADATA: dict[str, list[ManualFeature]] = {
    # BuWizz Motor (t1190c01.dat): 2 keyed output axle sockets + 8 Technic side pinholes (verified vs LDraw s/t1190s01.dat & 991.dat)
    "t1190c01.dat": [
        ManualFeature("axle_female", (-50.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "Outer (slower) motor output axle socket (991.dat)"),
        ManualFeature("axle_female", (-10.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "Inner (faster) motor output axle socket (991.dat)"),
        ManualFeature("cyl_female", (0.0, -40.0, 50.0), (0.0, 0.0, 1.0), 10.0, "round", "Motor mount pinhole"),
        ManualFeature("cyl_female", (0.0, 40.0, 50.0), (0.0, 0.0, 1.0), 10.0, "round", "Motor mount pinhole"),
        ManualFeature("cyl_female", (120.0, -40.0, 50.0), (0.0, 0.0, 1.0), 10.0, "round", "Motor mount pinhole"),
        ManualFeature("cyl_female", (120.0, 40.0, 50.0), (0.0, 0.0, 1.0), 10.0, "round", "Motor mount pinhole"),
    ],
    # BuWizz 3.0 Pro (t1116c01.dat): 4 Technic side mounting pinholes (verified vs LDraw s/t1119s01.dat)
    "t1116c01.dat": [
        ManualFeature("cyl_female", (-30.0, 52.0, -80.0), (1.0, 0.0, 0.0), 10.0, "round", "BuWizz lower-left rear pinhole"),
        ManualFeature("cyl_female", (30.0, 52.0, -80.0), (1.0, 0.0, 0.0), 10.0, "round", "BuWizz lower-right rear pinhole"),
        ManualFeature("cyl_female", (-30.0, 52.0, 80.0), (1.0, 0.0, 0.0), 10.0, "round", "BuWizz lower-left front pinhole"),
        ManualFeature("cyl_female", (30.0, 52.0, 80.0), (1.0, 0.0, 0.0), 10.0, "round", "BuWizz lower-right front pinhole"),
    ],
    # LEGO Powered Up Technic Large Motor 88013 (22169.dat): rotary axle output + genuine verified side/front/rear pinholes
    # Verified directly from LDraw 22169.dat connhole/connhol3/47157 primitives:
    # X-axis side mounting pinholes lie at local Y = +-20 (Z = 0 & 140), NOT local Y = 0 (which has Z-axis holes only!).
    "22169.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "88013 front rotary axle hub (47157.dat)"),
        ManualFeature("cyl_female", (-20.0, -20.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 left-top-front X pinhole"),
        ManualFeature("cyl_female", (20.0, -20.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 right-top-front X pinhole"),
        ManualFeature("cyl_female", (-20.0, 20.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 left-bottom-front X pinhole"),
        ManualFeature("cyl_female", (20.0, 20.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 right-bottom-front X pinhole"),
        ManualFeature("cyl_female", (-20.0, -20.0, 140.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 left-top-rear X pinhole"),
        ManualFeature("cyl_female", (20.0, -20.0, 140.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 right-top-rear X pinhole"),
        ManualFeature("cyl_female", (-20.0, 20.0, 140.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 left-bottom-rear X pinhole"),
        ManualFeature("cyl_female", (20.0, 20.0, 140.0), (1.0, 0.0, 0.0), 10.0, "round", "88013 right-bottom-rear X pinhole"),
        ManualFeature("cyl_female", (-20.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 left-front Z pinhole"),
        ManualFeature("cyl_female", (20.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 right-front Z pinhole"),
        ManualFeature("cyl_female", (0.0, -20.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 top-front Z pinhole"),
        ManualFeature("cyl_female", (0.0, 20.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 bottom-front Z pinhole"),
        ManualFeature("cyl_female", (-20.0, 0.0, 140.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 left-rear Z pinhole"),
        ManualFeature("cyl_female", (20.0, 0.0, 140.0), (0.0, 0.0, 1.0), 10.0, "round", "88013 right-rear Z pinhole"),
    ],
    # Technic Axle Pin with Friction (43093.dat): round friction pin in X[-20,0], keyed cross-axle in X[0,+19.5]
    "43093.dat": [
        ManualFeature("cyl_male", (-10.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "43093 round friction pin half (X[-20,0])"),
        ManualFeature("axle_male", (10.0, 0.0, 0.0), (1.0, 0.0, 0.0), 9.75, "keyed", "43093 keyed cross-axle half (X[0,+19.5])"),
    ],
    # Technic Steering Wheel Small (2741.dat): keyed cross-axle hub spans local Y[-8,+8] ONLY; Y[-15,-8] is narrow bar hole!
    "2741.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 8.0, "keyed", "2741 rear keyed axle hub (local Y[-8,+8])"),
    ],
    # Reinforced 8T spur gear (10928.dat)
    "10928.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "8T reinforced gear keyed center axle bore"),
    ],
    # 24T single-hole spur gear (3648b.dat)
    "3648b.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 9.625, "keyed", "24T gear keyed center axle bore"),
    ],
    # Technic bushes & half-bushes lacking direct shadow files
    "3713.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "Technic full bush keyed bore (axis local Z)"),
    ],
    "32123b.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 5.0, "keyed", "Technic half-bush smooth keyed bore (axis local Z)"),
    ],
    "18654.dat": [
        ManualFeature("cyl_female", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "Technic pin connector round 1L (axis local Y)"),
    ],
    # Technic brick 1x1 with pinhole (6541.dat)
    "6541.dat": [
        ManualFeature("cyl_female", (0.0, 10.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "1x1 Technic brick through-pinhole"),
    ],
    # Technic perpendicular 1x3x3 connector block (39793.dat)
    "39793.dat": [
        ManualFeature("cyl_female", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "39793 center vertical bore"),
        ManualFeature("cyl_female", (20.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "39793 +X vertical bore"),
        ManualFeature("cyl_female", (0.0, 0.0, 20.0), (0.0, 1.0, 0.0), 10.0, "round", "39793 +Z vertical bore"),
        ManualFeature("cyl_female", (10.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "39793 transverse X bore"),
        ManualFeature("cyl_female", (0.0, 0.0, 10.0), (0.0, 0.0, 1.0), 10.0, "round", "39793 transverse Z bore"),
    ],
    # Right-angle Technic pin with pin hole (15100.dat)
    "15100.dat": [
        ManualFeature("cyl_male", (10.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, "round", "15100 integrated friction pin (+X)"),
        ManualFeature("cyl_female", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "15100 perpendicular vertical pinhole"),
    ],
    # Round 2x2 plate with axle hole (4032a.dat)
    "4032a.dat": [
        ManualFeature("axle_female", (0.0, 4.0, 0.0), (0.0, 1.0, 0.0), 4.0, "keyed", "4032a center keyed axle hole"),
    ],
    # Stock wheel rims (15038.dat rear, 56908.dat front)
    "15038.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "15038 rear rim center axle bore"),
    ],
    "56908.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "56908 front rim center axle bore"),
    ],
    # Constraction / Technic ball-and-socket neck joint in stock Mario (53585.dat <-> 93571.dat)
    "53585.dat": [
        ManualFeature("ball_male", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 12.7, "ball", "53585 Technic ball with open axlehole"),
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "keyed", "53585 internal keyed axle hole"),
    ],
    "93571.dat": [
        ManualFeature("ball_female", (0.0, 0.0, -20.0), (0.0, 0.0, 1.0), 12.7, "ball", "93571 round ball socket cup at z=-20"),
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 20.0, "keyed", "93571 center through-axle hole along X"),
        ManualFeature("axle_female", (0.0, 0.0, 20.0), (0.0, 1.0, 0.0), 10.0, "keyed", "93571 end cross-axle hole along Y at z=+20"),
    ],
    # Technic gear rack 1x7 with axle and pin holes (87761.dat)
    "87761.dat": [
        ManualFeature("cyl_female", (-60.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "87761 left end vertical pinhole"),
        ManualFeature("cyl_female", (60.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, "round", "87761 right end vertical pinhole"),
        ManualFeature("cyl_female", (-40.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "87761 left horizontal pinhole"),
        ManualFeature("cyl_female", (40.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "87761 right horizontal pinhole"),
    ],
    # Technic axle/pin connector #2 (32034.dat) & #1 (32013.dat) & 6536.dat
    "6536.dat": [
        ManualFeature("axle_female", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, "keyed", "6536 keyed axle bore along X"),
        ManualFeature("cyl_female", (0.0, 20.0, 0.0), (0.0, 0.0, 1.0), 10.0, "round", "6536 perpendicular pin bore along Z at y=+20"),
    ],
    # Technic beam 3x5 L-shape (32526.dat) & 2x4 L-shape (32140.dat) & 5x7/5x11 frames (64179/64178/39790)
    "32064a.dat": [
        ManualFeature("axle_female", (0.0, 10.0, 0.0), (0.0, 0.0, 1.0), 10.0, "keyed", "32064a 1x2 Technic brick keyed axlehole"),
    ],
    # Stock front-hood towball hinge pins (#1975/#1979 22484.dat <-> #1466 35480.dat open studs & #363/#369 14418.dat sockets)
    "22484.dat": [
        ManualFeature("ball_male", (0.0, 0.0, -10.0), (0.0, 0.0, 1.0), 8.0, "ball", "22484 towball sphere at z=-10 (radius 8 LDU)"),
        ManualFeature("cyl_male", (0.0, 0.0, 10.0), (0.0, 0.0, 1.0), 10.0, "round", "22484 1L bar end at z=+10 engaging open stud"),
    ],
    "35480.dat": [
        ManualFeature("cyl_female", (-10.0, 2.0, 0.0), (0.0, 1.0, 0.0), 6.0, "round", "35480 left open-stud 3.18 mm bar socket"),
        ManualFeature("cyl_female", (10.0, 2.0, 0.0), (0.0, 1.0, 0.0), 6.0, "round", "35480 right open-stud 3.18 mm bar socket"),
    ],
    "14418.dat": [
        ManualFeature("ball_female", (28.0, 4.0, 0.0), (1.0, 0.0, 0.0), 8.0, "ball", "14418 small towball cup socket at x=+28"),
    ],
    # Stock backrest clip plate (60470b.dat) & horizontal handle bar plate (48336.dat)
    "60470b.dat": [
        ManualFeature("cyl_female", (-10.0, 4.0, -18.0), (1.0, 0.0, 0.0), 8.0, "round", "60470b left open O-clip (3.18 mm bar)"),
        ManualFeature("cyl_female", (10.0, 4.0, -18.0), (1.0, 0.0, 0.0), 8.0, "round", "60470b right open O-clip (3.18 mm bar)"),
    ],
    "48336.dat": [
        ManualFeature("cyl_male", (0.0, 2.0, -20.0), (1.0, 0.0, 0.0), 18.0, "round", "48336 horizontal 3.18 mm handle bar"),
    ],
    # Stock seat-pan vertical open C-clip plate (44861.dat, #101/#102) locking #1066 backrest handle bar
    "44861.dat": [
        ManualFeature("cyl_female", (10.0, -6.0, 0.0), (0.0, 0.0, 1.0), 8.0, "round", "44861 vertical open C-clip (3.18 mm bar)"),
    ],
}


def stable_placement_id(section: str, name: str) -> str:
    """Return deterministic placement identifier preserved across revisions."""
    return f"{section}::{name}"


def _cmd_out(args: list[str], cwd: Path | None = None) -> str:
    try:
        return subprocess.check_output(args, cwd=cwd, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unavailable"


def shadow_library_record(lib, placements, shadow_root: Path = SHADOW) -> dict:
    """Build complete provenance, coverage, missing-part, local-extension, and dependency report."""
    uniq_parts = sorted({p.part.lower() for p in placements})
    direct_shadow = []
    missing_direct_shadow = []
    manual_covered = []
    print_overlays = []

    for pt in uniq_parts:
        base_pt = PRINT_OVERLAY_BASE.get(pt, pt)
        if pt in PRINT_OVERLAY_BASE:
            print_overlays.append({"overlay": pt, "base_part": base_pt})
        has_direct = shadow_root.is_dir() and (
            (shadow_root / "parts" / base_pt).is_file() or (shadow_root / "p" / base_pt).is_file()
        )
        if has_direct:
            direct_shadow.append(pt)
        else:
            missing_direct_shadow.append(pt)
        if base_pt in MANUAL_CONNECTION_METADATA:
            manual_covered.append(pt)

    # Dependency versions
    py_deps = {}
    for pkg in ("numpy", "Pillow", "moderngl", "python-fcl", "Rtree"):
        try:
            py_deps[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            py_deps[pkg] = "not-installed"

    shadow_rev = _cmd_out(["git", "rev-parse", "HEAD"], cwd=shadow_root) if shadow_root.is_dir() else "not-installed"
    shadow_short = _cmd_out(["git", "rev-parse", "--short", "HEAD"], cwd=shadow_root) if shadow_root.is_dir() else "not-installed"
    shadow_date = _cmd_out(["git", "log", "-n", "1", "--format=%ci"], cwd=shadow_root) if shadow_root.is_dir() else "unavailable"
    shadow_subject = _cmd_out(["git", "log", "-n", "1", "--format=%s"], cwd=shadow_root) if shadow_root.is_dir() else "unavailable"
    shadow_remote = _cmd_out(["git", "remote", "get-url", "origin"], cwd=shadow_root) if shadow_root.is_dir() else SHADOW_REPO_URL

    local_custom_parts = sorted(p.name for p in (PACKAGE / "parts").glob("*.dat")) if (PACKAGE / "parts").is_dir() else []

    return {
        "repository_url": shadow_remote if shadow_remote != "unavailable" else SHADOW_REPO_URL,
        "exact_revision": shadow_rev,
        "short_revision": shadow_short,
        "revision_date": shadow_date,
        "revision_subject": shadow_subject,
        "installed_path": str(shadow_root.relative_to(ROOT)) if shadow_root.is_relative_to(ROOT) else str(shadow_root),
        "installed": shadow_root.is_dir(),
        "installation_procedure": SHADOW_INSTALL_PROCEDURE,
        "ldraw_library_path": str(LIBRARY.relative_to(ROOT)) if LIBRARY.is_relative_to(ROOT) else str(LIBRARY),
        "coverage": {
            "unique_parts_in_model": len(uniq_parts),
            "parts_with_direct_shadow_file": len(direct_shadow),
            "parts_missing_direct_shadow_file": len(missing_direct_shadow),
            "parts_with_verified_manual_metadata": len(manual_covered),
            "direct_shadow_coverage_pct": round(100.0 * len(direct_shadow) / max(1, len(uniq_parts)), 1),
            "missing_direct_shadow_parts": missing_direct_shadow,
        },
        "local_extensions": {
            "manual_connection_metadata_parts": sorted(MANUAL_CONNECTION_METADATA.keys()),
            "custom_print_overlays": print_overlays,
            "local_part_files": local_custom_parts,
            "note": "Parts without direct LDCad shadow files are NEVER silently excluded: stud/antistud geometry is extracted from LDraw primitives, Technic bores from LDraw hole primitives, and specialized electronics/gears/balls from verified MANUAL_CONNECTION_METADATA.",
        },
        "dependencies": {
            "python": platform.python_version(),
            "python_packages": py_deps,
            "rustc": _cmd_out(["rustc", "--version"]) if shutil.which("rustc") else "unavailable",
            "cargo": _cmd_out(["cargo", "--version"]) if shutil.which("cargo") else "unavailable",
        },
    }
