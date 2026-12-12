"""LEGO-set-grade landscape A4 building instructions PDF and stepped LDraw MPD for LEGO 72037 RC Kart."""
from collections import Counter
from dataclasses import replace
from io import BytesIO
import json
from math import atan2, degrees, hypot
from pathlib import Path
from tempfile import TemporaryDirectory

import moderngl
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pymupdf as pdf

from ldraw.cad.geometry import I, Placement, X, Y, Z, rotation
from ldraw.cad.inventory import PALETTE, catalog
from ldraw.cad.kart_procurement import export_provisional_procurement
from ldraw.cad.kart_steps import (
    AFT,
    BUMPER_LAYERS,
    FB,
    bumper_layer,
    FRONT_UP,
    ISO,
    LOW,
    LOW_AFT,
    MARIO_SECTIONS,
    TOP,
    UP,
    build_plan,
    select,
)
from ldraw.cad.pdf import ACCENT, AMBER, FONTS, INK, LINE, PANEL, SECONDARY, WARM, Guide
from ldraw.cad.render import Renderer
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.wiring import compute_wiring

PDF_NAME = "72037-kart-assembly.pdf"
STEP_INDEX = "construction-steps.json"
STEPPED_MPD_NAME = "72037-kart-instructions.mpd"
STOCK_GUIDE_URL = "https://www.lego.com/en-us/service/building-instructions/72037"
MOTOR_MEASUREMENTS_URL = (
    "https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor"
)

# Exact physical LEGO stud pitch in PDF points (1 stud = 8.0 mm = 22.677165 pt on A4).
PT_PER_MM = 72.0 / 25.4
STUD_PT = 8.0 * PT_PER_MM

LEAD_COLORS = ("#d95f02", "#6a3d9a", "#00897b")
MARK_BLUE = "#00559b"
ARROW_GREEN = "#1b9e4b"
REMOVE_RED = "#e0311e"

# Page palette inspired by official LEGO Technic / 72037 instructions (print-friendly light tint).
BG_PAGE = (0.915, 0.940, 0.960)
BG_PAGE_RGB = (0.915, 0.940, 0.960)
BG_SUB = (0.985, 0.972, 0.935)
BORDER_SUB = (0.85, 0.75, 0.52)
LEGO_BLUE = (0.00, 0.34, 0.62)
LEGO_RED = (0.78, 0.14, 0.14)
LEGO_GOLD = (0.96, 0.78, 0.00)
CARD_BG = (0.985, 0.990, 0.996)
CARD_BORDER = (0.73, 0.79, 0.85)
CHECK_BG = (0.92, 0.97, 0.93)
CHECK_INK = (0.09, 0.42, 0.21)

# Technic length metadata: part_stem -> (kind, length_studs, badge_label, has_stop, is_thin)
TECHNIC_LENGTHS = {
    # Axles
    "32062": ("axle", 2.0, "2", False, False),
    "4519": ("axle", 3.0, "3", False, False),
    "3705": ("axle", 4.0, "4", False, False),
    "87083": ("axle", 4.0, "4", True, False),
    "32073": ("axle", 5.0, "5", False, False),
    "32209": ("axle", 5.5, "5.5", True, False),
    "3706": ("axle", 6.0, "6", False, False),
    "44294": ("axle", 7.0, "7", False, False),
    "3707": ("axle", 8.0, "8", False, False),
    # Straight liftarms
    "43857": ("beam", 2.0, "2", False, False),
    "32523": ("beam", 3.0, "3", False, False),
    "32316": ("beam", 5.0, "5", False, False),
    "32063": ("beam", 6.0, "6", False, True),
    "32524": ("beam", 7.0, "7", False, False),
    "32065": ("beam", 7.0, "7", False, True),
    "40490": ("beam", 9.0, "9", False, False),
    "32525": ("beam", 11.0, "11", False, False),
    "41239": ("beam", 13.0, "13", False, False),
    "32278": ("beam", 15.0, "15", False, False),
}

PART_NAMES = {
    "10928": "8T spur gear",
    "11477": "1 × 2 curved slope",
    "15038": "Original rear rim",
    "15068": "2 × 2 curved slope",
    "15100": "Right-angle pin connector",
    "15573": "1 × 2 jumper plate",
    "22169": "88013 L motor",
    "2741": "Original steering wheel",
    "3001": "2 × 4 brick",
    "3002": "2 × 3 brick",
    "3004": "1 × 2 brick",
    "3005": "1 × 1 brick",
    "3008": "1 × 8 brick",
    "3010": "1 × 4 brick",
    "3020": "2 × 4 plate",
    "3021": "2 × 3 plate",
    "3022": "2 × 2 plate",
    "3023": "1 × 2 plate",
    "3024": "1 × 1 plate",
    "3031": "4 × 4 plate",
    "3032": "4 × 6 plate",
    "3034": "2 × 8 plate",
    "3035": "4 × 8 plate",
    "3036": "6 × 8 plate",
    "3069b": "1 × 2 smooth tile",
    "3070b": "1 × 1 smooth tile",
    "32002": "3/4 pin",
    "32016": "Angled connector #3",
    "32056": "Thin 3 × 3 elbow",
    "32062": "2L notched axle",
    "32063": "Thin 6L beam",
    "32065": "Thin 7L beam",
    "32073": "5L axle",
    "32123b": "Half bush",
    "32140": "2 × 4 L-beam",
    "32192": "Angled connector #4 (135°)",
    "32209": "5.5L stop axle",
    "32278": "15L beam",
    "32316": "5L beam",
    "32523": "3L beam",
    "32524": "7L beam",
    "32525": "11L beam",
    "3460": "1 × 8 plate",
    "35394": "Original front hubcap",
    "3623": "1 × 3 plate",
    "3648b": "24T spur gear",
    "3673": "2L smooth pin",
    "3701": "1 × 4 Technic brick",
    "3705": "4L axle",
    "3706": "6L axle",
    "3707": "8L axle",
    "3710": "1 × 4 plate",
    "3713": "Full bush",
    "3737": "10L axle",
    "3738": "2 × 8 Technic plate",
    "3743": "1 × 4 gear rack",
    "3795": "2 × 6 plate",
    "39793": "3 × 3 corner block",
    "4032a": "2 × 2 round axle plate",
    "40490": "9L beam",
    "41239": "13L beam",
    "41897": "Original front tyre",
    "42003": "Axle & pin cross block",
    "4274": "Half pin w/ stud",
    "42924": "3L friction pin",
    "43093": "Axle pin",
    "43857": "2L beam",
    "44294": "7L axle",
    "44771": "Original rear tyre",
    "44861": "1 × 2 C-clip plate",
    "4519": "3L axle",
    "48336": "1 × 2 handle-bar plate",
    "54200": "1 × 1 cheese slope",
    "56908": "Original front rim",
    "60483": "2L axle-pin beam",
    "60484": "3 × 3 T-beam",
    "61332": "2L friction pin",
    "63864": "1 × 3 smooth tile",
    "6536": "Perpendicular axle sleeve",
    "6541": "1 × 1 Technic brick",
    "87083": "4L stop axle",
    "89678": "Friction half pin w/ stud",
    "93273": "1 × 4 double curve",
    "e6523148_print": "Original yellow front hubcap",
    "e6523149_print": "Original yellow rear hubcap",
    "t1116c01": "BuWizz 3.0 Pro hub",
    "t1190c01": "BuWizz drive motor",
}

BL_OVERRIDE = {
    "22169": "88013 / 22169",
    "4032a": "4032",
    "42924": "6558 (3L pin)",
    "43093": "43093 (axle pin)",
    "61332": "2780 (2L pin)",
    "87083": "87083 (4L stop)",
    "32123b": "4265c",
    "e6523148_print": "35394pb01 (72037)",
    "e6523149_print": "44375bpb01 (72037)",
    "t1116c01": "BuWizz 3.0 Pro",
    "t1190c01": "BuWizz Motor",
}

COLOR_NAMES = {
    **{k: v[0] for k, v in PALETTE.items()},
    0: "Black",
    1: "Blue",
    4: "Red",
    14: "Yellow",
    15: "White",
    19: "Tan",
    71: "Light Gray",
    72: "Dark Gray",
    256: "Black Rubber",
}


def _dilate_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    """Fast numpy circular morphological dilation for crisp highlight outlines."""
    H, W = mask.shape
    out = mask.copy()
    r2 = radius * radius
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if (dx or dy) and dx * dx + dy * dy <= r2:
                ys = slice(max(0, dy), H + min(0, dy))
                xs = slice(max(0, dx), W + min(0, dx))
                ys2 = slice(max(0, -dy), H + min(0, -dy))
                xs2 = slice(max(0, -dx), W + min(0, -dx))
                out[ys, xs] |= mask[ys2, xs2]
    return out


