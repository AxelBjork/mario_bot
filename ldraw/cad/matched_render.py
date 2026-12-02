"""Matched-camera LDraw renderer (locked orthographic scale, ground plane, and lighting)."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

import moderngl

from ldraw.cad.geometry import X, Y, Z
from ldraw.cad.render import Renderer


# Standard matched views in canonical Kart frame (+Z forward, -Y up, +X right)
MATCHED_VIEWS = {
    "front-3q": ((-0.80, -0.58, 0.90), -Y, "Front three-quarter"),
    "rear-3q": ((0.85, -0.58, -0.90), -Y, "Rear three-quarter"),
    "left-profile": ((-1.0, 0.0, 0.0), -Y, "Left profile"),
    "right-profile": ((1.0, 0.0, 0.0), -Y, "Right profile"),
    "front": ((0.0, 0.0, 1.0), -Y, "Front view"),
    "rear": ((0.0, 0.0, -1.0), -Y, "Rear view"),
    "top": ((0.0, -1.0, 0.0), Z, "Top view"),
    "underside": ((0.0, 1.0, 0.0), -Z, "Underside view"),
}


class MatchedRenderer(Renderer):
    """Extends Renderer with locked orthographic scale and ground-plane alignment."""

    def render_matched(
        self,
        placements,
        path: Path,
        forward,
        up,
        title: str,
        *,
        scale_ldu: float = 900.0,
        anchor_world: np.ndarray | None = None,
    ):
        faces, colors = self.scene(placements)
        fwd = np.asarray(forward, dtype=float)
        fwd /= np.linalg.norm(fwd)
        up_vec = np.asarray(up, dtype=float)
        right = np.cross(up_vec, fwd)
        right /= np.linalg.norm(right)
        up_ortho = np.cross(fwd, right)
        camera = np.stack((right, up_ortho, fwd))

        view = faces @ camera.T
        if anchor_world is None:
            low, high = view.min(axis=(0, 1)), view.max(axis=(0, 1))
            center = (high + low) / 2
        else:
            anchor_v = np.asarray(anchor_world, dtype=float) @ camera.T
            low, high = view.min(axis=(0, 1)), view.max(axis=(0, 1))
            center = anchor_v
        view_c = view - center

        width, height = self.size
        aspect = width / height
        z_span = max(float(high[2] - low[2]), 10.0)
        z_mid = float((high[2] + low[2]) / 2 - center[2])
        view_c[:, :, 2] -= z_mid

        normalized = view_c * (2.0 / (aspect * scale_ldu), 2.0 / scale_ldu, -1.8 / z_span)
        normalized[:, :, 1] -= 0.04

        normals = np.cross(view[:, 1] - view[:, 0], view[:, 2] - view[:, 0])
        values = np.concatenate(
            (
                normalized,
                np.repeat(normals[:, None, :], 3, axis=1),
                np.repeat(colors[:, None, :], 3, axis=1),
            ),
            axis=2,
        )
        buf = self.context.buffer(values.astype("f4").tobytes())
        vao = self.context.vertex_array(
            self.program, [(buf, "3f 3f 3f", "coordinates", "surface_normal", "brick_color")]
        )
        self.frame.use()
        self.frame.clear(0.92, 0.94, 0.96, 1.0)
        vao.render(moderngl.TRIANGLES)
        img = Image.frombytes("RGB", self.frame.size, self.frame.read(components=3, alignment=1))
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(self.size, Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, width, 34), fill=(23, 36, 52))
        draw.text((15, 10), title, fill=(255, 255, 255))
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, optimize=True)
        vao.release()
        buf.release()


def tyre_ground_anchor(placements, lib):
    """Compute canonical anchor at midpoint between front/rear axles, resting on tyre ground plane."""
    # Rear axle is near z=0, y=0; find max Y of tyres for ground contact
    ys = []
    zs = []
    for p in placements:
        if any(t in p.part for t in ("44771.dat", "41897.dat")):
            mesh, _ = lib.mesh(p.part)
            pts = (mesh @ p.r.T + p.p).reshape(-1, 3)
            ys.append(float(pts[:, 1].max()))
            zs.append(float(p.p[2]))
    y_ground = max(ys) if ys else 86.1
    z_mid = 0.5 * (min(zs) + max(zs)) if zs else 200.0
    # Center vertically around -110 LDU above ground so full kart + Mario fit comfortably
    return np.array([0.0, y_ground - 180.0, z_mid])


def make_comparison_grid(pairs, out_path: Path, *, cols: int = 2, cell_size=(640, 460)):
    """Combine matched image pairs into a crisp side-by-side comparison sheet."""
    rows = (len(pairs) + cols - 1) // cols
    cw, ch = cell_size
    canvas = Image.new("RGB", (cols * cw, rows * ch), (235, 240, 245))
    for i, img_path in enumerate(pairs):
        im = Image.open(img_path).resize((cw, ch), Image.Resampling.LANCZOS)
        r, c = divmod(i, cols)
        canvas.paste(im, (c * cw, r * ch))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)
