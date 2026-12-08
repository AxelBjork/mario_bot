"""Generate integrated kart LDraw print overlays on genuine LDraw base moulds."""
from pathlib import Path
import numpy as np

from ldraw.cad.geometry import Library

PARTS_DIR = Path(__file__).resolve().parent / "parts"


def subdivide(tri_2d, n):
    a, b, c = tri_2d
    rb, rc = (b - a) / n, (c - a) / n
    for i in range(n):
        for j in range(n - i):
            x = a + i * rb + j * rc
            yield np.array([x, x + rb, x + rc])
            if i + j < n - 1:
                yield np.array([x + rb + rc, x + rc, x + rb])


def generate_cap_dome(lib: Library, out: Path):
    """Project upright 7212p01 M emblem onto genuine 6957.dat dome."""
    mesh, _ = lib.mesh("6957.dat")
    badge, colors = lib.mesh("7212p01.dat")
    faces = mesh[:, :, [0, 2]]
    va = faces[:, 0]
    ab, ac = faces[:, 1] - va, faces[:, 2] - va
    det = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    keep = np.abs(det) > 1e-8
    va, ab, ac, det = va[keep], ab[keep], ac[keep], det[keep]
    y = mesh[keep, :, 1]

    def surface(x, z):
        dx, dz = (np.array((x, z)) - va).T
        u = (dx * ac[:, 1] - dz * ac[:, 0]) / det
        v = (ab[:, 0] * dz - ab[:, 1] * dx) / det
        hits = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6)
        heights = y[:, 0] + u * (y[:, 1] - y[:, 0]) + v * (y[:, 2] - y[:, 0])
        return float(heights[hits].min() - 0.55) if np.any(hits) else None

    lines = [
        "0 Brick Round Dome Half with Upright Mario M Oval (LEGO 6523150)",
        "0 Name: e6523150_print.dat",
        "0 Author: Mario Bot integrated kart",
        "0 BFC CERTIFY CCW",
        "1 16 0 0 0 1 0 0 0 1 0 0 0 1 6957.dat",
    ]
    for tri, col in zip(badge, colors):
        if not np.all(np.abs(tri[:, 1]) < 0.001) or col not in (4, 16):
            continue
        pcol = 15 if col == 16 else 4
        for sub in subdivide(tri[:, [0, 2]], 8):
            pts = []
            for bx, bz in sub:
                # 7212p01 has +Z = top of M; 6957 has z=-60 = curved top, z=0 = flat bottom.
                # Map +Z_badge -> -Z_dome so M is upright when flat edge is at bottom.
                dx = -bx * 0.64
                dz = -30.0 - bz * 0.53
                h = surface(dx, dz)
                if h is None:
                    break
                pts.extend((dx, h, dz))
            if len(pts) == 9:
                lines.append(f"3 {pcol} " + " ".join(f"{v:.4f}" for v in pts))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _surface_y_min(mesh, x, z, offset=0.35):
    faces = mesh[:, :, [0, 2]]
    va = faces[:, 0]
    ab, ac = faces[:, 1] - va, faces[:, 2] - va
    det = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    keep = np.abs(det) > 1e-8
    va, ab, ac, det = va[keep], ab[keep], ac[keep], det[keep]
    y = mesh[keep, :, 1]
    dx, dz = (np.array((x, z)) - va).T
    u = (dx * ac[:, 1] - dz * ac[:, 0]) / det
    v = (ab[:, 0] * dz - ab[:, 1] * dx) / det
    hits = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6)
    heights = y[:, 0] + u * (y[:, 1] - y[:, 0]) + v * (y[:, 2] - y[:, 0])
    return float(heights[hits].min() - offset) if np.any(hits) else None


def _add_annular_quads(lines, mesh, color, r0, r1, a0, a1, nr=2, na=4):
    for ir in range(nr):
        ra = r0 + (r1 - r0) * ir / nr
        rb = r0 + (r1 - r0) * (ir + 1) / nr
        for ia in range(na):
            aa = a0 + (a1 - a0) * ia / na
            ab = a0 + (a1 - a0) * (ia + 1) / na
            pts = []
            ok = True
            for rad, ang in ((ra, aa), (rb, aa), (rb, ab), (ra, ab)):
                x, z = rad * np.cos(ang), rad * np.sin(ang)
                y = _surface_y_min(mesh, x, z)
                if y is None:
                    ok = False
                    break
                pts.extend((x, y, z))
            if ok:
                lines.append(f"4 {color} " + " ".join(f"{v:.4f}" for v in pts))