class InstructionRenderer(Renderer):
    """Official-LEGO-style edge-lined ModernGL renderer with true brick colors & yellow highlight outlines.

    Backwards-compatible with fixture_package.py while powering the landscape kart instruction booklet
    and per-part visibility auditing.
    """

    def __init__(self, library, scratch: Path, *, jpeg_quality: int = 88, size: tuple[int, int] = (1040, 720)):
        super().__init__(library, size=size)
        self.scratch = scratch
        self.jpeg_quality = jpeg_quality
        self.label_font = ImageFont.load_default(size=22)
        self.small_font = ImageFont.load_default(size=17)
        self.icons = {}
        self._fbos = {}
        self.last_part_pixels: dict[str, int] = {}
        self.step_part_pixels: dict[str, int] = {}

        # Single-pass MRT triangle shader (color + depth-tested new-part mask & per-part ID).
        self.mrt_prog = self.context.program(
            vertex_shader="""
                #version 330
                in vec3 coordinates;
                in vec3 surface_normal;
                in vec3 brick_color;
                in vec3 mask_tag;
                out vec3 n;
                out vec3 color;
                out vec3 mtag;
                void main() {
                    gl_Position = vec4(coordinates, 1.0);
                    n = surface_normal;
                    color = brick_color;
                    mtag = mask_tag;
                }
            """,
            fragment_shader="""
                #version 330
                in vec3 n;
                in vec3 color;
                in vec3 mtag;
                layout(location = 0) out vec4 result;
                layout(location = 1) out vec4 mask_out;
                void main() {
                    vec3 normal = normalize(n);
                    if (!gl_FrontFacing) normal = -normal;
                    float key = max(dot(normal, normalize(vec3(-0.50, 0.80, 0.65))), 0.0);
                    float fill = max(dot(normal, normalize(vec3(0.85, 0.20, 0.45))), 0.0);
                    float rim = max(dot(normal, normalize(vec3(0.0, -0.45, 0.85))), 0.0);
                    vec3 rgb = color * (0.66 + 0.30 * key + 0.13 * fill + 0.04 * rim) + 0.07 * pow(key, 3.0);
                    result = vec4(clamp(rgb, 0.0, 1.0), 1.0);
                    mask_out = vec4(mtag, 1.0);
                }
            """,
        )
        # Depth-biased LDraw type-2 edge-line shader.
        self.edge_prog = self.context.program(
            vertex_shader="""
                #version 330
                in vec3 coordinates;
                in vec3 edge_color;
                out vec3 color;
                void main() {
                    gl_Position = vec4(coordinates.xy, coordinates.z - 0.0022, 1.0);
                    color = edge_color;
                }
            """,
            fragment_shader="""
                #version 330
                in vec3 color;
                layout(location = 0) out vec4 result;
                void main() {
                    result = vec4(color, 1.0);
                }
            """,
        )

    def reset_step_audit(self):
        self.last_part_pixels = {}
        self.step_part_pixels = {}

    def _get_fbo(self, size: tuple[int, int]):
        if size not in self._fbos:
            W, H = size[0] * 2, size[1] * 2
            color_tex = self.context.texture((W, H), 3)
            mask_tex = self.context.texture((W, H), 3)
            depth_rb = self.context.depth_renderbuffer((W, H))
            fbo_mrt = self.context.framebuffer(color_attachments=[color_tex, mask_tex], depth_attachment=depth_rb)
            fbo_col = self.context.framebuffer(color_attachments=[color_tex], depth_attachment=depth_rb)
            self._fbos[size] = (fbo_mrt, fbo_col, color_tex, mask_tex, depth_rb, W, H)
        return self._fbos[size]

    def _edge_rgb(self, code: int, parent_color: int) -> np.ndarray:
        if code == 24:
            base = parent_color
        elif code <= -1000:
            base = -(code + 1000)
        else:
            rgb = tuple(self.lib.colors.get(code, ("", b"\x30\x30\x30"))[1])
            return np.array(rgb, dtype=np.float32) / 255.0
        if base in (0, 256):
            return np.array([0.58, 0.62, 0.66], dtype=np.float32)  # Crisp silver edges on Black/Rubber
        if base == 72:
            return np.array([0.16, 0.18, 0.21], dtype=np.float32)  # Crisp dark edges on Dark Gray
        raw = self.lib.edge_colors.get(base)
        if raw is not None:
            return np.array(tuple(raw), dtype=np.float32) / 255.0 * 0.82
        return np.array([0.16, 0.18, 0.20], dtype=np.float32)

    def render_image(
        self,
        placed: list[Placement],
        new: list[Placement] | None = None,
        *,
        view=ISO,
        up=UP,
        annotate=None,
        warn=None,
        frame_parts: list[Placement] | None = None,
        size: tuple[int, int] | None = None,
        bg: tuple[float, float, float] = BG_PAGE_RGB,
        soften_prev: float = 0.14,
        pad_factor: float = 1.12,
        outline_new: bool = True,
        audit_ids: bool = False,
    ) -> Image.Image:
        """Render placements with true LEGO colors, LDraw type-2 edge lines, and yellow highlight outlines."""
        placed = list(placed)
        out_size = size or self.size
        fbo_mrt, fbo_col, color_tex, mask_tex, _, W, H = self._get_fbo(out_size)

        new_set = None if new is None else {p.name for p in new}
        warn_set = set(warn) if warn else set()

        # Assign per-part IDs (1..255) for optional visibility auditing of new parts.
        new_id_map: dict[str, int] = {}
        id_to_name: dict[int, str] = {}
        if audit_ids and new is not None:
            for idx, pt in enumerate(new, 1):
                if idx <= 255 and pt.name not in new_id_map:
                    new_id_map[pt.name] = idx
                    id_to_name[idx] = pt.name

        faces_l, cols_l, mtag_l = [], [], []
        edges_l, ecols_l = [], []
        tri_counts = []
        for p in placed:
            mesh, vc = self.lib.mesh(p.part)
            is_warn = p.name in warn_set
            is_new = (new_set is not None) and (p.name in new_set)
            tri_counts.append((p, len(mesh)))
            if len(mesh):
                wf = mesh @ p.r.T + p.p
                cc = np.where(vc == 16, p.color, vc)
                rgb = np.zeros((len(cc), 3), dtype=np.float32)
                if is_warn:
                    rgb[:] = (0.91, 0.22, 0.11)
                else:
                    for code in np.unique(cc):
                        rgb[cc == code] = (
                            np.array(tuple(self.lib.colors.get(int(code), ("", b"\x86\x91\xa0"))[1]), dtype=np.float32)
                            / 255.0
                        )
                    if new_set is not None and not is_new and soften_prev > 0:
                        rgb = rgb * (1.0 - soften_prev) + np.array([0.85, 0.87, 0.90], dtype=np.float32) * soften_prev
                faces_l.append(wf)
                cols_l.append(rgb)
                tag = np.zeros((len(mesh), 3), dtype=np.float32)
                if is_warn:
                    tag[:, 1] = 1.0  # Red/coral highlight outline for parts to remove
                elif is_new:
                    if p.color == 14:
                        tag[:, 1] = 1.0  # Coral-red outline for yellow parts so they pop cleanly
                    else:
                        tag[:, 0] = 1.0  # Classic LEGO vivid yellow outline
                if audit_ids and p.name in new_id_map:
                    tag[:, 2] = new_id_map[p.name] / 255.0
                mtag_l.append(tag)

            es, ec = self.lib.edges(p.part)
            if len(es):
                we = es @ p.r.T + p.p
                ergb = np.zeros((len(ec), 3), dtype=np.float32)
                if is_warn:
                    ergb[:] = (0.35, 0.06, 0.04)
                else:
                    for code in np.unique(ec):
                        cval = self._edge_rgb(int(code), p.color)
                        if new_set is not None and not is_new and soften_prev > 0:
                            cval = cval * (1.0 - soften_prev * 0.7) + np.array([0.62, 0.65, 0.68], dtype=np.float32) * (soften_prev * 0.7)
                        ergb[ec == code] = cval
                edges_l.append(we)
                ecols_l.append(ergb)

        faces = np.concatenate(faces_l)
        colors = np.concatenate(cols_l)
        mtags = np.concatenate(mtag_l)

        fwd = np.asarray(view, dtype=float)
        fwd /= np.linalg.norm(fwd)
        right = np.cross(up, fwd)
        if np.linalg.norm(right) < 1e-8:
            right = np.cross(Z, fwd)
        right /= np.linalg.norm(right)
        u = np.cross(fwd, right)
        cam = np.stack((right, u, fwd))

        view_faces = faces @ cam.T
        all_low, all_high = view_faces.min(axis=(0, 1)), view_faces.max(axis=(0, 1))

        # Optional tight framing around frame_parts while STILL rendering the entire accumulated kart!
        if frame_parts:
            frame_pts = []
            for fp in frame_parts:
                fm, _ = self.lib.mesh(fp.part)
                if len(fm):
                    fv = (fm @ fp.r.T + fp.p) @ cam.T
                    frame_pts.append(fv.min(axis=(0, 1)))
                    frame_pts.append(fv.max(axis=(0, 1)))
            if frame_pts:
                farr = np.asarray(frame_pts)
                low, high = farr.min(axis=0), farr.max(axis=0)
            else:
                low, high = all_low, all_high
        else:
            low, high = all_low, all_high

        mid = (high + low) / 2.0
        # Keep Z span covering the FULL rendered scene so nothing clips in depth!
        z_mid = (all_high[2] + all_low[2]) / 2.0
        z_span = max(all_high[2] - all_low[2], 1.0)
        mid_shift = np.array([mid[0], mid[1], z_mid])

        centered = view_faces - mid_shift
        width, height = out_size
        aspect = width / height
        scale = pad_factor * max((high[0] - low[0]) / aspect, high[1] - low[1], 40.0)
        norm_scale = np.array([2.0 / (aspect * scale), 2.0 / scale, -1.75 / z_span])
        ndc = centered * norm_scale

        normals = np.cross(view_faces[:, 1] - view_faces[:, 0], view_faces[:, 2] - view_faces[:, 0])
        normals = np.repeat(normals[:, None, :], 3, axis=1)
        start = 0
        for p, n_tri in tri_counts:
            end = start + n_tri
            sm = self.lib.smooth_shell_normals(p.part)
            if sm is not None:
                normals[start:end] = sm @ (cam @ p.r).T
            start = end

        vdata = np.concatenate(
            (
                ndc,
                normals,
                np.repeat(colors[:, None, :], 3, axis=1),
                np.repeat(mtags[:, None, :], 3, axis=1),
            ),
            axis=2,
        ).astype("f4")
        vbo = self.context.buffer(vdata.tobytes())
        vao = self.context.vertex_array(
            self.mrt_prog,
            [(vbo, "3f 3f 3f 3f", "coordinates", "surface_normal", "brick_color", "mask_tag")],
        )
        fbo_mrt.use()
        fbo_mrt.clear(0.0, 0.0, 0.0, 1.0)
        fbo_col.use()
        self.context.depth_mask = False
        fbo_col.clear(*bg, 1.0)
        self.context.depth_mask = True
        fbo_mrt.use()
        vao.render(moderngl.TRIANGLES)
        vao.release()
        vbo.release()

        if edges_l:
            fbo_col.use()
            edges = np.concatenate(edges_l)
            ecols = np.concatenate(ecols_l)
            endc = (edges @ cam.T - mid_shift) * norm_scale
            edata = np.concatenate((endc, np.repeat(ecols[:, None, :], 2, axis=1)), axis=2).astype("f4")
            evbo = self.context.buffer(edata.tobytes())
            evao = self.context.vertex_array(self.edge_prog, [(evbo, "3f 3f", "coordinates", "edge_color")])
            self.context.line_width = 1.6
            evao.render(moderngl.LINES)
            evao.release()
            evbo.release()

        rgb_img = np.frombuffer(color_tex.read(alignment=1), dtype=np.uint8).reshape(H, W, 3)[::-1].copy()

        mask_arr = None
        if (outline_new and (new_set is not None or warn_set)) or audit_ids:
            mask_arr = np.frombuffer(mask_tex.read(alignment=1), dtype=np.uint8).reshape(H, W, 3)[::-1]

        if audit_ids and mask_arr is not None and id_to_name:
            id_ch = mask_arr[:, :, 2]
            counts = np.bincount(id_ch.ravel(), minlength=256)
            self.last_part_pixels = {name: int(counts[pid]) // 4 for pid, name in id_to_name.items()}
            for name, px in self.last_part_pixels.items():
                if px > self.step_part_pixels.get(name, 0):
                    self.step_part_pixels[name] = px
        elif audit_ids:
            self.last_part_pixels = {}

        if outline_new and mask_arr is not None:
            m_gold = mask_arr[:, :, 0] > 128
            m_coral = mask_arr[:, :, 1] > 128
            m_any = m_gold | m_coral
            if np.any(m_any):
                inner_gold = _dilate_mask(m_gold, 5) & (~m_any)
                inner_coral = _dilate_mask(m_coral, 5) & (~m_any) & (~inner_gold)
                outer_rim = _dilate_mask(m_any, 7) & (~m_any) & (~inner_gold) & (~inner_coral)
                rgb_img[outer_rim] = (34, 40, 48)
                rgb_img[inner_gold] = (255, 212, 0)
                rgb_img[inner_coral] = (232, 46, 36)

        image = Image.fromarray(rgb_img).resize(out_size, Image.Resampling.LANCZOS)
        if annotate is not None:
            draw = ImageDraw.Draw(image)

            def project(point):
                x, y, _ = np.asarray(point, dtype=float) @ cam.T - mid_shift
                return width / 2.0 + x * height / scale, height / 2.0 - y * height / scale

            annotate(draw, project)
        return image

    def picture(
        self,
        placed,
        new=None,
        *,
        view=ISO,
        up=UP,
        annotate=None,
        icon=False,
        warn=None,
        frame_parts=None,
        size=None,
        bg=BG_PAGE_RGB,
        soften_prev=0.14,
        pad_factor=1.12,
        outline_new=True,
        audit_ids=False,
    ) -> bytes:
        img = self.render_image(
            placed,
            new=new,
            view=view,
            up=up,
            annotate=annotate,
            warn=warn,
            frame_parts=frame_parts,
            size=(340, 220) if icon else size,
            bg=(1.0, 1.0, 1.0) if icon else bg,
            soften_prev=0.0 if icon else soften_prev,
            pad_factor=1.16 if icon else pad_factor,
            outline_new=False if icon else outline_new,
            audit_ids=audit_ids,
        )
        if icon:
            img.thumbnail((200, 130), Image.Resampling.LANCZOS)
        stream = BytesIO()
        img.save(stream, format="JPEG", quality=self.jpeg_quality if not icon else 88, subsampling=0)
        return stream.getvalue()

    def icon(self, part: Placement) -> bytes:
        key = ("single", part.part, part.color)
        if key not in self.icons:
            self.icons[key] = self.picture(
                [Placement(part.name, part.part, part.color, np.zeros(3), I)],
                new=None,
                view=(1.0, -0.82, 1.05),
                icon=True,
            )
        return self.icons[key]

    def group_icon(self, key: str, placements: list[Placement], view=ISO) -> bytes:
        ckey = ("group", key)
        if ckey not in self.icons:
            self.icons[ckey] = self.picture(placements, new=None, view=view, icon=True)
        return self.icons[ckey]

    def arrow(self, draw, start, end, color=ARROW_GREEN):
        sx, sy = start
        x, y = end
        d = hypot(x - sx, y - sy)
        if d < 4:
            return
        a, b = (x - sx) / d, (y - sy) / d
        # Crisp LEGO-style green/blue arrow with white halo.
        head_len = min(16.0, max(10.0, d * 0.35))
        head_w = head_len * 0.56
        bx, by = x - head_len * a, y - head_len * b
        draw.line((sx, sy, bx, by), fill="white", width=9)
        draw.polygon(
            (
                (x + 2 * a, y + 2 * b),
                (bx + (head_w + 3) * b, by - (head_w + 3) * a),
                (bx - (head_w + 3) * b, by + (head_w + 3) * a),
            ),
            fill="white",
        )
        draw.line((sx, sy, bx + 2 * a, by + 2 * b), fill=color, width=4)
        draw.polygon(
            ((x, y), (bx + head_w * b, by - head_w * a), (bx - head_w * b, by + head_w * a)),
            fill=color,
        )

    def front_indicator(self, draw, project):
        x, y = project(Z)
        u, v = project(np.zeros(3))
        length = hypot(x - u, y - v)
        if length < 1e-8:
            return
        dx, dy = (x - u) / length, (y - v) / length
        draw.rounded_rectangle((14, 14, 96, 92), radius=10, fill="white", outline="#7f93a4", width=2)
        cx, cy = 55, 45
        self.arrow(draw, (cx - 19 * dx, cy - 19 * dy), (cx + 18 * dx, cy + 18 * dy), color=MARK_BLUE)
        draw.text((55, 76), "FRONT", font=self.small_font, fill=MARK_BLUE, anchor="mm")

    def markers(self, points=(), paths=(), arrows=(), front=True, arrow_color=ARROW_GREEN):
        def annotate(draw, project):
            for route, color in paths:
                xy = [project(p) for p in route]
                draw.line(xy, fill="white", width=12, joint="curve")
                draw.line(xy, fill=color, width=6, joint="curve")
            for start, end in arrows:
                self.arrow(draw, project(start), project(end), color=arrow_color)
            for point, label, color in points:
                x, y = project(point)
                draw.ellipse((x - 16, y - 16, x + 16, y + 16), outline="white", width=7)
                draw.ellipse((x - 16, y - 16, x + 16, y + 16), outline=color, width=4)
                if label:
                    draw.text((x + 21, y - 18), label, fill=color, font=self.label_font, stroke_width=4, stroke_fill="white")
            if front:
                self.front_indicator(draw, project)

        return annotate


def _side_of(piece: Placement) -> str:
    return "left" if piece.p[0] < 0 else "right"


def _focused(step, placements, side):
    if step.special == "front-stack":
        keys = ("knuckle", "kingpin", "end bearing", "spindle", "original rim", "original tyre", "outer thrust collar", "hubcap adapter", "original yellow hubcap")
        return [p for p in placements if p.name.startswith(f"{side} ") and any(k in p.name for k in keys)]
    if step.special == "front-kingpin":
        keys = ("knuckle", "kingpin", "end bearing")
        return [p for p in placements if p.name.startswith(f"{side} ") and any(k in p.name for k in keys)]
    if step.special == "rear-wheel":
        keys = ("rim", "tyre", "outer bearing T", "wheel axle", "wheel outer collar", "wheel cap thrust collar", "stock rear hubcap", "rear hubcap adapter")
        return [p for p in placements if any(f"drive-{side} {k}" in p.name for k in keys)]
    return [p for p in placements if _side_of(p) == side or p.part in ("22169.dat", "t1116c01.dat")]


def _stock_id(name: str) -> int | None:
    if "(#" in name and name.endswith(")"):
        try:
            return int(name.rsplit("(#", 1)[1][:-1])
        except ValueError:
            return None
    return None


def _donor_bench_prep_images(kart, stock_secs, painter: InstructionRenderer, kind: str, panel_size):
    """Render unmistakable Before (red-orange parts to remove) | After (clean adapted shell) bench-prep images."""
    if kind == "bench-prep-pods":
        ksec, ssecs, view = "left-pod", ["left-side-pod"], (1.05, 0.45, -0.50)
        cap1 = "1. Left side pod (inside view) · remove the 10 red-orange pieces"
        cap2 = "2. Clean adapted pod · repeat mirrored on the right side pod"
    elif kind == "bench-prep-bumper":
        ksec, ssecs, view = "front-bumper-shoulders", ["blue-lower-bumper", "white-front-shoulders"], (0.68, -0.58, -1.08)
        cap1 = "1. Rear/inside view · remove the 29 red-orange internal pieces"
        cap2 = "2. Clean adapted blue bumper & white shoulders (178 pcs kept)"
    else:
        ksec, ssecs, view = "front-hood", ["red-front-hood"], (0.65, 0.85, -0.95)
        cap1 = "1. Underside view · remove the 19 red-orange rear spine bricks"
        cap2 = "2. Clean adapted red front hood (107 pcs kept · front hinge intact)"

    kept_ids = {_stock_id(p.name) for p in kart.sections[ksec] if _stock_id(p.name) is not None}
    orig = [p for s in ssecs for p in stock_secs[s]]
    removed = [p for p in orig if _stock_id(p.name) not in kept_ids]
    kept = [p for p in orig if _stock_id(p.name) in kept_ids]
    warn_names = {p.name for p in removed}

    pic_before = painter.picture(
        orig,
        new=None,
        view=view,
        warn=warn_names,
        size=panel_size,
        bg=BG_SUB,
        annotate=painter.markers(front=True),
    )
    pic_after = painter.picture(
        kept,
        new=None,
        view=view,
        size=panel_size,
        bg=BG_SUB,
        annotate=painter.markers(front=True),
    )
    return [(pic_before, cap1), (pic_after, cap2)]


def detail_images(
    kart,
    painter: InstructionRenderer,
    chapter: str,
    operation,
    new: list[Placement],
    previous: list[Placement],
    wiring: dict,
    rolling: list[Placement],
    stock_secs: dict | None = None,
    *,
    audit_ids: bool = False,
):
    """Build 1 wide or 2 side-by-side high-resolution LEGO-style step diagrams."""
    special = operation.special
    bg = BG_SUB if operation.subassembly or special.startswith("bench-prep-") else BG_PAGE_RGB
    wide_size = (1400, 760)
    dual_size = (900, 740)

    # Bench-prep donor shell modification pages (Before red-orange | After clean).
    if special in ("bench-prep-pods", "bench-prep-bumper", "bench-prep-hood"):
        if stock_secs is None:
            _, _, _, _, _, _, stock_secs = build_stock_reference()
        return _donor_bench_prep_images(kart, stock_secs, painter, special, dual_size)

    if special.startswith("open-bumper-"):
        index = int(special.rsplit("-", 1)[1])
        donor = [(FB, p) for p in kart.sections[FB] if "(#" in p.name]
        layers = [select(donor, bumper_layer(ids)) for ids in BUMPER_LAYERS]
        removed = {p.name for layer in layers[:index] for p in layer}
        before = [p for _, p in donor if p.name not in removed]
        lift = {p.name for p in layers[index]}
        after = [p for p in before if p.name not in lift]
        return [
            (painter.picture(before, None, warn=lift, view=operation.view, size=dual_size),
             f"Set aside the {len(lift)} red-orange pieces for refitting"),
            (painter.picture(after, None, view=operation.view, size=dual_size),
             f"Keep these {len(after)} pieces together"),
        ]

    if special == "wiring":
        paths = [(route["waypoints_ldu"], color) for route, color in zip(wiring["routes"], LEAD_COLORS, strict=True)]
        hub = next(p for p in rolling if p.name == "BuWizz hub")
        ports = kart.lib.references(hub.part, lambda n: n == "s/t1001s01.dat", hub.p, hub.r)
        plugs = [Placement(f"PF {i}", "58124c01.dat", 71, pos - 16 * Y, r)
                 for i, (pos, r, _) in enumerate(ports)]
        pu = list(kart.lib.references(hub.part, lambda n: n == "t1117.dat", hub.p, hub.r))
        pos, r, _ = pu[wiring["pu_port_index"]]
        _, plug_r, _ = next(kart.lib.references("22169c01.dat", lambda n: n == "23816a.dat"))
        orientation = r @ rotation(X, -90) @ plug_r
        depth = (kart.lib.mesh("23816a.dat")[0] @ orientation.T)[:, :, 1].max()
        plugs.append(Placement("PU 3", "23816a.dat", 71, pos - depth * Y, orientation))
        points = [(route[-1], label, color) for (route, color), label in zip(paths, ("PF 1", "PF 0", "PU 3"), strict=True)]
        lengths = "  ·  ".join(f"{r['name']} {r['length_mm']:.1f} mm" for r in wiring["routes"])
        return [
            (painter.picture([*rolling, *plugs], None, view=TOP, up=FRONT_UP, size=dual_size,
                             annotate=painter.markers(paths=paths)), lengths),
            (painter.picture([*rolling, *plugs], None, view=(-0.48, -1.6, 0.62), size=dual_size,
                             frame_parts=[hub, *plugs], pad_factor=1.6,
                             annotate=painter.markers(points, paths=paths)),
             "Boot exits · leave slack for the plug latches and the moving bar"),
        ]

    if special in ("cradle-pins", "hub-pins"):
        views = []
        for side, sign in (("Left", -1), ("Right", 1)):
            added = [p for p in new if sign * p.p[0] > 0]
            base = [p for p in previous if sign * p.p[0] > 0 or p.name == "BuWizz hub"]
            def offset(p):
                if "cradle spine" in p.name:
                    return 0 * X
                if "rear fork" in p.name:
                    return -36 * Y
                return sign * (-32 if "cheek" in p.name else 36) * X
            moved = [replace(p, p=p.p + offset(p)) for p in added]
            arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True) if np.any(offset(p))]
            view = (sign * abs(operation.view[0]), *operation.view[1:])
            views.append((painter.picture([*base, *moved], added, view=view, size=dual_size, bg=bg,
                                          annotate=painter.markers(arrows=arrows)), f"{side} side · mating faces"))
        return views

    # Decide full rendered scene vs focused subassembly scene!
    # Main-kart steps render the FULL accumulated kart (rolling) so nothing ever floats detached,
    # while zoom_focus=True frames the orthographic camera tightly around (previous + new)!
    use_full_kart = (not operation.context_only) and (not operation.subassembly) and (not operation.paired) and bool(rolling)
    scene_prev = rolling if use_full_kart else previous
    frame_base = [*previous, *new] if (use_full_kart and operation.zoom_focus) else None
    pad = 1.30 if frame_base is not None else 1.14
    installed = [*scene_prev, *new]
    anchor_names = (
        {
            p.name
            for p in select(((sec, pt) for sec, pieces in kart.sections.items() for pt in pieces), operation.anchor)
        }
        if operation.anchor
        else set()
    )

    if special == "hood-hinge-tie":
        hood_stock = [p for p in kart.sections["front-hood"] if "(#" in p.name]
        moved = [replace(p, p=p.p + np.array([0.0, 38.0, 0.0])) for p in new]
        arrows = [(q.p, p.p) for q, p in zip(moved, new, strict=True)]
        p1 = painter.picture(
            [*hood_stock, *moved],
            new,
            view=operation.view,
            size=dual_size,
            bg=BG_SUB,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        p2 = painter.picture(
            [*hood_stock, *new],
            new,
            view=operation.view,
            size=dual_size,
            bg=BG_SUB,
            annotate=painter.markers(),
        )
        return [(p1, "Press the 2 × 2 plate onto the underside hinge"), (p2, "In place")]

    if operation.attach:
        moving = select(
            ((section, p) for section, pieces in kart.sections.items() for p in pieces),
            operation.attach,
        )
        moving_names = {p.name for p in moving}
        base_full = [p for p in (rolling if rolling else previous) if p.name not in moving_names]
        delta = np.asarray(operation.spread, dtype=float)
        if operation.paired:
            out = []
            for side, sign in (("left", -1), ("right", 1)):
                s_moving = [p for p in moving if _side_of(p) == side]
                s_base = [p for p in previous if _side_of(p) == side and p.name not in moving_names]
                s_full_base = [p for p in base_full if p.name not in moving_names]
                delta = np.asarray(operation.spread) * [sign, 1, 1]
                lifted = [replace(p, p=p.p + delta) for p in s_moving]
                ctr = np.mean([p.p for p in s_moving], axis=0)
                view = (sign * abs(operation.view[0]), *operation.view[1:])
                fp = [*s_base, *lifted, *s_moving]
                out.append((
                    painter.picture(
                        [*s_full_base, *lifted],
                        s_moving,
                        view=view,
                        size=dual_size,
                        frame_parts=fp,
                        pad_factor=1.34,
                        annotate=painter.markers(arrows=[(ctr + delta, ctr)]),
                    ),
                    f"{side.capitalize()} side · press inward onto both anchors" if delta[0] else f"{side.capitalize()} side · press straight down onto the two black bricks",
                ))
            return out

        lifted = [replace(p, p=p.p + delta) for p in moving]
        center = np.mean([p.p for p in moving], axis=0)
        fp_exp = [*previous, *lifted, *moving] if operation.zoom_focus else None
        fp_end = [*previous, *moving] if operation.zoom_focus else None
        return [
            (
                painter.picture(
                    [*base_full, *lifted],
                    moving,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_exp,
                    pad_factor=1.32 if fp_exp else 1.14,
                    annotate=painter.markers(arrows=[(center + delta, center)]),
                ),
                "Raise from below" if delta[1] > 0 else "Slide back from the front" if delta[2] else "Lower assembly into place",
            ),
            (
                painter.picture(
                    [*base_full, *moving],
                    moving,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_end,
                    pad_factor=1.32 if fp_end else 1.14,
                    annotate=painter.markers(),
                ),
                "Seated in place",
            ),
        ]

    if special == "join-drives":
        # Show both rear drive units sliding smoothly inward onto the central chassis rails!
        moved_pins = []
        arrows = []
        for p in new:
            sx = -1.0 if p.p[0] < 0 else 1.0
            q = replace(p, p=p.p + np.array([sx * 48.0, 0.0, 0.0]))
            moved_pins.append(q)
            arrows.append((q.p, p.p))
        p_exp = painter.picture(
            [*scene_prev, *moved_pins],
            new,
            view=ISO,
            size=dual_size,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        p_done = painter.picture(
            installed,
            new,
            view=ISO,
            size=dual_size,
            annotate=painter.markers(),
        )
        return [(p_exp, "Push two black pins in on each side"), (p_done, "Both rear drive units joined")]

    if special == "pinion-mesh":
        moved = []
        arrows = []
        for p in new:
            if p.name == "steering primary shaft":
                q = replace(p, p=p.p - 152 * Z)
            else:
                q = p
            moved.append(q)
            if not np.allclose(q.p, p.p):
                arrows.append((q.p, p.p))
        p_exp = painter.picture(
            [*previous, *moved],
            new,
            view=(-0.92, -0.44, 0.56),
            size=dual_size,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        sec_parts = [
            p
            for p in [*previous, *new]
            if not (
                p.p[0] < -15.0
                and any(
                    k in p.name
                    for k in ("spine", "cheek", "cradle leg", "motor lower rail", "vertical strap", "strap ", "mount pin", "hard stop")
                )
            )
        ]
        p_sec = painter.picture(sec_parts, new, view=(-0.94, -0.22, 0.35), size=dual_size, annotate=painter.markers())
        return [
            (p_exp, "Slide the 7L axle in from the rear"),
            (p_sec, "Cutaway · gear teeth mesh with rack & red arm points UP at 12 o'clock"),
        ]

    if special in ("hub-bench", "motor-mount"):
        body = next(p for p in new if p.part in ("t1116c01.dat", "22169.dat"))
        pictures = []
        for side, sign in (("Left", -1), ("Right", 1)):
            side_parts = [p for p in new if p is not body and sign * p.p[0] > 0]
            moved = [
                replace(
                    p,
                    p=p.p
                    + sign
                    * (32.0 if "mount pin" in p.name or p.name.startswith("hub pin") else 66.0)
                    * X,
                )
                for p in side_parts
            ]
            arrows = [(start.p, end.p) for start, end in zip(moved, side_parts, strict=True)]
            pictures.append((
                painter.picture(
                    [*previous, body, *moved],
                    [body, *side_parts],
                    view=(sign * 1.0, 0.44, -0.74),
                    size=dual_size,
                    bg=bg,
                    annotate=painter.markers(arrows=arrows),
                    audit_ids=audit_ids,
                ),
                f"{side} side · use the lower side holes",
            ))
        return pictures

    if special == "steering-arms":
        def _arm_off(p):
            if "upper kingpin bush" in p.name:
                return -72.0
            if "keyed arm -65" in p.name:
                return -52.0
            if "keyed arm -55" in p.name:
                return -34.0
            return -18.0

        moved = [replace(p, p=p.p + np.array([0.0, _arm_off(p), 0.0])) for p in new]
        arrows = [(q.p, p.p) for q, p in zip(moved, new, strict=True) if "upper" in p.name]
        fp_exp = [*previous, *moved, *new]
        fp_end = [*previous, *new]
        return [
            (
                painter.picture(
                    [*scene_prev, *moved],
                    new,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_exp,
                    pad_factor=1.32,
                    annotate=painter.markers(arrows=arrows),
                    audit_ids=audit_ids,
                ),
                "Stack order: full bush, two 3 × 3 elbows, half bush on top",
            ),
            (
                painter.picture(
                    installed,
                    new,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_end,
                    pad_factor=1.32,
                    annotate=painter.markers(),
                ),
                "Seated on both kingpins",
            ),
        ]

    if special == "front-tie-rods":
        def _tie_off(p):
            if "bot bush" in p.name:
                return 48.0
            if "top bush" in p.name:
                return -58.0
            if "pivot axle" in p.name:
                return -38.0
            return 22.0

        moved = [replace(p, p=p.p + np.array([0.0, _tie_off(p), 0.0])) for p in new]
        arrows = [(q.p, p.p) for q, p in zip(moved, new, strict=True) if "axle" in p.name or "bot bush" in p.name]
        p_exp = painter.picture(
            [*previous, *moved],
            new,
            view=(0.85, -0.68, 1.05),
            size=dual_size,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        p_top = painter.picture(
            [*previous, *new],
            new,
            view=TOP,
            up=FRONT_UP,
            size=dual_size,
            annotate=painter.markers(),
        )
        return [
            (p_exp, "Fit each 6M tie rod with a 2L axle & half bush above and below"),
            (p_top, "Top view · verify left and right tie rods are symmetric"),
        ]

    if special == "steering-wheel":
        axis = np.array([0.0, -0.70710678, -0.70710678])
        moved = []
        arrows = []
        for p in new:
            if "wheel" in p.name:
                dist = 88.0
            elif "axle" in p.name:
                dist = 48.0
            else:
                dist = 20.0
            q = replace(p, p=p.p + axis * dist)
            moved.append(q)
            arrows.append((q.p, p.p))
        view_col = (0.95, -0.52, -0.82)
        fp_exp = [*previous, *moved, *new]
        fp_end = [*previous, *new]
        p_exp = painter.picture(
            [*scene_prev, *moved],
            new,
            view=view_col,
            size=dual_size,
            frame_parts=fp_exp,
            pad_factor=1.30,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        p_done = painter.picture(
            installed,
            new,
            view=view_col,
            size=dual_size,
            frame_parts=fp_end,
            pad_factor=1.30,
            annotate=painter.markers(),
            audit_ids=audit_ids,
        )
        return [(p_exp, "Half bush first, then 4L axle & steering wheel"), (p_done, "Steering wheel seated")]

    if special == "front-lock-axles":
        top_new = [p for p in new if "bot collar" not in p.name]
        bot_new = [p for p in new if "bot collar" in p.name]
        moved_top = [
            replace(p, p=p.p + np.array([0.0, -68.0 if "top collar" in p.name else -40.0, 0.0]))
            for p in top_new
        ]
        arrows_top = [(q.p, p.p) for q, p in zip(moved_top, top_new, strict=True)]
        moved_bot = [replace(p, p=p.p + np.array([0.0, 38.0, 0.0])) for p in bot_new]
        arrows_bot = [(q.p, p.p) for q, p in zip(moved_bot, bot_new, strict=True)]
        fp_top = [*previous, *moved_top, *top_new]
        fp_bot = [*previous, *top_new, *moved_bot, *bot_new]
        return [
            (
                painter.picture(
                    [*scene_prev, *moved_top],
                    top_new,
                    view=ISO,
                    size=dual_size,
                    frame_parts=fp_top,
                    pad_factor=1.30,
                    annotate=painter.markers(arrows=arrows_top),
                    audit_ids=audit_ids,
                ),
                "1. Top view · drop both 5L axles & top half bushes down",
            ),
            (
                painter.picture(
                    [*scene_prev, *top_new, *moved_bot],
                    bot_new,
                    view=LOW,
                    size=dual_size,
                    frame_parts=fp_bot,
                    pad_factor=1.30,
                    annotate=painter.markers(arrows=arrows_bot),
                    audit_ids=audit_ids,
                ),
                "2. Underside view · lock both bottom tips with half bushes",
            ),
        ]

    if special == "button-guides":
        top_parts = [p for p in new if "bot lock" not in p.name]
        bot_parts = [p for p in new if "bot lock" in p.name]
        moved_top = [
            replace(p, p=p.p + (-52.0 if "stop collar" in p.name else -36.0) * Y)
            for p in top_parts
        ]
        arrows_top = [(q.p, p.p) for q, p in zip(moved_top, top_parts, strict=True)]
        moved_bot = [replace(p, p=p.p + 32.0 * Y) for p in bot_parts]
        arrows_bot = [(q.p, p.p) for q, p in zip(moved_bot, bot_parts, strict=True)]
        return [
            (
                painter.picture(
                    [*previous, *moved_top],
                    top_parts,
                    view=(-0.92, -0.38, 0.88),
                    size=dual_size,
                    annotate=painter.markers(arrows=arrows_top),
                    audit_ids=audit_ids,
                ),
                "1. Top-left view · drop both 4L axles & upper half bushes in",
            ),
            (
                painter.picture(
                    [*previous, *top_parts, *moved_bot],
                    bot_parts,
                    view=(-0.82, 0.44, 0.96),
                    size=dual_size,
                    annotate=painter.markers(arrows=arrows_bot),
                    audit_ids=audit_ids,
                ),
                "2. Underside view · lock both axles underneath with half bushes",
            ),
        ]

    if special in ("rack-guide", "button-plunger", "button-thumb"):
        def _ins_off(part):
            nm = part.name
            if nm.endswith("drive collar"):
                return 32.0
            if nm == "power button bridge bar":
                return 0.0
            if "bot retainer" in nm or "bot lock" in nm or nm.endswith("lock collar"):
                return 32.0
            if "top retainer" in nm or nm.endswith("plunger cap") or nm.endswith("thumb pad"):
                return -62.0
            if "stop collar" in nm:
                return -48.0
            return -36.0

        moved = [replace(p, p=p.p + _ins_off(p) * Y) for p in new]
        arrows = [(start.p, end.p) for start, end in zip(moved, new, strict=True) if not np.allclose(start.p, end.p)]
        base_scene = previous if operation.context_only else scene_prev
        fp_exp = [*previous, *moved, *new] if (not operation.context_only and operation.zoom_focus) else None
        fp_end = [*previous, *new] if (not operation.context_only and operation.zoom_focus) else None
        cap_map = {
            "rack-guide": "Drop axles through the guide & cap with half bushes",
            "button-plunger": "Fit red 2L axle & red half bushes above and below bar",
            "button-thumb": "Fit axle, bright yellow cap on top & half bush below",
        }
        return [
            (
                painter.picture(
                    [*base_scene, *moved],
                    new,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_exp,
                    pad_factor=1.30 if fp_exp else 1.15,
                    annotate=painter.markers(arrows=arrows),
                    audit_ids=audit_ids,
                ),
                cap_map[special],
            ),
            (
                painter.picture(
                    [*base_scene, *new],
                    new,
                    view=operation.view,
                    size=dual_size,
                    frame_parts=fp_end,
                    pad_factor=1.30 if fp_end else 1.15,
                    annotate=painter.markers(),
                    audit_ids=audit_ids,
                ),
                "Seated in place",
            ),
        ]

    if special == "bumper-trim":
        high = [replace(p, p=p.p - 12 * Y) for p in new]
        outside = [replace(p, p=p.p + 20 * X) for p in high]
        centre = np.mean([p.p for p in high], axis=0)
        return [
            (painter.picture([*scene_prev, *outside], new, view=operation.view, size=dual_size,
                             frame_parts=[*previous, *outside], pad_factor=1.3,
                             annotate=painter.markers(arrows=[(centre + 20 * X, centre)])),
             "Hold clear of the studs · slide in from the right"),
            (painter.picture([*scene_prev, *high], new, view=(0.45, -0.3, 1), size=dual_size,
                             frame_parts=[*previous, *high], pad_factor=1.3,
                             annotate=painter.markers(arrows=[(centre, centre + 12 * Y)])),
             "Once beneath the rail, press the trim down"),
        ]

    if special == "bumper-lock":
        moved = []
        arrows = []
        for p in new:
            if "axle" in p.name:
                q = replace(p, p=p.p + 110 * X)
            else:
                q = p
            moved.append(q)
            if q is not p:
                arrows.append((q.p, p.p))
        fp_exp = [*previous, *moved, *new]
        fp_end = [*previous, *new]
        return [
            (
                painter.picture(
                    [*scene_prev, *moved],
                    new,
                    view=LOW,
                    size=dual_size,
                    frame_parts=fp_exp,
                    pad_factor=1.32,
                    annotate=painter.markers(arrows=arrows),
                    audit_ids=audit_ids,
                ),
                "Slide both 5L axles sideways through rails & half-bush spacers",
            ),
            (
                painter.picture(
                    installed,
                    new,
                    view=LOW,
                    size=dual_size,
                    frame_parts=fp_end,
                    pad_factor=1.32,
                    annotate=painter.markers(),
                ),
                "Bumper locked solidly to nose",
            ),
        ]

    if special == "pods-donor":
        out = []
        for side, sign in (("left", -1), ("right", 1)):
            side_new = [p for p in new if _side_of(p) == side]
            side_ctx = [p for p in previous if _side_of(p) == side]
            moved = [replace(p, p=p.p + sign * 60.0 * X) for p in side_new]
            ctr = np.mean([p.p for p in side_new], axis=0)
            arrows = [(ctr + sign * 60.0 * X, ctr)]
            view = (sign * 1.0, -1.05, 1.05)
            fp = [*side_ctx, *moved, *side_new]
            out.append((
                painter.picture(
                    [*rolling, *moved],
                    side_new,
                    view=view,
                    size=dual_size,
                    frame_parts=fp,
                    pad_factor=1.36,
                    annotate=painter.markers(arrows=arrows),
                    audit_ids=audit_ids,
                ),
                f"{side.capitalize()} side pod · slide inward onto the two black jumpers",
            ))
        return out

    if operation.paired:
        result = []
        for side, sign in (("left", -1), ("right", 1)):
            s_prev = _focused(operation, previous, side)
            added = _focused(operation, new, side)
            if use_full_kart or (not operation.context_only and not operation.subassembly and rolling):
                scene_base = rolling
                fp_base = [*s_prev, *added]
            else:
                scene_base = s_prev
                fp_base = None

            view = (sign * abs(operation.view[0]), *operation.view[1:])
            points = []
            arrows = []
            title = f"{side.capitalize()} side"
            render_added = added

            if special == "motor":
                (motor,) = added
                motor_outs = [
                    f
                    for f in kart.lib.references("t1190c01.dat", lambda pt: pt == "axlehole.dat")
                    if f[2] == ("991.dat", "axlehole.dat")
                ]
                slow_local = min(motor_outs, key=lambda f: f[0][0])[0] if motor_outs else np.array([-50.0, 0.0, 0.0])
                point = motor.p + motor.r @ slow_local
                points = [(point, "", MARK_BLUE)]
                view = (sign, -0.14, 0.05)
                title = f"{side.capitalize()} motor · use circled rear socket (slower)"
            elif special == "rear-stack" and all(p.part == "32123b.dat" for p in added):
                moved = [replace(p, p=p.p + sign * 38.0 * X) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                render_added = moved
                title = f"{side.capitalize()} gearbox · place two inner half bushes"
            elif special == "rear-stack":
                shifts = {"3706.dat": 64.0, "3707.dat": 86.0, "3737.dat": 86.0}
                moved = [replace(p, p=p.p + sign * shifts[p.part] * X) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                render_added = moved
                title = f"{side.capitalize()} gearbox · slide 6L & 8L axles inward"
            elif special == "front-kingpin":
                moved = []
                for p in added:
                    if "kingpin" in p.name and "bush" not in p.name:
                        q = replace(p, p=p.p + np.array([0.0, -56.0, 0.0]))
                    elif "lower kingpin bush" in p.name:
                        q = replace(p, p=p.p + np.array([0.0, 36.0, 0.0]))
                    else:
                        q = p
                    moved.append(q)
                    if not np.allclose(q.p, p.p):
                        arrows.append((q.p, p.p))
                render_added = moved
                title = f"{side.capitalize()} kingpin · drop 6L axle down & cap bottom"
            elif special in ("front-stack", "rear-wheel"):
                fitting_cap = any("hubcap" in p.name for p in added)

                def _offset(p):
                    if "hubcap" in p.name and "adapter" not in p.name:
                        return 118.0
                    if "adapter" in p.name:
                        return 80.0
                    if "outer" in p.name or "cap thrust" in p.name:
                        return 42.0
                    if "spindle inner collar" in p.name:
                        return -34.0
                    if "spindle inner spacer" in p.name:
                        return 16.0
                    if "spindle" in p.name:
                        return 122.0
                    return 60.0

                moved = [replace(p, p=p.p + sign * _offset(p) * X) for p in added]
                arrows = [
                    (q.p, p.p)
                    for q, p in zip(moved, added, strict=True)
                    if "tyre" not in p.name and "spacer" not in p.name and "outer" not in p.name and "adapter" not in p.name
                ]
                render_added = moved
                view = (sign * 0.62, -0.34, 1.06)
                action = "add bush, plate & yellow cap" if fitting_cap else "slide on wheel"
                title = f"{side.capitalize()} wheel · {action}"
            elif operation.spread:
                dx, dy, dz = operation.spread
                delta = np.array([sign * dx, dy, dz], dtype=float)
                moved = [p if p.name in anchor_names else replace(p, p=p.p + delta) for p in added]
                arrows = [
                    (q.p, p.p)
                    for q, p in zip(moved, added, strict=True)
                    if p.name not in anchor_names
                ]
                render_added = moved

            fp = [*fp_base, *render_added] if fp_base is not None else None
            result.append((
                painter.picture(
                    [*scene_base, *render_added],
                    added,
                    view=view,
                    size=dual_size,
                    bg=bg,
                    frame_parts=fp,
                    pad_factor=1.30 if fp is not None else 1.15,
                    annotate=painter.markers(points, arrows=arrows),
                    audit_ids=audit_ids,
                ),
                title,
            ))
        return result

    # Standard single-view or Exploded + Seated dual-view step.
    up = FRONT_UP if operation.view == TOP else UP
    if operation.spread:
        delta = np.asarray(operation.spread, dtype=float)
        moved = [p if p.name in anchor_names else replace(p, p=p.p + delta) for p in new]
        moving_pairs = [(q, p) for q, p in zip(moved, new, strict=True) if p.name not in anchor_names]
        if len(moving_pairs) <= 12:
            arrows = [(q.p, p.p) for q, p in moving_pairs]
        else:
            ctr = np.mean([p.p for _, p in moving_pairs], axis=0)
            arrows = [(ctr + delta, ctr)]
        fp_exp = [*frame_base, *moved] if frame_base is not None else None
        exploded = painter.picture(
            [*scene_prev, *moved],
            new,
            view=operation.view,
            up=up,
            size=dual_size,
            bg=bg,
            frame_parts=fp_exp,
            pad_factor=pad,
            annotate=painter.markers(arrows=arrows),
            audit_ids=audit_ids,
        )
        seated = painter.picture(
            installed,
            new,
            view=operation.view,
            up=up,
            size=dual_size,
            bg=bg,
            frame_parts=frame_base,
            pad_factor=pad,
            annotate=painter.markers(),
            audit_ids=audit_ids,
        )
        return [
            (exploded, "Fit the outlined parts along the arrows"),
            (seated, "Seated in place"),
        ]

    return [
        (
            painter.picture(
                installed,
                new,
                view=operation.view,
                up=up,
                size=wide_size,
                bg=bg,
                frame_parts=frame_base,
                pad_factor=pad,
                annotate=painter.markers(),
                audit_ids=audit_ids,
            ),
            "Add the yellow-outlined parts",
        )
    ]


def part_cards_for_step(step, new: list[Placement], painter: InstructionRenderer):
    """Build (icon_bytes, label, subtitle) cards; kept compatible with fixture_package.py."""
    cards = []
    stock_parts = [p for p in new if "(#" in p.name]
    custom_parts = [p for p in new if "(#" not in p.name]

    if stock_parts:
        donor_title = step.donor_module or f"Original 72037 subassembly ({len(stock_parts)} pcs)"
        icon_bytes = painter.group_icon(f"donor::{step.title}", stock_parts, view=step.view if step.view != TOP else ISO)
        cards.append((icon_bytes, f"1× {donor_title}", "Retained 72037 module"))

    grouped = {}
    for p in custom_parts:
        if p.part == "32002.dat":
            p = replace(p, color=19)  # Actual purchased tan pins
        key = (p.part, p.color)
        if key not in grouped:
            grouped[key] = [p, 0]
        grouped[key][1] += 1

    for (part_file, color_code), (sample, qty) in grouped.items():
        stem = part_file.removesuffix(".dat")
        name = PART_NAMES.get(stem, stem)
        bl_id = BL_OVERRIDE.get(stem) or catalog(part_file)[0] or stem
        cname = COLOR_NAMES.get(color_code, f"Color {color_code}")
        sub = bl_id if stem in ("t1116c01", "t1190c01", "22169", "e6523148_print", "e6523149_print") else f"{cname} · {bl_id}"
        cards.append((painter.icon(sample), f"{qty}× {name}", sub))
    return cards


def lego_part_entries_for_step(step, new: list[Placement], painter: InstructionRenderer):
    """Rich parts list entries for the LEGO callout box, including Technic length metadata."""
    entries = []
    stock_parts = [p for p in new if "(#" in p.name]
    custom_parts = [p for p in new if "(#" not in p.name]

    if stock_parts:
        donor_title = step.donor_module or f"Original 72037 module ({len(stock_parts)} pcs)"
        icon_bytes = painter.group_icon(f"donor::{step.title}", stock_parts, view=step.view if step.view != TOP else ISO)
        entries.append({
            "icon": icon_bytes,
            "qty": 1,
            "name": donor_title,
            "color_name": "Retained 72037",
            "color_code": 16,
            "stem": "donor",
            "tech": None,
        })

    grouped = {}
    for p in custom_parts:
        if p.part == "32002.dat":
            p = replace(p, color=19)  # Actual purchased tan pins
        key = (p.part, p.color)
        if key not in grouped:
            grouped[key] = [p, 0]
        grouped[key][1] += 1

    for (part_file, color_code), (sample, qty) in grouped.items():
        stem = part_file.removesuffix(".dat")
        entries.append({
            "icon": painter.icon(sample),
            "qty": qty,
            "name": PART_NAMES.get(stem, stem),
            "color_name": COLOR_NAMES.get(color_code, f"Color {color_code}"),
            "color_code": color_code,
            "stem": stem,
            "tech": TECHNIC_LENGTHS.get(stem),
        })
    return entries


class KartGuide(Guide):
    """Portrait A4 booklet kept for FixtureGuide(KartGuide) compatibility."""

    def __init__(self, painter: InstructionRenderer):
        super().__init__()
        self.painter = painter

    def page(self, name):
        p = self.document.new_page(width=self.width, height=self.height)
        p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
        p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
        self.outline.append([1, name, p.number + 1])
        self.rule(p, 804)
        self.text(p, self.margin, 821, "LEGO 72037 RC  /  PROTOTYPE CONVERSION & ASSEMBLY GUIDE", 8, SECONDARY, True)
        label = f"{p.number + 1:02d}"
        self.text(p, self.width - self.margin - self.bold.text_length(label, 9), 821, label, 9, SECONDARY, True)
        return p

    def heading(self, page, section, label, title):
        self.text(page, self.margin, 50, section.upper(), 9.5, ACCENT, True)
        lw = self.bold.text_length(label, 9.5)
        self.text(page, self.width - self.margin - lw, 50, label, 9.5, SECONDARY, True)
        tw = self.bold.text_length(title, 23)
        size = min(23.0, 23.0 * self.inner / tw) if tw else 23.0
        self.text(page, self.margin, 83, title, size, INK, True)

    def images(self, p, images, top, height):
        gap = 10
        tile = (self.inner - gap * (len(images) - 1)) / len(images)
        for index, (image, caption) in enumerate(images):
            x = self.margin + index * (tile + gap)
            p.draw_rect(pdf.Rect(x, top, x + tile, top + height), color=LINE, fill=PANEL, width=0.6)
            p.insert_image(pdf.Rect(x + 2, top + 2, x + tile - 2, top + height - 18), stream=image)
            avail = tile - 14
            cw = self.regular.text_length(caption, 8.6)
            csize = min(8.6, max(6.4, 8.6 * avail / cw)) if cw else 8.6
            self.text(p, x + 7, top + height - 5, caption, csize, SECONDARY)
        return top + height

    def diagrams(self, page, pictures, y, single_h=308, dual_h=178):
        if len(pictures) == 1:
            return self.images(page, pictures, y, single_h)
        for pic in pictures:
            y = self.images(page, [pic], y, dual_h) + 6
        return y - 6

    def part_cards(self, page, cards, y):
        if not cards:
            return y
        self.text(page, self.margin, y, "Parts to add in this step", 10.8, INK, True)
        columns = 2 if len(cards) <= 2 else 3
        gap = 7
        width = (self.inner - (columns - 1) * gap) / columns
        rows = (len(cards) + columns - 1) // columns
        card_h = 40 if rows <= 3 else 34
        row_step = card_h + 4
        for idx, (icon_bytes, label, subtitle) in enumerate(cards):
            x = self.margin + (idx % columns) * (width + gap)
            top = y + 8 + (idx // columns) * row_step
            frame = pdf.Rect(x, top, x + width, top + card_h)
            page.draw_rect(frame, color=(0.79, 0.83, 0.86), fill=(0.96, 0.97, 0.98), width=0.6)
            img_w = 46 if card_h >= 38 else 40
            page.insert_image(pdf.Rect(x + 3, top + 3, x + 3 + img_w, top + card_h - 3), stream=icon_bytes)
            tx = x + 7 + img_w
            avail = width - (img_w + 11)
            lw = self.bold.text_length(label, 7.8)
            if lw <= avail:
                self.text(page, tx, top + (15 if card_h >= 38 else 13), label, 7.8, INK, True)
                sub_y = top + (29 if card_h >= 38 else 25)
            else:
                fit_sz = 7.8 * avail / lw
                if fit_sz >= 6.4:
                    self.text(page, tx, top + (15 if card_h >= 38 else 13), label, fit_sz, INK, True)
                    sub_y = top + (29 if card_h >= 38 else 25)
                else:
                    wlines = self.wrap(label, 6.8, avail, bold=True)[:2]
                    self.text(page, tx, top + 11.5, wlines[0], 6.8, INK, True)
                    if len(wlines) > 1:
                        l2 = wlines[1]
                        l2w = self.bold.text_length(l2, 6.8)
                        l2sz = min(6.8, 6.8 * avail / l2w) if l2w else 6.8
                        self.text(page, tx, top + 21.0, l2, l2sz, INK, True)
                    sub_y = top + (33.5 if card_h >= 38 else 30.5)
            sw = self.regular.text_length(subtitle, 7.0)
            ssize = min(7.0, 7.0 * avail / sw) if sw else 7.0
            self.text(page, tx, sub_y, subtitle, ssize, SECONDARY)
        return y + 8 + rows * row_step

    def linked(self, p, url, title, y):
        self.text(p, self.margin, y, title, 9.8, ACCENT, True)
        p.insert_link({
            "kind": pdf.LINK_URI,
            "from": pdf.Rect(self.margin, y - 10, self.margin + self.bold.text_length(title, 9.8), y + 4),
            "uri": url,
        })

    def write(self, destination: Path):
        for page_num, link in self.links:
            self.document[page_num].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({
            "title": "LEGO 72037 RC Conversion & Assembly Instructions",
            "subject": "Step-by-step LEGO-style building instructions for the 224 mm RC kart",
            "author": "Mario Bot project",
            "keywords": "72037, LEGO, LDraw, Technic, BuWizz, RC kart, disassembly, assembly",
        })
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


class LegoBooklet:
    """A4 Landscape (297 × 210 mm = 842 × 595 pt) official-LEGO-style instruction manual."""

    width, height = pdf.paper_size("a4-l")
    margin = 28.0
    inner = width - 2 * margin

    def __init__(self, painter: InstructionRenderer):
        self.painter = painter
        self.document = pdf.open()
        self.regular = pdf.Font(fontfile=str(FONTS / "DejaVuSans.ttf"))
        self.bold = pdf.Font(fontfile=str(FONTS / "DejaVuSans-Bold.ttf"))
        self.outline = []
        self.links = []

    def text(self, page, x, y, value, size=10.5, color=INK, bold=False, max_width=None):
        font = self.bold if bold else self.regular
        if max_width is not None:
            tw = font.text_length(value, size)
            if tw > max_width and tw > 0:
                size = max(5.5, size * max_width / tw)
        page.insert_text((x, y), value, fontsize=size, fontname="guideBold" if bold else "guide", color=color)

    def wrap(self, text, size, width, bold=False):
        font = self.bold if bold else self.regular
        lines, cur = [], ""
        for word in text.split():
            cand = f"{cur} {word}" if cur else word
            if cur and font.text_length(cand, size) > width:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            lines.append(cur)
        return lines

    def paragraph(self, page, x, y, value, width, size=9.6, leading=13.5, color=INK, bold=False):
        for line in self.wrap(value, size, width, bold):
            self.text(page, x, y, line, size, color, bold)
            y += leading
        return y

    def page(self, outline_title: str, *, bg=BG_PAGE, progress: float | None = None):
        p = self.document.new_page(width=self.width, height=self.height)
        p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
        p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
        self.outline.append([1, outline_title, p.number + 1])
        # Full-bleed soft LEGO page tint.
        p.draw_rect(pdf.Rect(0, 0, self.width, self.height), color=None, fill=bg)
        # Subtle progress bar along the very bottom edge.
        if progress is not None:
            bar_y = self.height - 8
            p.draw_rect(pdf.Rect(self.margin, bar_y, self.width - self.margin, bar_y + 3), color=None, fill=(0.82, 0.87, 0.91))
            fill_w = max(4.0, self.inner * min(1.0, max(0.0, progress)))
            p.draw_rect(pdf.Rect(self.margin, bar_y, self.margin + fill_w, bar_y + 3), color=None, fill=LEGO_BLUE)
        # Clean page footer.
        self.text(p, self.margin, self.height - 14, "LEGO 72037 RC KART · BUILDING INSTRUCTIONS", 7.5, SECONDARY, True)
        pno = f"{p.number + 1}"
        pw = self.bold.text_length(pno, 10.0)
        self.text(p, self.width - self.margin - pw, self.height - 13, pno, 10.0, INK, True)
        return p

    def header_bar(self, p, chapter_label: str, title: str, right_badge: str = "", *, subassembly: bool = False):
        # Chapter pill on top-left.
        pill_txt = chapter_label.upper()
        pw = self.bold.text_length(pill_txt, 8.0) + 16
        pill_col = (0.74, 0.45, 0.08) if subassembly else LEGO_BLUE
        p.draw_rect(pdf.Rect(self.margin, 14, self.margin + pw, 31), color=None, fill=pill_col, radius=0.25)
        self.text(p, self.margin + 8, 25.5, pill_txt, 8.0, (1, 1, 1), True)

        # Optional right pill badge.
        right_edge = self.width - self.margin
        if right_badge:
            bw = self.bold.text_length(right_badge, 8.0) + 16
            bx = right_edge - bw
            bcol = (0.93, 0.84, 0.62) if subassembly else (0.83, 0.88, 0.93)
            tcol = (0.45, 0.25, 0.04) if subassembly else INK
            p.draw_rect(pdf.Rect(bx, 14, right_edge, 31), color=None, fill=bcol, radius=0.25)
            self.text(p, bx + 8, 25.5, right_badge, 8.0, tcol, True)
            right_edge = bx - 10

        # Step title cleanly between pills.
        tx = self.margin + pw + 12
        avail = max(80.0, right_edge - tx)
        self.text(p, tx, 27.0, title, 14.2, INK, True, max_width=avail)

    def draw_length_badge(self, p, x, y, kind: str, label: str):
        """Official-style Technic length badge: circle for axles, square for liftarms."""
        if kind == "axle":
            p.draw_circle((x + 8.5, y + 7.5), 7.8, color=INK, fill=(1, 1, 1), width=1.0)
        else:
            p.draw_rect(pdf.Rect(x, y, x + 17, y + 15), color=INK, fill=(1, 1, 1), width=1.0, radius=0.18)
        lw = self.bold.text_length(label, 7.6)
        self.text(p, x + 8.5 - lw / 2.0, y + 10.3, label, 7.6, INK, True)

    def draw_1to1_bar(self, p, x, y, kind: str, length_studs: float, label: str, has_stop: bool, is_thin: bool, color_code: int):
        """Draw a true physical 1:1 scale axle or liftarm silhouette (8.0 mm per stud on A4)."""
        bar_len = length_studs * STUD_PT
        fill_rgb = tuple(v / 255.0 for v in self.painter.lib.colors.get(color_code, ("", b"\x40\x46\x4d"))[1])
        stroke_rgb = (0.72, 0.76, 0.80) if color_code in (0, 256) else (0.18, 0.20, 0.22)

        if kind == "axle":
            h = 7.4
            cy = y + 9.0
            p.draw_rect(pdf.Rect(x, cy - h / 2, x + bar_len, cy + h / 2), color=stroke_rgb, fill=fill_rgb, width=0.8)
            p.draw_line((x + 1, cy), (x + bar_len - 1, cy), color=stroke_rgb, width=0.9)
            if has_stop:
                sx = x + 3.0 if abs(length_studs - 4.0) < 0.1 else x + 1.0 * STUD_PT
                p.draw_rect(pdf.Rect(sx - 2.2, cy - 6.0, sx + 2.2, cy + 6.0), color=stroke_rgb, fill=fill_rgb, width=0.9)
            self.draw_length_badge(p, x + bar_len + 6, cy - 7.5, "axle", label)
            self.text(p, x + bar_len + 27, cy + 3.2, "1:1", 8.4, INK, True)
            return bar_len + 48
        else:
            # Straight Technic liftarm: rounded capsule with exact 1:1 circular holes.
            n_holes = int(round(length_studs))
            h = 11.0 if is_thin else 15.5
            cy = y + 9.0
            r_outer = h / 2.0
            p.draw_rect(pdf.Rect(x, cy - r_outer, x + bar_len, cy + r_outer), color=stroke_rgb, fill=fill_rgb, width=0.9, radius=0.48)
            r_hole = 4.6 if not is_thin else 3.6
            for i in range(n_holes):
                hx = x + (i + 0.5) * STUD_PT
                p.draw_circle((hx, cy), r_hole, color=stroke_rgb, fill=(0.95, 0.97, 0.99), width=0.75)
            self.draw_length_badge(p, x + bar_len + 6, cy - 7.5, "beam", label)
            self.text(p, x + bar_len + 27, cy + 3.2, "1:1", 8.4, INK, True)
            return bar_len + 48

    def draw_parts_and_gauges(self, p, entries: list[dict], top: float, step_num: int, orient_cue: str = ""):
        """Draw the official LEGO top-left Parts Box, step number, orientation cue, and 1:1 gauges."""
        # Step number badge at far top-left (big, bold, unmistakable).
        num_str = str(step_num)
        num_box_w = 56.0
        p.draw_rect(pdf.Rect(self.margin, top, self.margin + num_box_w, top + 62), color=CARD_BORDER, fill=(1, 1, 1), width=0.8, radius=0.14)
        nw = self.bold.text_length(num_str, 24.0)
        nsz = 24.0 if nw <= num_box_w - 8 else 24.0 * (num_box_w - 8) / nw
        nw = self.bold.text_length(num_str, nsz)
        self.text(p, self.margin + (num_box_w - nw) / 2.0, top + 34, num_str, nsz, INK, True)
        self.text(p, self.margin + (num_box_w - self.bold.text_length("STEP", 6.8)) / 2.0, top + 49, "STEP", 6.8, SECONDARY, True)

        # Optional orientation flip/turn cue directly below or inside a pill!
        cur_x = self.margin + num_box_w + 8.0
        if orient_cue:
            cw = 58.0
            cbg = (0.99, 0.93, 0.78) if orient_cue == "FLIP" else (0.86, 0.93, 0.98)
            ccol = (0.58, 0.30, 0.03) if orient_cue == "FLIP" else LEGO_BLUE
            p.draw_rect(pdf.Rect(cur_x, top, cur_x + cw, top + 62), color=ccol, fill=cbg, width=1.1, radius=0.14)
            cx, cy = cur_x + cw / 2.0, top + 24.0
            # Crisp vector flip/rotate icon
            if orient_cue == "FLIP":
                p.draw_line((cx - 10, cy - 11), (cx - 10, cy + 11), color=ccol, width=2.0)
                p.draw_polyline([(cx - 14, cy - 6), (cx - 10, cy - 12), (cx - 6, cy - 6)], color=ccol, width=2.0)
                p.draw_line((cx + 10, cy + 11), (cx + 10, cy - 11), color=ccol, width=2.0)
                p.draw_polyline([(cx + 6, cy + 6), (cx + 10, cy + 12), (cx + 14, cy + 6)], color=ccol, width=2.0)
                lbl = "FLIP OVER"
            else:
                p.draw_circle((cx, cy), 11.0, color=ccol, width=2.0)
                p.draw_polyline([(cx + 7, cy - 10), (cx + 12, cy - 4), (cx + 5, cy - 3)], color=ccol, width=2.0)
                lbl = "TURN 180°"
            self.text(p, cur_x + (cw - self.bold.text_length(lbl, 7.0)) / 2.0, top + 51, lbl, 7.0, ccol, True)
            cur_x += cw + 8.0

        # Collect 1:1 measurable Technic axles (>= 3L) and liftarms (>= 5L) in this step.
        gauges = []
        seen_g = set()
        for e in entries:
            t = e["tech"]
            if t is None:
                continue
            kind, length, lbl, has_stop, is_thin = t
            if (kind == "axle" and length >= 3.0) or (kind == "beam" and length >= 5.0):
                gkey = (kind, length, has_stop, is_thin)
                if gkey not in seen_g:
                    seen_g.add(gkey)
                    gauges.append((kind, length, lbl, has_stop, is_thin, e["color_code"]))

        # Reserve right-side space for 1:1 gauge card if any gauges exist and fit!
        max_right = self.width - self.margin
        gauge_box_w = 0.0
        if gauges:
            # Show up to 2 stacked 1:1 bars cleanly in the top-right box.
            gauges = sorted(gauges, key=lambda g: -g[1])[:2]
            need_w = max(g[1] * STUD_PT + 72.0 for g in gauges)
            if cur_x + need_w + 180.0 <= max_right:
                gauge_box_w = need_w
            else:
                # If a 15L beam + many parts is tight, drop long beams to Page 2 ruler and keep shorter bar
                gauges = [g for g in gauges if cur_x + g[1] * STUD_PT + 72.0 + 180.0 <= max_right]
                if gauges:
                    gauge_box_w = max(g[1] * STUD_PT + 72.0 for g in gauges)

        # Draw Parts Callout Box.
        parts_right = (max_right - gauge_box_w - 8.0) if gauge_box_w > 0 else max_right
        if entries:
            avail_w = parts_right - cur_x
            n = len(entries)
            max_item = 230.0 if n == 1 else 156.0
            item_w = min(max_item, max(82.0, (avail_w - 12.0) / n))
            box_w = min(avail_w, max(120.0, n * item_w + 12.0))
            p.draw_rect(pdf.Rect(cur_x, top, cur_x + box_w, top + 62), color=CARD_BORDER, fill=(1, 1, 1), width=0.9, radius=0.10)
            cell_w = (box_w - 12.0) / n
            for i, e in enumerate(entries):
                cx = cur_x + 6.0 + i * cell_w
                if i > 0:
                    p.draw_line((cx - 1.5, top + 7), (cx - 1.5, top + 55), color=(0.88, 0.91, 0.94), width=0.6)
                icon_w = min(50.0, cell_w * 0.44)
                p.insert_image(pdf.Rect(cx + 2, top + 5, cx + 2 + icon_w, top + 43), stream=e["icon"])
                # Quantity badge right under icon
                qstr = f"{e['qty']}×"
                self.text(p, cx + 4, top + 56.5, qstr, 10.5, INK, True)
                # Technic length badge next to qty if applicable!
                if e["tech"] is not None:
                    kind, _, lbl, _, _ = e["tech"]
                    self.draw_length_badge(p, cx + 25, top + 44.5, kind, lbl)
                # Name & color cleanly to the right of icon
                tx = cx + icon_w + 5.0
                tavail = max(24.0, cell_w - icon_w - 7.0)
                name_lines = self.wrap(e["name"], 7.6, tavail, bold=True)[:2]
                for li, nl in enumerate(name_lines):
                    self.text(p, tx, top + 16 + li * 9.5, nl, 7.6, INK, True, max_width=tavail)
                self.text(p, tx, top + 38.5, e["color_name"], 6.9, SECONDARY, False, max_width=tavail)

        # Draw 1:1 Scale Gauge Box on top-right.
        if gauges and gauge_box_w > 0:
            gx = max_right - gauge_box_w
            p.draw_rect(pdf.Rect(gx, top, max_right, top + 62), color=LEGO_BLUE, fill=(1, 1, 1), width=1.0, radius=0.10)
            if len(gauges) == 1:
                g = gauges[0]
                self.draw_1to1_bar(p, gx + 8, top + 21, g[0], g[1], g[2], g[3], g[4], g[5])
            else:
                for gi, g in enumerate(gauges):
                    self.draw_1to1_bar(p, gx + 8, top + 9 + gi * 26, g[0], g[1], g[2], g[3], g[4], g[5])

        return top + 68.0

    def draw_diagrams(self, p, pictures: list[tuple[bytes, str]], top: float, height: float, *, subassembly: bool = False):
        gap = 10.0
        n = len(pictures)
        tile_w = (self.inner - gap * (n - 1)) / n
        frame_col = BORDER_SUB if subassembly else CARD_BORDER
        frame_bg = BG_SUB if subassembly else BG_PAGE
        for idx, (img_bytes, caption) in enumerate(pictures):
            x = self.margin + idx * (tile_w + gap)
            p.draw_rect(pdf.Rect(x, top, x + tile_w, top + height), color=frame_col, fill=frame_bg, width=1.0 if subassembly else 0.7, radius=0.03)
            p.insert_image(pdf.Rect(x + 3, top + 3, x + tile_w - 3, top + height - 20), stream=img_bytes)
            if caption:
                self.text(p, x + 9, top + height - 6.5, caption, 8.6, SECONDARY, False, max_width=tile_w - 18)
        return top + height

    def draw_bottom_strip(self, p, top: float, instruction: str, note: str = "", *, warning: bool = False, link: tuple[str, str] | None = None):
        max_y = self.height - 24.0
        y = top + 12.0
        if note:
            # Split horizontally: main instruction on left (58%), friendly tip/check box on right (40%)!
            left_w = self.inner * 0.56
            right_x = self.margin + left_w + 12.0
            right_w = self.inner - left_w - 12.0
            y_end = self.paragraph(p, self.margin, y, instruction, left_w, size=9.6, leading=13.2, color=INK)
            if link:
                url, ltitle = link
                self.text(p, self.margin, y_end + 3, ltitle, 8.6, LEGO_BLUE, True, max_width=left_w)
                p.insert_link({"kind": pdf.LINK_URI, "from": pdf.Rect(self.margin, y_end - 7, self.margin + left_w, y_end + 7), "uri": url})

            nlines = self.wrap(note, 8.4, right_w - 16)
            nh = min(max_y - (top + 2), max(28.0, 12.0 + 11.4 * len(nlines)))
            nfill = WARM if warning else CHECK_BG
            nink = AMBER if warning else CHECK_INK
            p.draw_rect(pdf.Rect(right_x, top + 2, right_x + right_w, top + 2 + nh), color=nink, fill=nfill, width=0.7, radius=0.14)
            ny = top + 13.5
            for nl in nlines[:3]:
                self.text(p, right_x + 8, ny, nl, 8.4, nink, False, max_width=right_w - 16)
                ny += 11.4
        else:
            y_end = self.paragraph(p, self.margin, y, instruction, self.inner, size=9.8, leading=13.5, color=INK)
            if link:
                url, ltitle = link
                self.text(p, self.margin, y_end + 3, ltitle, 8.8, LEGO_BLUE, True, max_width=self.inner)
                p.insert_link({"kind": pdf.LINK_URI, "from": pdf.Rect(self.margin, y_end - 7, self.margin + 360, y_end + 7), "uri": url})

    def write(self, destination: Path):
        for page_num, link in self.links:
            self.document[page_num].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({
            "title": "LEGO 72037 RC Kart — Building Instructions",
            "subject": "LEGO-style illustrated step-by-step building instructions for LEGO 72037 RC Kart",
            "author": "Mario Bot project",
            "keywords": "72037, LEGO, LDraw, Technic, BuWizz, RC kart, instructions",
        })
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


def _detect_orient_cue(prev_view, cur_view, *, prev_sub: bool, cur_sub: bool, cur_special: str) -> str:
    """Detect meaningful flip-over or 180-degree rotation changes between consecutive main-kart steps."""
    if prev_view is None or prev_sub or cur_sub or cur_special.startswith("bench-prep-") or cur_special in ("wiring", "motor", "hub-bench", "motor-mount"):
        return ""
    pv = np.asarray(prev_view, dtype=float)
    cv = np.asarray(cur_view, dtype=float)
    # Upright (y < 0) <-> Upside-down (y > 0)
    if (pv[1] < -0.2 and cv[1] > 0.2) or (pv[1] > 0.2 and cv[1] < -0.2):
        return "FLIP"
    # Horizontal turn around Y by >= 100 degrees
    ph = np.array([pv[0], pv[2]])
    ch = np.array([cv[0], cv[2]])
    if np.linalg.norm(ph) > 0.15 and np.linalg.norm(ch) > 0.15:
        cos_a = float(np.dot(ph, ch) / (np.linalg.norm(ph) * np.linalg.norm(ch)))
        if cos_a < -0.20:
            return "TURN"
    return ""


def _write_state_zero_disassembly_chapter(book: LegoBooklet, painter: InstructionRenderer, stock_secs: dict):
    """Chapter 0: 7 illustrated landscape disassembly pages in friendly plain English (for already-built 72037 sets)."""
    remaining = {sec: list(pl) for sec, pl in stock_secs.items() if sec != "brick-separator"}

    def _all_remaining(exclude=()):
        return [p for s, pl in remaining.items() if s not in exclude for p in pl]

    def _warn_names(ids: set[int]):
        return {p.name for pl in remaining.values() for p in pl if _stock_id(p.name) in ids}

    disassembly_stages = [
        (
            "D1",
            "Lift off Mario and the black display stand intact",
            "Official 72037: Mario (Bags 10–16) & Stand (Bag 1)",
            ["mario-body", "mario-head", "mario-cap", "display-stand"],
            {1302},
            (1.0, -0.76, 1.0),
            (0.0, -55.0, 0.0),
            "Gently tilt Mario's arms up slightly to clear the steering wheel, then lift the complete Mario figure straight off his seat and set him aside intact. Lift the kart off its black display stand.",
            "Keep Mario completely assembled — he snaps right onto the new quick-lift seat in the final step.",
        ),
        (
            "D2",
            "Pull all four original wheels straight off their axles",
            "Official 72037: Wheels (Bag 9, steps 359–374)",
            ["wheel-assemblies"],
            set(),
            (1.0, -0.78, 1.0),
            None,
            "Pull all four tyres, rims, and printed yellow hubcaps straight outward off their axles without separating tyres from rims. Keep the narrow front pair and wide rear pair together.",
            "All four wheels and printed yellow hubcaps are reused in Chapter 10.",
        ),
        (
            "D3",
            "Unclip and pull off both twin exhausts intact",
            "Official 72037: Exhausts (Bag 5, steps 159–179)",
            ["exhaust-assemblies"],
            {913, 914, 915},
            (0.95, -0.72, -1.05),
            None,
            "First release the three red-orange manifold clips at the base of the exhaust pipes, then pull both complete exhaust barrels back and outward intact.",
            "Keep both exhaust barrels assembled — they reattach straight onto the RC rear engine in Chapter 8.",
        ),
        (
            "D4",
            "Unpin the red front hood and remove the old steering column",
            "Official 72037: Hood & column (Bag 7, steps 246–305)",
            ["red-front-hood", "steering-wheel-and-column"],
            {1294, 1387, 1393, 1394, 1405, 1525, 827},
            (-0.95, -0.75, 1.0),
            (0.0, -58.0, 0.0),
            "Release the upper column pin and underside clips. Support the hood, unclip both ball joints or ease the sockets along the angled bars, then lift. Free the lower coupler and save the steering wheel.",
            "Keep the red front hood intact (we adapt its underside in Chapter 9) and save the black steering wheel.",
        ),
        (
            "D5",
            "Unpin and slide both side pods outward intact",
            "Official 72037: Side pods (Bag 6, steps 180–245)",
            ["left-side-pod", "right-side-pod"],
            {268, 270, 246, 247},
            (1.0, -0.82, 0.95),
            None,
            "Release the two red-orange side pins on each side, then slide both red-white-blue side pods straight outward without breaking apart their curved shells.",
            "Keep both side pods intact — Chapter 8 shows the exact 10 inner pins/plates to pop off each pod on the bench.",
        ),
        (
            "D6",
            "Unpin and slide the blue front bumper & white shoulders forward",
            "Official 72037: Bumper & shoulders (Bag 8, steps 306–358)",
            ["white-front-shoulders", "blue-lower-bumper"],
            {114, 140, 160},
            (0.95, -0.74, 1.05),
            (0.0, 0.0, 62.0),
            "Release the three red-orange central front-frame pins/bricks, then pull the entire blue lower bumper and white front shoulders straight forward as one piece.",
            "Save the shell. Chapter 9 opens the right side temporarily so both axle locks can slide in.",
        ),
        (
            "D7",
            "Lift the engine block & seat back, then sort the remaining core",
            "Official 72037: Engine (Bag 4) & Core (Bags 1–3)",
            ["engine-housing", "cockpit-and-seat"],
            {923, 932},
            (0.95, -0.78, -1.0),
            (0.0, -52.0, 0.0),
            "First unclip the two red-orange rear engine hinge retainers and lift the complete black rear engine block straight up intact. Lift off the curved black seat backrest intact. Then disassemble the remaining bare chassis core into your donor sorting tray.",
            "Keep the rear engine block and curved seat backrest intact! All pins, beams, bricks, and plates from the bare core go into your build tray.",
        ),
    ]

    dual_size = (900, 740)
    for idx, (tag, title, official_ref, rem_secs, fast_ids, view, delta, instr, tip_txt) in enumerate(disassembly_stages, 1):
        p = book.page(f"Disassembly {tag} — {title}", progress=idx / 176.0)
        book.header_bar(p, f"Chapter 0 · Disassemble 72037 ({tag} of D7)", title, official_ref)

        removing = [pt for s in rem_secs for pt in remaining.get(s, ())]
        staying = _all_remaining(exclude=set(rem_secs))
        warn_set = _warn_names(fast_ids)

        pic_before = painter.picture(
            [*staying, *removing],
            new=removing,
            view=view,
            size=dual_size,
            annotate=painter.markers(),
            warn=warn_set,
        )

        if tag == "D7":
            after_d7 = _all_remaining(exclude=set(rem_secs))
            pic_after = painter.picture(after_d7, new=None, view=(1.0, -0.78, 1.0), size=dual_size, annotate=painter.markers())
            cap2 = "Remaining bare chassis core → disassemble and sort into donor parts tray"
        else:
            moved = []
            arrows = []
            if rem_secs == ["wheel-assemblies"]:
                for pt in removing:
                    sx = -1.0 if pt.p[0] < 0 else 1.0
                    moved.append(replace(pt, p=pt.p + np.array([sx * 70.0, 0.0, 0.0])))
                for sx, zc in ((-1, 0), (1, 0), (-1, 360), (1, 360)):
                    arrows.append((np.array([sx * 195.0, 0.0, float(zc)]), np.array([sx * 265.0, 0.0, float(zc)])))
            elif rem_secs == ["exhaust-assemblies"]:
                for pt in removing:
                    sx = -1.0 if pt.p[0] < 0 else 1.0
                    moved.append(replace(pt, p=pt.p + np.array([sx * 48.0, -35.0, -48.0])))
                for sx in (-1.0, 1.0):
                    arrows.append((np.array([sx * 95.0, -140.0, -110.0]), np.array([sx * 145.0, -175.0, -160.0])))
            elif rem_secs == ["left-side-pod", "right-side-pod"]:
                for pt in removing:
                    sx = -1.0 if pt.p[0] < 0 else 1.0
                    moved.append(replace(pt, p=pt.p + np.array([sx * 72.0, 0.0, 0.0])))
                for sx in (-1.0, 1.0):
                    arrows.append((np.array([sx * 170.0, -20.0, 200.0]), np.array([sx * 245.0, -20.0, 200.0])))
            else:
                d_vec = np.asarray(delta, dtype=float)
                moved = [replace(pt, p=pt.p + d_vec) for pt in removing]
                ctr = np.mean([pt.p for pt in removing], axis=0)
                arrows = [(ctr, ctr + d_vec)]
            pic_after = painter.picture(
                [*staying, *moved],
                new=removing,
                view=view,
                size=dual_size,
                annotate=painter.markers(arrows=arrows, arrow_color=REMOVE_RED),
                warn=warn_set,
            )
            cap2 = f"2. Lift / slide intact module off ({len(removing)} pcs)"

        cap1 = (
            f"1. Release the {len(fast_ids)} red-orange fastener(s) first"
            if fast_ids
            else "1. Pull straight off (no hidden pins)"
        )
        y_after = book.draw_diagrams(p, [(pic_before, cap1), (pic_after, cap2)], top=44.0, height=442.0)
        book.draw_bottom_strip(p, y_after + 6.0, instr, tip_txt, warning=bool(fast_ids))

        for s in rem_secs:
            remaining.pop(s, None)


def _write_opening(book: LegoBooklet, painter: InstructionRenderer, kart, plan, procurement, stock_secs):
    total_pcs = len(kart.flat(0.0, include_mario=True, include_body=True))
    add_tot = procurement["additional_lego_total_pieces"]
    add_mech = procurement["additional_mechanical_pieces"]
    add_cos = procurement["additional_cosmetic_pieces"]

    # =========================================================================
    # PAGE 1: COVER & CLICKABLE CHAPTER MAP
    # =========================================================================
    p = book.page("Cover and chapters")
    # Top banner
    p.draw_rect(pdf.Rect(book.margin, 18, book.width - book.margin, 64), color=None, fill=LEGO_BLUE, radius=0.14)
    book.text(p, book.margin + 18, 43, "LEGO 72037 RC KART", 19.0, (1, 1, 1), True)
    book.text(p, book.margin + 18, 57, f"Step-by-step building instructions · {total_pcs:,} pieces · {len(plan)} steps", 9.5, (0.85, 0.93, 1.0), False)
    badge = "PROTOTYPE EDITION"
    bw = book.bold.text_length(badge, 8.5) + 16
    p.draw_rect(pdf.Rect(book.width - book.margin - bw - 14, 30, book.width - book.margin - 14, 50), color=None, fill=LEGO_GOLD, radius=0.25)
    book.text(p, book.width - book.margin - bw - 6, 43.2, badge, 8.5, INK, True)

    # Left half: large crisp hero render!
    hero = painter.picture(
        kart.flat(0.0, include_mario=True, include_body=True),
        new=None,
        view=(1.0, -0.76, 1.05),
        size=(1060, 760),
    )
    hero_rect = pdf.Rect(book.margin, 76, book.margin + 422, 422)
    p.draw_rect(hero_rect, color=CARD_BORDER, fill=(1, 1, 1), width=0.9, radius=0.04)
    p.insert_image(pdf.Rect(hero_rect.x0 + 4, hero_rect.y0 + 4, hero_rect.x1 - 4, hero_rect.y1 - 4), stream=hero)

    # Prototype notice box under hero
    note_rect = pdf.Rect(book.margin, 432, book.margin + 422, 554)
    p.draw_rect(note_rect, color=AMBER, fill=WARM, width=0.8, radius=0.08)
    book.text(p, note_rect.x0 + 12, note_rect.y0 + 18, "Before you start", 10.2, AMBER, True)
    book.paragraph(
        p,
        note_rect.x0 + 12,
        note_rect.y0 + 34,
        "This digital prototype guide is generated from the verified CAD model; physical assembly and floor driving remain to be commissioned on real hardware. "
        "We recommend building and testing the standalone steering fixture first (steering-fixture/steering-fixture-assembly.pdf). "
        f"Reuse the fixture parts. The kart as shown uses LEGO 72037, {add_tot} ordered pieces, one hub and three motors. Test rack pivots A/B on the last page before closing the guides.",
        note_rect.width - 24,
        size=8.6,
        leading=12.2,
        color=AMBER,
    )

    # Right half: Clickable Chapter Contents
    rx = book.margin + 436
    rw = book.width - book.margin - rx
    p.draw_rect(pdf.Rect(rx, 76, rx + rw, 554), color=CARD_BORDER, fill=(1, 1, 1), width=0.9, radius=0.04)
    book.text(p, rx + 16, 100, "Build Chapters (click to jump)", 12.0, INK, True)
    p.draw_line((rx + 16, 108), (rx + rw - 16, 108), color=LINE, width=0.8)

    counts = Counter(ch for ch, _, _, _ in plan)
    first_step = 1
    disasm_pages = 7
    step_page_offset = 1 + disasm_pages  # 0-indexed: p0 cover, p1 prep, p2..p8 disasm -> Step 1 is page index 9 (page 10)
    toc_rows = [
        ("How to read & 1:1 ruler", "Visual guide + true-size gauges", 1),
        ("Ch 0 · Disassemble 72037", "Already-built set (D1–D7)", 2),
    ]
    for ci, ch_name in enumerate(counts, 1):
        last_step = first_step + counts[ch_name] - 1
        toc_rows.append((f"Ch {ci} · {ch_name}", f"Steps {first_step}–{last_step}", step_page_offset + first_step))
        first_step = last_step + 1
    toc_rows.append(("Final · Seat Mario & test checks", "Service access & bench checks", step_page_offset + len(plan) + 1))

    toc_rows.append(("Rack pivot comparison", "Loose-parts fit test", step_page_offset + len(plan) + 3))
    row_h = (540 - 116) / len(toc_rows)
    for idx, (sec_title, sub_lbl, target_page) in enumerate(toc_rows):
        yy = 122 + idx * row_h
        if idx % 2 == 1:
            p.draw_rect(pdf.Rect(rx + 10, yy - 12, rx + rw - 10, yy + row_h - 14), color=None, fill=(0.96, 0.975, 0.99), radius=0.12)
        book.text(p, rx + 16, yy + 2, sec_title, 9.2, INK, True, max_width=rw - 154)
        book.text(p, rx + rw - 134, yy + 2, sub_lbl, 8.0, SECONDARY, False, max_width=86)
        pno_s = f"p.{target_page + 1}"
        pw_pno = book.bold.text_length(pno_s, 8.2)
        book.text(p, rx + rw - 14 - pw_pno, yy + 2, pno_s, 8.2, LEGO_BLUE, True)
        book.links.append((
            p.number,
            {"kind": pdf.LINK_GOTO, "from": pdf.Rect(rx + 10, yy - 12, rx + rw - 10, yy + row_h - 14), "page": target_page},
        ))

    # =========================================================================
    # PAGE 2: HOW TO READ THIS BOOK + FULL 1:1 PRINTABLE AXLE & LIFTARM RULER!
    # =========================================================================
    p2 = book.page("How to read this book & 1:1 ruler")
    book.header_bar(p2, "Before you start", "Visual guide & true-size 1:1 Technic ruler", "PRINT AT 100% FOR TRUE SCALE")

    # Left column: Friendly how-to-read cards
    lx = book.margin
    lw = 354.0
    p2.draw_rect(pdf.Rect(lx, 44, lx + lw, 558), color=CARD_BORDER, fill=(1, 1, 1), width=0.9, radius=0.04)
    y = 68.0
    book.text(p2, lx + 16, y, "How to read every step", 12.0, INK, True)
    y += 18.0
    legend_items = [
        ("Yellow outline = new parts", LEGO_GOLD, "Every piece added in the current step is shown in its true LEGO color with a bright yellow outline (or red outline on yellow pieces). Green arrows show where pieces slide in."),
        ("Cream box = bench subassembly", BORDER_SUB, "Build this compact subassembly flat on the table first, then snap it onto the main kart in the following attach step."),
        ("Red-orange = remove 72037 parts", LEGO_RED, "In Chapter 0 and the three Bench Prep pages, red-orange highlights the exact original 72037 pieces to pop off first."),
        ("Flip Over / Turn 180° badges", LEGO_BLUE, "Watch for the icon next to the step number when the model flips upside down or rotates around."),
        ("Left & Right orientation", SECONDARY, "Left and right are always from Mario's driver's seat. Follow the FRONT compass arrow on every drawing."),
    ]
    for h_txt, swatch, body in legend_items:
        p2.draw_rect(pdf.Rect(lx + 16, y - 9, lx + 26, y + 1), color=INK, fill=swatch, width=0.6, radius=0.2)
        book.text(p2, lx + 34, y, h_txt, 9.4, INK, True)
        y = book.paragraph(p2, lx + 34, y + 13, body, lw - 50, size=8.3, leading=11.4, color=SECONDARY) + 10.0

    p2.draw_line((lx + 16, y - 2), (lx + lw - 16, y - 2), color=LINE, width=0.8)
    y += 12.0
    book.text(p2, lx + 16, y, "Two ways to start", 10.5, INK, True)
    y = book.paragraph(
        p2,
        lx + 16,
        y + 14,
        "• Already built LEGO 72037? Follow Chapter 0 (pages 3–9) to take off Mario, the wheels, pods, bumper, hood, engine, and exhausts intact.",
        lw - 32,
        size=8.4,
        leading=11.8,
        color=INK,
    ) + 6
    y = book.paragraph(
        p2,
        lx + 16,
        y,
        "• Starting from a new 72037 box? Skip Chapter 0 and build Mario + the retained shells using the official LEGO 72037 manual (bag & step numbers are noted on each shell page).",
        lw - 32,
        size=8.4,
        leading=11.8,
        color=INK,
    ) + 8
    ltitle = "Open official LEGO 72037 instructions (LEGO.com) →"
    book.text(p2, lx + 16, y, ltitle, 8.6, LEGO_BLUE, True)
    p2.insert_link({"kind": pdf.LINK_URI, "from": pdf.Rect(lx + 16, y - 9, lx + lw - 16, y + 4), "uri": STOCK_GUIDE_URL})

    # Right column: TRUE 1:1 SCALE AXLE & LIFTARM GAUGE CARD!
    rx2 = lx + lw + 12.0
    rw2 = book.width - book.margin - rx2
    p2.draw_rect(pdf.Rect(rx2, 44, rx2 + rw2, 558), color=LEGO_BLUE, fill=(1, 1, 1), width=1.1, radius=0.04)
    book.text(p2, rx2 + 16, 68, "1:1 Actual-Size Axle & Beam Ruler", 12.2, LEGO_BLUE, True)
    book.text(p2, rx2 + 16, 82, "Place your LEGO axles & beams directly onto these shapes (print at 100% scale, no fit-to-page).", 8.2, SECONDARY)

    # Axles section (2L .. 8L)
    ay = 96.0
    book.text(p2, rx2 + 16, ay + 6, "AXLES (circle badge)", 8.4, INK, True)
    ay += 14.0
    axle_list = [
        (2.0, "2", False, 0),
        (3.0, "3", False, 0),
        (4.0, "4", False, 0),
        (4.0, "4", True, 72),
        (5.0, "5", False, 0),
        (5.5, "5.5", True, 72),
        (6.0, "6", False, 0),
        (7.0, "7", False, 0),
        (8.0, "8", False, 0),
    ]
    # Lay short axles in 2 columns, longer ones full width
    for idx_a, (alen, albl, astop, acol) in enumerate(axle_list):
        if idx_a < 4:
            col_x = rx2 + 18 + (idx_a % 2) * 195
            row_y = ay + (idx_a // 2) * 23
            book.draw_1to1_bar(p2, col_x, row_y, "axle", alen, albl, astop, False, acol)
            if astop:
                book.text(p2, col_x + alen * STUD_PT + 48, row_y + 12.2, "stop", 7.2, SECONDARY)
        else:
            row_y = ay + 48 + (idx_a - 4) * 23
            book.draw_1to1_bar(p2, rx2 + 18, row_y, "axle", alen, albl, astop, False, acol)
            if astop:
                book.text(p2, rx2 + 18 + alen * STUD_PT + 48, row_y + 12.2, "with stop", 7.4, SECONDARY)

    # Liftarms section (3L .. 15L)
    by = 282.0
    p2.draw_line((rx2 + 16, by - 8), (rx2 + rw2 - 16, by - 8), color=LINE, width=0.8)
    book.text(p2, rx2 + 16, by + 6, "STRAIGHT TECHNIC BEAMS (square badge)", 8.4, INK, True)
    by += 16.0
    beam_list = [
        (3.0, "3", False, 72),
        (5.0, "5", False, 0),
        (6.0, "6", True, 71),
        (7.0, "7", False, 0),
        (7.0, "7", True, 72),
        (9.0, "9", False, 72),
        (11.0, "11", False, 0),
        (13.0, "13", False, 0),
        (15.0, "15", False, 72),
    ]
    for bi, (blen, blbl, bthin, bcol) in enumerate(beam_list):
        row_y = by + bi * 27.5
        book.draw_1to1_bar(p2, rx2 + 18, row_y, "beam", blen, blbl, False, bthin, bcol)
        if bthin:
            book.text(p2, rx2 + 18 + blen * STUD_PT + 48, row_y + 12.2, "thin", 7.4, SECONDARY)

    # Pages 3–9: Chapter 0 — State-Zero Disassembly (D1–D7)
    _write_state_zero_disassembly_chapter(book, painter, stock_secs)


def rack_pivot_comparison(book, painter, steering):
    """Illustrate loose parts only. The exported model always retains stack A."""
    by_name = {p.name: p for p in steering}
    plate = by_name["guided rack carrier plate 2x8"]
    rod = by_name["right articulated tie rod 6M"]
    axle, top, bottom = (by_name["right rack pivot " + key] for key in ("axle", "top bush", "bot bush"))
    pin = replace(by_name["right knuckle tie pin"], name="Trial 32002", color=19,
                  p=top.p + 3 * Y, r=rotation(Z, -90))
    page = book.page("Rack pivot comparison and loose-parts fit test")
    left = book.margin
    book.text(page, left, 48, "Rack pivot fit test   /   one joint shown", 18, INK, True)
    book.text(page, left, 69, "Test loose parts before closing the rack. Neither arrangement has been physically validated.", 9.5, AMBER, True)
    width = (book.inner - 16) / 2
    for i, (title, items, caption) in enumerate((
        ("A   /   2L axle and smooth half bushes", [(top, -60), (axle, -38), (rod, 18), (bottom, 40)],
         "Use two 32062 axles and four smooth half bushes in total. Seat the upper flange between the studs. Reject a high bush or a bowed plate."),
        ("B   /   Tan 32002 pin", [(pin, -34), (rod, 18)],
         "Use the two spare 32002 pins instead of both axles and all four bushes. Long end down through plate and rod, collar on the plate. Check pullout."),
    )):
        x = left + i * (width + 16)
        book.text(page, x, 101, title, 10.4, INK, True)
        parts = [replace(p, p=p.p + dy * Y) for p, dy in items]
        picture = painter.picture([plate, *parts], None, view=(0.25, -0.46, 1.0), size=(920, 580),
                                  frame_parts=parts, pad_factor=1.32, bg=BG_SUB)
        page.insert_image(pdf.Rect(x, 112, x + width, 326), stream=picture)
        book.paragraph(page, x, 343, caption, width, 9.6, 13.5)
    y = 425
    for text in (
        "1. Keep two tan pins for the outer arms in either case. At one empty carrier hole, offer the rod underneath. Seat the trial fastener fully by hand without forcing it.",
        "2. Swing the rod freely and tug gently along the pivot axis. Reject drag, lifting, loose retention or distortion. Try the other arrangement if needed.",
        "3. Repeat on both sides. Under the 7L rails, slide the rack freely about 6.8 mm each way from centre. With the shaft fitted, reach both stops by hand without catching. If neither passes, stop before powering the motor.",
    ):
        y = book.paragraph(page, left, y, text, book.inner, 10, 14) + 8


def _write_closing(book: LegoBooklet, painter: InstructionRenderer, kart):
    dual_size = (900, 740)

    # Closing Page 1: Seat Mario & Snap On the Quick-Lift Seat Bucket
    p = book.page("Install Mario and quick-lift seat", progress=0.99)
    book.header_bar(p, "Final assembly", "Seat Mario on the quick-lift seat bucket", "795-PC MARIO FIGURE")
    full_mario = kart.flat(0.0, include_mario=True, include_body=True)
    y_after = book.draw_diagrams(
        p,
        [
            (painter.picture(full_mario, None, view=(1.0, -0.76, 1.05), size=dual_size), "Completed RC Kart · front three-quarter"),
            (painter.picture(full_mario, None, view=(-0.95, -0.72, -1.0), size=dual_size), "Rear three-quarter · twin exhausts & rear bumper"),
        ],
        top=44.0,
        height=410.0,
    )
    book.draw_bottom_strip(
        p,
        y_after + 6.0,
        "1. Press the intact Mario figure firmly onto your completed seat bucket so his back touches the curved backrest. "
        "2. Tilt Mario and the seat slightly forward, guide his boots neatly under the steering wheel, level the seat, and snap it onto the four black jumper studs.",
        "Check: Mario should sit clear of the dashboard and steering wheel, and the front wheels should sweep freely left and right.",
        warning=False,
        link=(STOCK_GUIDE_URL, "Building Mario from a new 72037 box? Open official steps 419–700 (LEGO.com) →"),
    )

    # Closing Page 2: Service Access & First Bench / Floor Checks
    p2 = book.page("Service access and commissioning", progress=1.0)
    book.header_bar(p2, "Final checks", "Service access & first power-on checks", "HARDWARE TESTS")
    no_mario = kart.flat(0.0, include_mario=False, include_body=True)
    service_mods = (
        kart.service_modules["mario-and-seat-deck"]
        | kart.service_modules["front-hood"]
        | kart.service_modules["rear-engine-hatch"]
    )
    serviced = [pt for pt in no_mario if pt.name not in service_mods]
    y_after2 = book.draw_diagrams(
        p2,
        [
            (painter.picture(no_mario, None, view=TOP, up=FRONT_UP, size=dual_size), "Ready to drive · press the yellow cap on the left to power on"),
            (painter.picture(serviced, None, view=TOP, up=FRONT_UP, size=dual_size), "Service mode · lift Mario + seat for USB-C charging, release hood joints for motor access"),
        ],
        top=44.0,
        height=376.0,
    )
    y2 = y_after2 + 16.0
    col_w = (book.inner - 24.0) / 3.0
    checks = (
        ("1. Quick-access check", "Press the yellow power button with Mario seated. Lift Mario & his seat as one unit to plug in USB-C. Release both hood ball joints before lifting the hood for motor access."),
        ("2. Wheels-off-ground test", "Prop the kart up so all four tyres hang free. Power on the BuWizz, confirm both rear motors drive forward together, and verify steering sweeps smoothly within stops."),
        ("3. Gentle floor trial", "Start at low power on a clean flat floor. Follow commissioning-checklist.md to check steering centering, wheel clearance under load, and cable strain relief."),
    )
    for ci, (ctitle, cbody) in enumerate(checks):
        cx = book.margin + ci * (col_w + 12.0)
        p2.draw_rect(pdf.Rect(cx, y2 - 6, cx + col_w, 558), color=CARD_BORDER, fill=(1, 1, 1), width=0.7, radius=0.06)
        book.text(p2, cx + 10, y2 + 10, ctitle, 9.4, LEGO_BLUE, True)
        book.paragraph(p2, cx + 10, y2 + 24, cbody, col_w - 20, size=8.2, leading=11.4, color=INK)


def _rotstep_for_view(view) -> str:
    """Convert an LDraw camera vector into an approximate LDCad/Studio `0 ROTSTEP pitch yaw 0 ABS` command."""
    vx, vy, vz = [float(v) for v in view]
    horiz = hypot(vx, vz)
    if horiz < 1e-6:
        return "0 ROTSTEP 90 0 0 ABS" if vy < 0 else "0 ROTSTEP -90 0 0 ABS"
    # LDraw +Y is down, +Z is forward. Camera at +view looking toward origin.
    pitch = round(degrees(atan2(-vy, horiz)), 1)
    yaw = round(degrees(atan2(vx, vz)), 1)
    return f"0 ROTSTEP {pitch:g} {yaw:g} 0 ABS"


def export_stepped_mpd(kart, plan, out_path: Path) -> Path:
    """Export a cleanly stepped LDraw MPD (`0 STEP` & `0 ROTSTEP`) matching our LEGO instruction steps.

    Standalone bench subassemblies and retained intact donor shells are organized as submodels so
    BrickLink Studio, LDCad, or LPub3D open the build with clean step sizing and sensible viewing angles.
    """
    submodels: list[tuple[str, list[str]]] = []
    main_lines = [
        "0 FILE 72037-kart-instructions.mpd",
        "0 LEGO 72037 RC Kart — Stepped Building Instructions",
        "0 Name: 72037-kart-instructions.mpd",
        "0 Author: Mario Bot project",
        "0 BFC CERTIFY CCW",
        "0 // Generated from ldraw/cad/kart_steps.py matching 72037-kart-assembly.pdf.",
    ]

    # Collect standalone subassemblies cleanly into submodels, plus main-kart inline steps!
    sub_buckets: dict[str, list[tuple[str, tuple, list[Placement]]]] = {}
    sub_order: list[str] = []
    emitted_subs: set[str] = set()

    def _sub_filename(label: str) -> str:
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in label).strip("-")
        while "--" in slug:
            slug = slug.replace("--", "-")
        return f"sub-{slug}.ldr"

    def _emit_sub_ref(label: str):
        if label in emitted_subs or label not in sub_buckets:
            return
        emitted_subs.add(label)
        fname = _sub_filename(label)
        main_lines.append(f"0 // Attach subassembly: {label}")
        main_lines.append(Placement(label, fname, 16, np.zeros(3), I).line())
        main_lines.append("0 STEP")

    last_rot = None
    for idx, (chapter, op_item, new, _prev) in enumerate(plan, 1):
        if not new and not op_item.attach:
            continue
        if op_item.subassembly:
            key = op_item.subassembly
            if key not in sub_buckets:
                sub_buckets[key] = []
                sub_order.append(key)
            if new:
                sub_buckets[key].append((f"Step {idx:03d}: {op_item.title}", op_item.view, list(new)))
            continue

        # If this step attaches a prior subassembly (or uses parts from drive subassemblies), reference it first.
        if op_item.special == "join-drives":
            _emit_sub_ref("LEFT & RIGHT DRIVE UNITS")
            _emit_sub_ref("LEFT & RIGHT GEARBOXES")
            _emit_sub_ref("CHASSIS RAILS")
        elif op_item.donor_module and "front hood" in op_item.donor_module.lower():
            _emit_sub_ref("RED FRONT HOOD PREP")
        elif op_item.attach:
            attach_names = {
                p.name
                for p in select(
                    ((s, p) for s, pl in kart.sections.items() if s not in MARIO_SECTIONS for p in pl),
                    op_item.attach,
                )
            }
            for sname in sub_order:
                if sname not in emitted_subs:
                    s_parts = {p.name for _, _, pl in sub_buckets[sname] for p in pl}
                    if s_parts & attach_names:
                        _emit_sub_ref(sname)
            if not new:
                continue

        rot = _rotstep_for_view(op_item.view)
        main_lines.append(f"0 // Step {idx:03d} [{chapter}]: {op_item.title}")
        if rot != last_rot:
            main_lines.append(rot)
            last_rot = rot
        for pt in new:
            main_lines.append(f"0 // {pt.name}")
            main_lines.append(pt.line())
        main_lines.append("0 STEP")

    # Emit any remaining bench subassemblies (e.g. Quick-lift seat bucket + Mario at the end).
    for sname in sub_order:
        _emit_sub_ref(sname)

    # Add Mario figure as final intact donor submodel.
    mario_parts = [p for sec in MARIO_SECTIONS for p in kart.sections[sec]]
    if mario_parts:
        main_lines.append("0 // Final: Seat intact 795-pc Mario figure")
        main_lines.append(Placement("mario-figure", "sub-mario-figure.ldr", 16, np.zeros(3), I).line())
        main_lines.append("0 STEP")

    if main_lines[-1] == "0 STEP":
        main_lines.pop()
    main_lines.append("0 NOFILE")

    # Write each subassembly submodel with its own internal `0 STEP` & `0 ROTSTEP` markers!
    for sname in sub_order:
        fname = _sub_filename(sname)
        slines = [f"0 FILE {fname}", f"0 {sname}", f"0 Name: {fname}", "0 BFC CERTIFY CCW"]
        s_rot = None
        for step_lbl, sview, splist in sub_buckets[sname]:
            slines.append(f"0 // {step_lbl}")
            rot = _rotstep_for_view(sview)
            if rot != s_rot:
                slines.append(rot)
                s_rot = rot
            for pt in splist:
                slines.append(f"0 // {pt.name}")
                slines.append(pt.line())
            slines.append("0 STEP")
        if slines[-1] == "0 STEP":
            slines.pop()
        slines.append("0 NOFILE")
        submodels.append((fname, slines))

    if mario_parts:
        mlines = ["0 FILE sub-mario-figure.ldr", "0 Original LEGO 72037 Mario figure (795 pcs)", "0 Name: sub-mario-figure.ldr"]
        for pt in mario_parts:
            mlines.append(pt.line())
        mlines.append("0 NOFILE")
        submodels.append(("sub-mario-figure.ldr", mlines))

    all_lines = list(main_lines)
    for _, slines in submodels:
        all_lines.append("")
        all_lines.extend(slines)

    out_path.write_text("\n".join(all_lines) + "\n", encoding="utf-8")
    return out_path


def build_assembly_pdf(
    kart,
    out_dir: Path,
    *,
    wiring: dict | None = None,
    audit_visibility: bool = False,
) -> dict:
    """Render the LEGO-set-grade landscape A4 instruction manual, step index JSON, and stepped LDraw MPD."""
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = build_plan(kart)
    if wiring is None:
        wiring = compute_wiring(kart, steer_angles=(-25.0, 0.0, 25.0))
    _, _, _, _, _, _, stock_secs = build_stock_reference()

    manifest = []
    rolling = []
    visibility_report = []

    with TemporaryDirectory(prefix="72037-kart-pdf-") as tmp:
        scratch = Path(tmp)
        procurement = export_provisional_procurement(kart, scratch / "procurement")
        painter = InstructionRenderer(kart.lib, scratch)
        book = LegoBooklet(painter)
        _write_opening(book, painter, kart, plan, procurement, stock_secs)

        prev_view = None
        prev_sub = True
        total_steps = len(plan)

        for idx, (chapter, op_item, new, previous) in enumerate(plan, 1):
            is_sub = bool(op_item.subassembly) or op_item.special.startswith("bench-prep-")
            progress = (idx + 7.0) / (total_steps + 10.0)
            page = book.page(f"{idx:03d} {op_item.title}", progress=progress)

            right_badge = op_item.subassembly if op_item.subassembly else (
                "BENCH PREP" if op_item.special.startswith("bench-prep-") else f"STEP {idx} OF {total_steps}"
            )
            book.header_bar(page, chapter, op_item.title, right_badge, subassembly=is_sub)

            entries = lego_part_entries_for_step(op_item, new, painter)
            orient_cue = _detect_orient_cue(
                prev_view,
                op_item.view,
                prev_sub=prev_sub,
                cur_sub=is_sub,
                cur_special=op_item.special,
            )

            # Top parts callout box + big step number + 1:1 Technic length gauge bar.
            y_diag_top = book.draw_parts_and_gauges(page, entries, top=38.0, step_num=idx, orient_cue=orient_cue)

            if audit_visibility:
                painter.reset_step_audit()
            images = detail_images(
                kart,
                painter,
                chapter,
                op_item,
                new,
                previous,
                wiring,
                rolling,
                stock_secs=stock_secs,
                audit_ids=audit_visibility,
            )
            if audit_visibility and new:
                custom_new = [pt.name for pt in new if "(#" not in pt.name]
                if custom_new:
                    vis = {nm: painter.step_part_pixels.get(nm, 0) for nm in custom_new}
                    hidden = [nm for nm, px in vis.items() if px < 40]
                    visibility_report.append({
                        "step": idx,
                        "title": op_item.title,
                        "min_pixels": min(vis.values()),
                        "hidden": hidden,
                        "counts": vis,
                    })

            # Reserve bottom strip space cleanly for plain-English instruction & optional tip box.
            bottom_h = 56.0 if (op_item.note or op_item.special == "motor") else 40.0
            diag_h = (book.height - 22.0 - bottom_h) - y_diag_top
            y_after = book.draw_diagrams(page, images, top=y_diag_top, height=diag_h, subassembly=is_sub)

            link = (
                (MOTOR_MEASUREMENTS_URL, "BuWizz motor output measurements (Brick Experiment Channel) →")
                if op_item.special == "motor"
                else None
            )
            book.draw_bottom_strip(
                page,
                y_after + 4.0,
                op_item.instruction,
                op_item.note,
                warning=(op_item.special in ("motor", "wiring", "pinion-mesh") or op_item.special.startswith("bench-prep-")),
                link=link,
            )

            manifest.append({
                "step": idx,
                "pdf_page": page.number + 1,
                "chapter": chapter,
                "title": op_item.title,
                "subassembly": op_item.subassembly,
                "custom_pieces": sum(1 for pt in new if "(#" not in pt.name),
                "donor_shell_pieces": sum(1 for pt in new if "(#" in pt.name),
                "placements": [pt.name for pt in new],
            })
            if not op_item.set_aside:
                rolling.extend(new)
            prev_view = op_item.view
            prev_sub = is_sub

        _write_closing(book, painter, kart)
        rack_pivot_comparison(book, painter, kart.sections["front-steering"])
        total_pages = len(book.document)
        pdf_path = out_dir / PDF_NAME
        book.write(pdf_path)

    stepped_mpd_path = export_stepped_mpd(kart, plan, out_dir / STEPPED_MPD_NAME)

    index_payload = {
        "manual": PDF_NAME,
        "stepped_mpd": STEPPED_MPD_NAME,
        "milestone": "V5 M3.1 Prototype Release",
        "format": "A4 landscape LEGO-style",
        "total_pages": total_pages,
        "disassembly_pages": 7,
        "total_steps": len(manifest),
        "stock_mario_steps": "419-700",
        "stock_mario_placements": sum(len(kart.sections[s]) for s in MARIO_SECTIONS),
        "non_mario_placements_covered": sum(len(m["placements"]) for m in manifest),
        "steps": manifest,
    }
    index_path = out_dir / STEP_INDEX
    index_path.write_text(json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = {
        "pdf_path": str(pdf_path),
        "index_path": str(index_path),
        "stepped_mpd_path": str(stepped_mpd_path),
        "pages": total_pages,
        "steps": len(manifest),
    }
    if audit_visibility:
        result["visibility_report"] = visibility_report
    return result


if __name__ == "__main__":
    from ldraw.cad.model import Kart

    kart = Kart()
    res = build_assembly_pdf(kart, Path("build/kart"), audit_visibility=True)
    print(f"Generated {res['pdf_path']} ({res['pages']} pages, {res['steps']} steps) & {res['stepped_mpd_path']}")
    flagged = [r for r in res.get("visibility_report", []) if r["hidden"]]
    print(f"Visibility audit: {len(flagged)} steps with <40 px parts")
    for r in flagged:
        print(f"  Step {r['step']:3d}: {r['title']} -> {r['hidden']} (min={r['min_pixels']} px)")