def generate_hubcap(lib: Library, base_part: str, out: Path, *, is_rear: bool):
    """Project black spoke/vent & ring details onto genuine 35394 or 44375b dish."""
    mesh, _ = lib.mesh(base_part)
    max_r = 58.0 if is_rear else 38.5
    lines = [
        f"0 Dish with Mario Kart Hubcap Print ({base_part})",
        f"0 Name: {out.name}",
        "0 Author: Mario Bot integrated kart",
        "0 BFC CERTIFY CCW",
        f"1 16 0 0 0 1 0 0 0 1 0 0 0 1 {base_part}",
    ]
    # Outer dark pin-stripe ring
    ring_r0, ring_r1 = (50.0, 52.0) if is_rear else (33.5, 35.0)
    _add_annular_quads(lines, mesh, 0, ring_r0, ring_r1, 0.0, 2 * np.pi, nr=1, na=36)
    # 4 radial dark vents matching official 6523148 / 6523149 photos
    vent_r0, vent_r1 = (24.0, 44.0) if is_rear else (16.0, 30.0)
    half_ang = np.deg2rad(10.0)
    for k in range(4):
        c_ang = np.deg2rad(45.0 + 90.0 * k)
        _add_annular_quads(lines, mesh, 0, vent_r0, vent_r1, c_ang - half_ang, c_ang + half_ang, nr=2, na=3)
        if is_rear:
            # 4 rim edge notches
            notch_c = np.deg2rad(90.0 * k)
            _add_annular_quads(lines, mesh, 0, 52.5, max_r, notch_c - np.deg2rad(4.5), notch_c + np.deg2rad(4.5), nr=1, na=2)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_exhaust_stripe(lib: Library, out: Path):
    """Project yellow exhaust stripe onto genuine 24593.dat half-cylinder."""
    # 24593.dat: radius 40, z in [-40, 0], y in [0, 48]
    lines = [
        "0 Cylinder Half 2x4x2 with Yellow Stripe (LEGO 6559604)",
        "0 Name: e6559604_print.dat",
        "0 Author: Mario Bot integrated kart",
        "0 BFC CERTIFY CCW",
        "1 16 0 0 0 1 0 0 0 1 0 0 0 1 24593.dat",
    ]
    r = 40.25
    y0, y1 = 10.0, 38.0
    a0, a1 = -np.deg2rad(108.0), -np.deg2rad(72.0)  # centered at -90 deg (outermost -Z arc face)
    na = 6
    for i in range(na):
        aa = a0 + (a1 - a0) * i / na
        ab = a0 + (a1 - a0) * (i + 1) / na
        pts = [
            r * np.cos(aa), y0, r * np.sin(aa),
            r * np.cos(ab), y0, r * np.sin(ab),
            r * np.cos(ab), y1, r * np.sin(ab),
            r * np.cos(aa), y1, r * np.sin(aa),
        ]
        lines.append("4 14 " + " ".join(f"{v:.4f}" for v in pts))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_clean_eye_tiles(lib: Library):
    """Create Z-fighting-free integrated kart copies of Mario's eye tiles (e6523152/e6523153) without crop border slivers."""
    for base in ("e6523152.dat", "e6523153.dat"):
        src = lib.path(base)
        out_name = base.replace(".dat", "_print.dat")
        out_lines = []
        for line in src.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("0 Name:"):
                out_lines.append(f"0 Name: {out_name}")
            elif line.startswith(("3 ", "4 ")):
                toks = line.split()
                col = int(toks[1])
                coords = [float(v) for v in toks[2:]]
                zs = coords[2::3]
                # Drop white outer crop-border slivers (z < -17.5 on color 15)
                if col == 15 and max(zs) < -17.3:
                    continue
                # Lift print plane from y=-0.015 to y=-0.35 to eliminate Z-fighting speckles
                for i in range(1, len(coords), 3):
                    if abs(coords[i] + 0.015) < 0.05:
                        coords[i] = -0.35
                out_lines.append(f"{toks[0]} {col} " + " ".join(f"{v:.4f}" for v in coords))
            else:
                out_lines.append(line)
        (PARTS_DIR / out_name).write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def generate_ear_print(out: Path, *, mirror: bool):
    """Approximate the two medium-nougat curves on the stock ear tile."""
    lines = [
        "0 Rounded Ear Tile with Medium Nougat Print",
        f"0 Name: {out.name}",
        "0 BFC CERTIFY CCW",
        "1 16 0 0 0 1 0 0 0 1 0 0 0 1 5520.dat",
    ]
    for center, radii, angles in (
        ((0.0, 3.0), (15.0, 16.0), (18.0, 169.0)),
        ((2.5, 6.0), (8.5, 10.0), (37.0, 155.0)),
    ):
        start, end = angles
        samples = np.deg2rad(np.linspace(start, end, 17))
        arc = np.stack((np.cos(samples), -np.sin(samples)), axis=-1)
        outer = center + arc * (np.asarray(radii) + 0.7)
        inner = center + arc * (np.asarray(radii) - 0.7)
        for i in range(len(samples) - 1):
            points = np.array([outer[i], outer[i + 1], inner[i + 1], inner[i]])
            if mirror:
                points = points[::-1] * [-1, 1]
            xyz = np.column_stack((points[:, 0], np.full(4, -0.10), points[:, 1]))
            lines.append("4 84 " + " ".join(f"{v:.4f}" for v in xyz.flat))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ensure_prints(lib: Library):
    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    generate_cap_dome(lib, PARTS_DIR / "e6523150_print.dat")
    generate_hubcap(lib, "35394.dat", PARTS_DIR / "e6523148_print.dat", is_rear=False)
    generate_hubcap(lib, "44375b.dat", PARTS_DIR / "e6523149_print.dat", is_rear=True)
    generate_exhaust_stripe(lib, PARTS_DIR / "e6559604_print.dat")
    generate_ear_print(PARTS_DIR / "e6523155_print.dat", mirror=False)
    generate_ear_print(PARTS_DIR / "e6540217_print.dat", mirror=True)
    generate_clean_eye_tiles(lib)


if __name__ == "__main__":
    from ldraw.cad.reference_data import StockLibrary
    lib = StockLibrary(Path("build/ldraw/library/ldraw"))
    ensure_prints(lib)
    print("Generated integrated kart print overlays in", PARTS_DIR)
