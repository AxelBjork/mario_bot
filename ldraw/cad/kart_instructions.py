"""Printable A4 step-by-step LEGO-style assembly instructions PDF for LEGO 72037 RC V5 Milestone 3."""
from collections import Counter
from dataclasses import replace
from io import BytesIO
import json
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageFont
import pymupdf as pdf

from ldraw.cad.geometry import I, Placement, X, Y, Z
from ldraw.cad.inventory import PALETTE, catalog
from ldraw.cad.kart_steps import (
    AFT,
    FRONT_UP,
    ISO,
    MARIO_SECTIONS,
    TOP,
    UP,
    build_plan,
    select,
)
from ldraw.cad.kart_procurement import export_provisional_procurement
from ldraw.cad.pdf import ACCENT, AMBER, INK, LINE, PANEL, SECONDARY, WARM, Guide
from ldraw.cad.render import Renderer
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.wiring import compute_wiring

PDF_NAME = "72037-kart-assembly.pdf"
STEP_INDEX = "construction-steps.json"
STOCK_GUIDE_URL = "https://www.lego.com/en-us/service/building-instructions/72037"
MOTOR_MEASUREMENTS_URL = (
    "https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor"
)

LEAD_COLORS = ("#9c4019", "#573b98", "#007465")
MARK_BLUE = "#004b78"

NATURAL_COLOR_PARTS = {
    "t1190c01.dat",
    "t1116c01.dat",
    "22169.dat",
    "56908.dat",
    "41897.dat",
    "15038.dat",
    "44771.dat",
    "e6523148_print.dat",
    "e6523149_print.dat",
    "35394.dat",
    "44375b.dat",
    "2741.dat",
}
BLUE_PIN_PARTS = {"42924.dat", "3673.dat", "32002.dat", "43093.dat"}

PART_NAMES = {
    "10928": "8T reinforced spur gear",
    "11477": "1 × 2 curved slope",
    "15038": "Original rear wheel rim",
    "15068": "2 × 2 curved slope",
    "15100": "Right-angle pin connector",
    "15573": "1 × 2 jumper plate (center stud)",
    "22169": "88013 Powered Up L motor",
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
    "32002": "3/4 frictionless pin",
    "32016": "Angled connector #3 (157.5°)",
    "32056": "Thin 3 × 3 keyed elbow",
    "32062": "2L notched axle",
    "32063": "Thin 6L liftarm",
    "32065": "Thin 7L liftarm",
    "32073": "5L axle",
    "32123b": "Half bush",
    "32140": "2 × 4 L-shaped liftarm",
    "32192": "Angled connector #4 (135°)",
    "32209": "5.5L axle with stop",
    "32278": "15L liftarm",
    "32316": "5L liftarm",
    "32523": "3L liftarm",
    "32524": "7L liftarm",
    "32525": "11L liftarm",
    "3460": "1 × 8 plate",
    "35394": "Original yellow front hubcap",
    "3623": "1 × 3 plate",
    "3648b": "24T spur gear",
    "3673": "2L smooth pivot pin",
    "3701": "1 × 4 Technic brick",
    "3705": "4L axle",
    "3706": "6L axle",
    "3707": "8L axle",
    "3710": "1 × 4 plate",
    "3713": "Full Technic bush",
    "3737": "10L axle",
    "3738": "2 × 8 Technic plate",
    "3743": "1 × 4 linear gear rack",
    "3795": "2 × 6 plate",
    "39793": "3 × 3 perpendicular block",
    "4032a": "2 × 2 round plate (axle)",
    "40490": "9L liftarm",
    "41239": "13L liftarm",
    "41897": "Original front tyre",
    "42003": "Axle & pin cross block",
    "4274": "Half pin with stud",
    "42924": "3L friction pin",
    "43093": "Axle pin w/ friction",
    "43857": "2L liftarm",
    "44294": "7L axle",
    "44771": "Original rear tyre",
    "44861": "1 × 2 plate w/ vertical C-clip",
    "4519": "3L axle",
    "48336": "1 × 2 plate w/ handle bar",
    "54200": "1 × 1 cheese slope",
    "56908": "Original front wheel rim",
    "60483": "2L liftarm (pin + keyed axle)",
    "60484": "3 × 3 T-shaped liftarm",
    "61332": "2L friction pin",
    "63864": "1 × 3 smooth tile",
    "6536": "Axle & pin perpendicular sleeve",
    "6541": "1 × 1 Technic brick",
    "87083": "4L axle with stop",
    "89678": "Half pin w/ friction & stud",
    "93273": "1 × 4 double curved slope",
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
    71: "Light Bluish Gray",
    72: "Dark Bluish Gray",
    256: "Black Rubber",
}


class InstructionRenderer(Renderer):
    """Highlights new parts in crisp teal/blue against muted cool-grey prior context (or red-orange fasteners in disassembly)."""

    def __init__(self, library, scratch: Path, *, jpeg_quality: int = 84):
        super().__init__(library, size=(840, 520))
        self.scratch = scratch
        self.jpeg_quality = jpeg_quality
        self.active = None
        self.warning_highlight = None
        self.label_font = ImageFont.load_default(size=20)
        self.icons = {}

    def scene(self, placements):
        faces, colors = super().scene(placements)
        if self.active is None and not self.warning_highlight:
            return faces, colors
        first = 0
        warn_set = self.warning_highlight or set()
        for p in placements:
            count = len(self.lib.mesh(p.part)[0])
            end = first + count
            if p.name in warn_set:
                # Bright red-orange highlight for stock fasteners/pins/clips to release FIRST during disassembly!
                colors[first:end] = (0.90, 0.22, 0.10)
            elif self.active is not None and p.name not in self.active:
                colors[first:end] = (0.74, 0.78, 0.82)
            elif "(#" in p.name or p.part in NATURAL_COLOR_PARTS:
                # Preserve natural LEGO colors for intact donor shells, motors, wheels & steering wheel
                pass
            elif p.part in BLUE_PIN_PARTS:
                colors[first:end] = (0.13, 0.32, 0.76)
            else:
                colors[first:end] = (0.07, 0.56, 0.57)
            first = end
        return faces, colors

    def picture(self, placed, new=None, *, view=ISO, up=UP, annotate=None, icon=False, warn=None):
        self.active = None if new is None else {p.name for p in new}
        self.warning_highlight = set(warn) if warn else None
        file = self.scratch / "diagram.png"
        self.save(placed, file, view, up, "", annotate=annotate)
        self.warning_highlight = None
        with Image.open(file) as graphic:
            cropped = graphic.crop((0, 35, graphic.width, graphic.height))
            if icon:
                cropped.thumbnail((170, 105), Image.Resampling.LANCZOS)
            stream = BytesIO()
            cropped.save(stream, format="JPEG", quality=self.jpeg_quality if not icon else 82, subsampling=0)
        return stream.getvalue()

    def icon(self, part: Placement) -> bytes:
        key = ("single", part.part, part.color)
        if key not in self.icons:
            self.icons[key] = self.picture(
                [Placement(part.name, part.part, part.color, np.zeros(3), I)],
                new=None,
                view=(1.0, -0.85, 1.0),
                icon=True,
            )
        return self.icons[key]

    def group_icon(self, key: str, placements: list[Placement], view=ISO) -> bytes:
        ckey = ("group", key)
        if ckey not in self.icons:
            self.icons[ckey] = self.picture(placements, new=None, view=view, icon=True)
        return self.icons[ckey]

    def arrow(self, draw, start, end, color=MARK_BLUE):
        sx, sy = start
        x, y = end
        d = hypot(x - sx, y - sy)
        if d < 2:
            return
        a, b = (x - sx) / d, (y - sy) / d
        draw.line((sx, sy, x, y), fill="white", width=7)
        draw.line((sx, sy, x, y), fill=color, width=3)
        draw.polygon(
            ((x, y), (x - 11 * a + 6.5 * b, y - 11 * b - 6.5 * a), (x - 11 * a - 6.5 * b, y - 11 * b + 6.5 * a)),
            fill=color,
        )

    def front_indicator(self, draw, project):
        x, y = project(Z)
        u, v = project(np.zeros(3))
        length = hypot(x - u, y - v)
        if length < 1e-8:
            return
        dx, dy = (x - u) / length, (y - v) / length
        draw.rounded_rectangle((14, 49, 96, 129), radius=9, fill="white", outline="#7d8f9d", width=2)
        cx, cy = 55, 83
        self.arrow(draw, (cx - 21 * dx, cy - 21 * dy), (cx + 18 * dx, cy + 18 * dy))
        draw.text((55, 114), "FRONT", font=self.label_font, fill=MARK_BLUE, anchor="mm")

    def markers(self, points=(), paths=(), arrows=(), front=True):
        def annotate(draw, project):
            for route, color in paths:
                xy = [project(p) for p in route]
                draw.line(xy, fill="white", width=11, joint="curve")
                draw.line(xy, fill=color, width=6, joint="curve")
            for start, end in arrows:
                self.arrow(draw, project(start), project(end))
            for point, label, color in points:
                x, y = project(point)
                draw.ellipse((x - 14, y - 14, x + 14, y + 14), outline="white", width=6)
                draw.ellipse((x - 14, y - 14, x + 14, y + 14), outline=color, width=3)
                if label:
                    draw.text((x + 19, y - 17), label, fill=color, font=self.label_font, stroke_width=3, stroke_fill="white")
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
    return [p for p in placements if _side_of(p) == side]


def detail_images(kart, painter: InstructionRenderer, chapter: str, operation, new, previous, wiring, rolling):
    special = operation.special
    if special == "wiring":
        paths = [(route["waypoints_ldu"], color) for route, color in zip(wiring["routes"], LEAD_COLORS, strict=True)]
        return [
            (
                painter.picture(rolling, [], view=TOP, up=FRONT_UP, annotate=painter.markers(paths=paths)),
                "Top view · orange & purple PF rear leads · teal PU steering lead",
            ),
            (
                painter.picture(rolling, [], view=(-1.0, -0.45, 1.0), annotate=painter.markers(paths=paths)),
                "Front-left 3/4 view · keep smooth >= 16 mm bend loops clear of rack & gears",
            ),
        ]

    installed = [*previous, *new]

    if operation.attach:
        moving = select(
            ((section, p) for section, pieces in kart.sections.items() for p in pieces),
            operation.attach,
        )
        moving_names = {p.name for p in moving}
        base = [p for p in previous if p.name not in moving_names]
        delta = np.asarray(operation.spread)
        lifted = [replace(p, p=p.p + delta) for p in moving]
        center = np.mean([p.p for p in moving], axis=0)
        return [
            (painter.picture([*base, *lifted], moving, view=operation.view,
                             annotate=painter.markers(arrows=[(center + delta, center)])), "Lower into place"),
            (painter.picture(installed, moving, view=operation.view, annotate=painter.markers()), "In place"),
        ]

    if special == "pinion-mesh":
        # Left panel: exploded horizontal insertion of 88013 + 7L shaft + 8T pinion
        moved = []
        arrows = []
        for p in new:
            if p.name == "88013 centerline steering motor":
                q = replace(p, p=p.p + np.array([0.0, 0.0, 48.0]))
            elif p.name == "steering primary shaft":
                q = replace(p, p=p.p + np.array([0.0, 0.0, -65.0]))
            elif p.name == "steering shaft rear collar":
                q = replace(p, p=p.p + np.array([0.0, 0.0, -75.0]))
            else:
                q = p
            moved.append(q)
            if not np.allclose(q.p, p.p):
                arrows.append((q.p, p.p))
        p_exp = painter.picture([*previous, *moved], new, view=(-0.92, -0.42, 0.55), annotate=painter.markers(arrows=arrows))
        # Right panel: sectional close-up removing near (-X) spine & cheek so positive 8T-to-3743 mesh is crystal clear!
        sec_parts = [
            p for p in installed
            if not (p.p[0] < -15.0 and any(k in p.name for k in ("spine", "cheek", "cradle leg", "motor lower rail", "vertical strap", "strap ", "mount pin", "hard stop pin")))
        ]
        p_sec = painter.picture(sec_parts, new, view=(-0.94, -0.22, 0.35), annotate=painter.markers())
        return [
            (p_exp, "Slide the axle in from the rear"),
            (p_sec, "Cutaway · gear teeth meet the rack"),
        ]

    if special in ("hub-bench", "motor-mount"):
        body = next(p for p in new if p.part in ("t1116c01.dat", "22169.dat"))
        pictures = []
        for side, sign in (("Left", -1), ("Right", 1)):
            side_parts = [p for p in new if p is not body and sign * p.p[0] > 0]
            moved = [
                replace(p, p=p.p + sign * (54 if "mount pin" in p.name or p.name.startswith("hub pin")
                                           else 30) * X)
                for p in side_parts
            ]
            arrows = [(start.p, end.p) for start, end in zip(moved, side_parts, strict=True)]
            pictures.append((
                painter.picture([*previous, body, *moved], [body, *side_parts],
                                view=(sign, 0.48, -0.72), annotate=painter.markers(arrows=arrows)),
                f"{side} side · use the lower holes",
            ))
        return pictures

    if special in ("rack-guide", "button-plunger"):
        def insertion_offset(part):
            if "bot retainer" in part.name or part.name.endswith("drive collar"):
                return 34.0
            return -65.0 if "top retainer" in part.name or part.name.endswith("plunger cap") else -40.0

        moved = [
            replace(p, p=p.p + insertion_offset(p) * Y)
            for p in new
        ]
        arrows = [(start.p, end.p) for start, end in zip(moved, new, strict=True)]
        caption = "Fit the axle and both half bushes" if special == "button-plunger" else "Fit the axles and half bushes"
        return [
            (painter.picture([*previous, *moved], new, view=operation.view,
                             annotate=painter.markers(arrows=arrows)), caption),
            (painter.picture(installed, new, view=operation.view, annotate=painter.markers()), "In place"),
        ]

    if special == "pods-donor":
        out = []
        for side, sign in (("left", -1), ("right", 1)):
            side_prev = [p for p in previous if _side_of(p) == side]
            side_new = [p for p in new if _side_of(p) == side]
            stock_new = [p for p in side_new if "(#" in p.name]
            mount_new = [p for p in side_new if "(#" not in p.name]
            moved = [replace(p, p=p.p + sign * 55.0 * X) for p in stock_new]
            ctr = np.mean([p.p for p in stock_new], axis=0)
            arrows = [(ctr + sign * 55.0 * X, ctr)]
            view = (sign * 1.0, -1.15, 1.05)
            out.append((
                painter.picture([*side_prev, *mount_new, *moved], side_new, view=view, annotate=painter.markers(arrows=arrows)),
                f"{side.capitalize()} pod · install rail mounts & slide intact shell inward",
            ))
        return out

    paired = (
        chapter.startswith("Rear ")
        or special in ("front-stack", "front-kingpin", "rear-wheel")
        or (chapter == "Side pods, rear engine and valance" and "pod" in operation.title.lower())
    )
    if paired:
        result = []
        for side, sign in (("left", -1), ("right", 1)):
            examples = _focused(operation, installed, side)
            added = _focused(operation, new, side)
            view = (sign * abs(operation.view[0]), *operation.view[1:])
            points = []
            arrows = []
            title = f"{side.capitalize()} side"
            if special == "motor":
                (motor,) = added
                motor_outs = [
                    f for f in kart.lib.references("t1190c01.dat", lambda pt: pt == "axlehole.dat")
                    if f[2] == ("991.dat", "axlehole.dat")
                ]
                slow_local = min(motor_outs, key=lambda f: f[0][0])[0] if motor_outs else np.array([-50.0, 0.0, 0.0])
                point = motor.p + motor.r @ slow_local
                points = [(point, "", MARK_BLUE)]
                view = (sign, -0.12, 0.0)
                title = f"{side.capitalize()} motor · use the circled outer socket (slower)"
            elif special == "rear-stack" and all(p.part == "32123b.dat" for p in added):
                moved = [replace(p, p=p.p + sign * 36.0 * X) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                examples = [*_focused(operation, previous, side), *moved]
                title = f"{side.capitalize()} gearbox · two half bushes"
            elif special == "rear-stack":
                shifts = {"3706.dat": 60.0, "3707.dat": 85.0, "3737.dat": 85.0}
                moved = [replace(p, p=p.p + sign * shifts[p.part] * X) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                examples = [*_focused(operation, previous, side), *moved]
                title = f"{side.capitalize()} gearbox · slide both axles inward"
            elif special == "front-kingpin":
                moved = []
                for p in added:
                    if "kingpin" in p.name and "bush" not in p.name:
                        q = replace(p, p=p.p + np.array([0.0, -55.0, 0.0]))
                    elif "lower kingpin bush" in p.name:
                        q = replace(p, p=p.p + np.array([0.0, 35.0, 0.0]))
                    else:
                        q = p
                    moved.append(q)
                    if not np.allclose(q.p, p.p):
                        arrows.append((q.p, p.p))
                examples = [*_focused(operation, previous, side), *moved]
                title = f"{side.capitalize()} kingpin · drop 6L axle down & cap bottom"
            elif special in ("front-stack", "rear-wheel"):
                def _offset(p):
                    if "hubcap" in p.name and "adapter" not in p.name:
                        return 72.0
                    if "adapter" in p.name:
                        return 56.0
                    if "outer" in p.name or "cap thrust" in p.name:
                        return 44.0
                    if "spindle inner collar" in p.name:
                        return -35.0
                    if "spindle inner spacer" in p.name:
                        return 22.0
                    if "spindle" in p.name:
                        return 65.0
                    return 34.0
                moved = [replace(p, p=p.p + sign * _offset(p) * X) for p in added]
                arrows = [
                    (q.p, p.p)
                    for q, p in zip(moved, added, strict=True)
                    if "tyre" not in p.name and "spacer" not in p.name and "outer" not in p.name and "adapter" not in p.name
                ]
                examples = [*_focused(operation, previous, side), *moved]
                fitting_cap = any("hubcap" in p.name for p in added)
                action = "add the cap" if fitting_cap else "slide on the wheel"
                title = f"{side.capitalize()} wheel · {action}"
            elif operation.spread:
                dx, dy, dz = operation.spread
                delta = np.array([sign * dx, dy, dz])
                moved = [replace(p, p=p.p + delta) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                examples = [*_focused(operation, previous, side), *moved]
            result.append((
                painter.picture(examples, added, view=view, annotate=painter.markers(points, arrows=arrows)),
                title,
            ))
        return result

    up = FRONT_UP if operation.view == TOP else UP
    render = painter.picture(installed, new, view=operation.view, up=up, annotate=painter.markers())
    if operation.spread:
        delta = np.asarray(operation.spread, dtype=float)
        # Explode custom parts (or the whole intact donor module) cleanly with compact representative arrows
        moved = [replace(p, p=p.p + delta) for p in new]
        if len(new) <= 16:
            arrows = [(q.p, p.p) for q, p in zip(moved, new, strict=True)]
        else:
            # Show 1 clean center arrow for multi-piece intact donor shells
            ctr = np.mean([p.p for p in new], axis=0)
            arrows = [(ctr + delta, ctr)]
        exploded = painter.picture(
            [*previous, *moved], new, view=operation.view, up=up, annotate=painter.markers(arrows=arrows)
        )
        return [
            (exploded, "Fit the highlighted parts"),
            (render, "In place"),
        ]
    return [(render, "Highlighted parts go here")]


def part_cards_for_step(step, new: list[Placement], painter: InstructionRenderer):
    """Build compact (icon_bytes, label, subtitle) cards; collapse intact donor shells into 1 donor card."""
    cards = []
    stock_parts = [p for p in new if "(#" in p.name]
    custom_parts = [p for p in new if "(#" not in p.name]

    if stock_parts:
        donor_title = step.donor_module or f"Original 72037 subassembly ({len(stock_parts)} pcs)"
        icon_bytes = painter.group_icon(f"donor::{step.title}", stock_parts, view=step.view if step.view != TOP else ISO)
        cards.append((icon_bytes, f"1× {donor_title}", "Retained donor 72037 module"))

    grouped = {}
    for p in custom_parts:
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


class KartGuide(Guide):
    """A4 printable instruction booklet with clickable TOC, 3D part cards, and strict overflow checking."""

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
        # Stack 2 full-width diagrams vertically (same crisp detail as V4 booklet!)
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
                # Fit slightly smaller single line if >= 6.4 pt, else cleanly wrap onto 2 lines inside the card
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
            "subject": "Step-by-step State-Zero disassembly and workbench build guide for the 224 mm RC kart",
            "author": "Mario Bot project",
            "keywords": "72037, LEGO, LDraw, Technic, BuWizz, RC kart, disassembly, assembly",
        })
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


def _write_state_zero_disassembly_chapter(guide: KartGuide, painter: InstructionRenderer):
    """Chapter 0: 7 incremental illustrated disassembly pages starting from assembled LEGO 72037 (State Zero)."""
    _, _, _, _, _, _, stock_secs = build_stock_reference()

    def _sid(name: str) -> int | None:
        if "(#" in name and name.endswith(")"):
            try:
                return int(name.rsplit("(#", 1)[1][:-1])
            except ValueError:
                return None
        return None

    # Track remaining stock sections as the owner strips assembled LEGO 72037 step-by-step
    remaining = {sec: list(pl) for sec, pl in stock_secs.items() if sec != "brick-separator"}

    def _all_remaining(exclude=()):
        return [p for s, pl in remaining.items() if s not in exclude for p in pl]

    def _warn_names(ids: set[int]):
        return {p.name for pl in remaining.values() for p in pl if _sid(p.name) in ids}

    disassembly_stages = [
        (
            "D1",
            "Lift Mario & drop display stand intact",
            "Bags 10–16 (steps 419–700) · Bag 1 stand",
            ["mario-body", "mario-head", "mario-cap", "display-stand"],
            {1302},
            (1.0, -0.76, 1.0),
            (0.0, -55.0, 0.0),
            "1. Gently raise Mario's ball-jointed arms upward ~25° to clear the stock steering wheel rim (#1302, highlighted red-orange), then lift the complete 795-piece Mario figure straight upward and set aside intact.\n"
            "2. Lift the kart off the 65-piece black display stand (drops straight downward +Y; FCL: direct_clear). Do NOT disassemble Mario or the display stand.",
            "Retained intact: 795-pc Mario figure (reinstalled on quick-lift seat pan in Final Assembly). Set aside: 65-pc display stand.",
            "Rigid-body FCL verifies display stand is directly clear; Mario requires manually tilting his articulated arms off wheel #1302 first.",
        ),
        (
            "D2",
            "Pull all 4 original wheels axially off spindles",
            "Bag 9, steps 359–374",
            ["wheel-assemblies"],
            set(),
            (1.0, -0.78, 1.0),
            None,
            "Pull all four original tyres, rims, and printed yellow hubcaps straight outward (±X) off the stock Technic spindles without removing tyres from rims. Keep front (narrow) and rear (wide) wheel pairs organized in your retained-parts tray.",
            "Retained intact: 4 wheels, 4 tyres, 4 printed yellow hubcaps (12 pcs) — mounted onto flush RC hubcap adapters in the wheels chapter.",
            "FCL status: direct_clear (0 obstructions once withdrawn past spindle length).",
        ),
        (
            "D3",
            "Unclip & withdraw twin exhausts intact",
            "Bag 5, steps 159–179",
            ["exhaust-assemblies"],
            {913, 914, 915},
            (0.95, -0.72, -1.05),
            None,
            "FIRST release the three rear engine manifold clip/socket retainers (#913/#914/#915, highlighted red-orange) at the base of the exhaust pipes, then withdraw both unsplit exhaust barrels aft-and-outward cleanly.",
            "Retained intact: Left & right twin exhaust barrels with yellow rings (29 pcs) — reinstalled intact onto the RC rear engine block in the exhaust step.",
            "FCL status: clear_after_fastener_release (6 raw crossings drop to 0 after releasing #913/#914/#915).",
        ),
        (
            "D4",
            "Unpin red front hood & detach steering column",
            "Bag 7, steps 246–305",
            ["red-front-hood", "steering-wheel-and-column"],
            {1294, 1387, 1393, 1394, 1405, 1525, 827},
            (-0.95, -0.75, 1.0),
            (0.0, -58.0, 0.0),
            "1. FIRST withdraw the upper steering column shaft pin (#1294) and unclip the five underside hood brackets (#1387/#1393/#1394/#1405/#1525, highlighted red-orange), then lift the complete red front hood with its M emblem straight upward (-Y).\n"
            "2. With the hood removed, release the lower dashboard coupler (#827) and pull the stock steering column aft-up. Keep the black 2741 steering wheel for the steering wheel step; sort the stock column shafts into the donor tray.",
            "Retained intact shell: 126-pc red front hood (adapted on the bench in the hood step) + 2741 steering wheel. Dismantled: stock column shafts.",
            "FCL status: clear_after_fastener_release (0 crossings once #1294, underside brackets, and #827 are released first).",
        ),
        (
            "D5",
            "Unpin & pull both side pods outward intact",
            "Bag 6, steps 180–245",
            ["left-side-pod", "right-side-pod"],
            {268, 270, 246, 247},
            (1.0, -0.82, 0.95),
            None,
            "FIRST release the two horizontal chassis retaining pins on each side (#268/#270 left, #246/#247 right, highlighted red-orange), then slide both 110-piece red-white-blue side pods straight outward (±X) without breaking apart their curved exterior shells.",
            "Retained intact shells: Left & right side pods (2 × 110 pcs) — only conflicting internal pins are removed on the bench in the pod step (keep white 1×6 tie plate #264/#240!).",
            "FCL status: clear_after_fastener_release (2 raw crossings per side drop to 0 once #268/#270 and #246/#247 are released).",
        ),
        (
            "D6",
            "Unpin front bumper & white shoulders forward",
            "Bag 8, steps 306–358",
            ["white-front-shoulders", "blue-lower-bumper"],
            {114, 140, 160},
            (0.95, -0.74, 1.05),
            (0.0, 0.0, 62.0),
            "FIRST release the three central stock front-frame retaining pins/bricks (#114, #140, #160, highlighted red-orange) linking the bumper nose to the stock front axle bulkhead, then pull the entire unsplit blue lower bumper and white front shoulders straight forward (+Z).",
            "Retained intact unsplit shell: 207-pc blue lower bumper & white shoulders (internal front-axle remnants removed on the bench in the bumper step; #115/#365 lock bricks retained!).",
            "FCL status: clear_after_fastener_release (8 raw crossings drop to 0 once #114/#140/#160 are released first).",
        ),
        (
            "D7",
            "Lift engine & seat, then dismantle stock core",
            "Bag 4 (steps 141–158) · Bags 1–3 core",
            ["engine-housing", "cockpit-and-seat"],
            {923, 932},
            (0.95, -0.78, -1.0),
            (0.0, -52.0, 0.0),
            "1. FIRST unclip the left & right rear engine hinge retainers (#923/#932, highlighted red-orange) and lift the full 106-piece rear engine housing straight upward intact.\n"
            "2. Lift the 40-piece black curved seat backrest and side bolsters vertically off the exposed core (direct_clear).\n"
            "3. Disassemble the remaining exposed stock chassis core (bottom panel: structural backbone, stock unpowered front/rear axles, and manual steering linkage) completely and sort reusable Technic pins, beams, bricks, and plates into your workbench trays.",
            "Retained intact: 106-pc engine housing & 40-pc seat backrest. Dismantled for donor parts: stripped stock core (~300 pcs).",
            "FCL status: engine clear_after_fastener_release (#923/#932); seat direct_clear (0 hits). Core is now fully exposed for donor harvesting.",
        ),
    ]

    for tag, title, official_ref, rem_secs, fast_ids, view, delta, instr, retention_txt, fcl_note in disassembly_stages:
        p = guide.page(f"Disassembly {tag} — {title}")
        guide.heading(p, "CHAPTER 0 · STATE-ZERO DISASSEMBLY", f"{tag} OF D7 · {official_ref}", title)

        removing = [pt for s in rem_secs for pt in remaining.get(s, ())]
        staying = _all_remaining(exclude=set(rem_secs))
        warn_set = _warn_names(fast_ids)

        # Panel 1: Assembled before this step (red-orange fasteners highlighted!)
        pic_before = painter.picture(
            [*staying, *removing],
            new=removing,
            view=view,
            annotate=painter.markers(),
            warn=warn_set,
        )

        # Panel 2: Exploded removal direction (or stripped core on D7!)
        if tag == "D7":
            after_d7 = _all_remaining(exclude=set(rem_secs))
            pic_after = painter.picture(after_d7, new=None, view=(1.0, -0.78, 1.0), annotate=painter.markers())
            cap2 = "Remaining exposed stock chassis core → dismantle completely for reusable donor parts"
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
                annotate=painter.markers(arrows=arrows),
                warn=warn_set,
            )
            cap2 = f"Withdraw cleanly after releasing red-orange fasteners ({len(removing)} pcs)"

        cap1 = (
            f"1. Release {len(fast_ids)} highlighted red-orange fastener(s) first"
            if fast_ids
            else "1. Direct unobstructed removal (no blocking fasteners)"
        )
        y = guide.diagrams(p, [(pic_before, cap1), (pic_after, cap2)], 96, dual_h=178) + 14
        for para in instr.split("\n"):
            y = guide.paragraph(p, guide.margin, y, para, guide.inner, 9.8, 14.2) + 6
        y = guide.paragraph(p, guide.margin, y + 2, retention_txt, guide.inner, 9.2, 13.4) + 8
        guide.box(p, y, fcl_note, warning=bool(fast_ids))

        # Remove these sections from remaining state for the next incremental diagram
        for s in rem_secs:
            remaining.pop(s, None)


def _write_opening(guide: KartGuide, painter: InstructionRenderer, kart, plan, procurement):
    total_pcs = len(kart.flat(0.0, include_mario=True, include_body=True))
    add_tot = procurement["additional_lego_total_pieces"]
    add_mech = procurement["additional_mechanical_pieces"]
    add_cos = procurement["additional_cosmetic_pieces"]

    # Page 1: Cover & Clickable Table of Contents
    p = guide.page("Cover and contents")
    guide.heading(p, "LEGO 72037 RC CONVERSION", "PROTOTYPE RELEASE · M3.1", "Conversion & assembly instructions")
    hero = painter.picture(kart.flat(0.0, include_mario=True, include_body=True), new=None, view=(1.0, -0.78, 1.05))
    guide.images(
        p,
        [(hero, f"224 mm wheelbase · dual 3:1 BuWizz drives · positive-mesh 8T:3743 steering · {total_pcs:,} pcs")],
        96,
        244,
    )
    y = guide.box(
        p,
        350,
        "Prototype guide based on the digital model. Physical assembly is still unverified. "
        "Build and test the standalone steering fixture first.",
        warning=True,
    )
    y = guide.paragraph(
        p,
        guide.margin,
        y + 14,
        "Remove the orange parts first in the disassembly chapter. In the build steps, "
        "teal and blue show where new pieces go. Use the part cards for their actual colors and quantities.",
        guide.inner,
        9.4,
        13.5,
    )
    # Cover, prep, seven disassembly pages, then the numbered build steps.
    counts = Counter(ch for ch, _, _, _ in plan)
    first_step = 1
    disasm_pages = 7
    step_page_offset = 1 + disasm_pages  # 0-indexed page of Step 1 is 2 + 7 = 9 -> 1 + 7 + step = 9!
    toc_rows = [
        ("Parts prep & sorting", "BOM, trays & fixture note", 1),
        ("Ch 0 · Disassemble 72037", "Stages D1–D7 (State Zero)", 2),
    ]
    for ch_name in counts:
        last_step = first_step + counts[ch_name] - 1
        toc_rows.append((ch_name, f"Steps {first_step:02d}–{last_step:02d}", step_page_offset + first_step))
        first_step = last_step + 1
    toc_rows.append(("Install Mario & commissioning", "Service access & hardware tests", step_page_offset + len(plan) + 1))
    guide.rule(p, y + 6)
    col_w = (guide.inner - 18) / 2
    row_h = 26.5
    toc_start = y + 20
    for idx, (sec_title, sub_lbl, target_page) in enumerate(toc_rows):
        col, row = idx % 2, idx // 2
        x = guide.margin + col * (col_w + 18)
        yy = toc_start + row * row_h
        guide.text(p, x, yy, sec_title, 9.4, INK, True)
        guide.text(p, x, yy + 11.0, sub_lbl, 8.0, SECONDARY)
        guide.links.append((
            p.number,
            {"kind": pdf.LINK_GOTO, "from": pdf.Rect(x, yy - 10, x + col_w, yy + 14), "page": target_page},
        ))

    # Page 2: Parts Preparation & Sorting
    p2 = guide.page("Parts preparation")
    guide.heading(p2, "Before you start", "WORKBENCH PREP", "Prepare donor parts and electronics")
    guide.paragraph(
        p2,
        guide.margin,
        106,
        "Start with steering-fixture/steering-fixture-assembly.pdf. For the kart, sort "
        f"{add_tot} extra LEGO pieces using the BOM CSVs ({add_mech} mechanical and {add_cos} cosmetic). "
        "Have one BuWizz 3.0 Pro, two BuWizz drive motors, and one LEGO 88013 motor ready.",
        guide.inner,
        9.8,
        14.4,
    )
    ref_parts = [
        pt for pt in kart.flat(0.0, include_mario=False, include_body=False)
        if pt.part in ("56908.dat", "41897.dat", "e6523148_print.dat", "15038.dat", "44771.dat", "e6523149_print.dat", "2741.dat")
        and pt.p[0] >= 0
    ]
    guide.images(
        p2,
        [(painter.picture(ref_parts, new=None, view=(1.0, -0.9, 1.0)), "Retained donor wheels, printed yellow hubcaps & original 2741 steering wheel")],
        214,
        236,
    )
    y2 = guide.paragraph(
        p2,
        guide.margin,
        472,
        "Left and right are from the driver's seat. Follow the FRONT arrow to orient the drawing. "
        "When a page shows both sides, the part cards count both sides together.",
        guide.inner,
        10.0,
        14.8,
    )
    y2 = guide.paragraph(
        p2,
        guide.margin,
        y2 + 12,
        "If the original kart is already built, follow Chapter 0 to lift off the stock modules. "
        "If starting from a new box, build the stock modules using the official LEGO guide.",
        guide.inner,
        10.0,
        14.8,
    )
    guide.linked(p2, STOCK_GUIDE_URL, "Open the official LEGO 72037 building instructions (LEGO.com)", y2 + 10)

    # Pages 3–9: Chapter 0 — Realistic Incremental State-Zero Disassembly (D1–D7)
    _write_state_zero_disassembly_chapter(guide, painter)


def _write_closing(guide: KartGuide, painter: InstructionRenderer, kart):
    # Closing Page 1: Seat Complete 795-Piece Mario & Quick-Lift Seat Bucket
    p = guide.page("Install Mario and quick-lift seat bucket")
    guide.heading(p, "Final assembly", "DONOR FIGURE · 795 PCS", "Seat Mario on the quick-lift bucket")
    full_mario = kart.flat(0.0, include_mario=True, include_body=True)
    guide.images(
        p,
        [
            (painter.picture(full_mario, new=None, view=(1.0, -0.78, 1.05)), "Complete V5 M3 Hybrid Kart · Mario seated"),
            (painter.picture(full_mario, new=None, view=(-0.95, -0.72, -1.0)), "Rear three-quarter · twin exhausts & valance"),
        ],
        100,
        220,
    )
    y = guide.paragraph(
        p,
        guide.margin,
        344,
        "Press the intact Mario onto the removable seat. His back should touch the curved backrest.",
        guide.inner,
        10.4,
        15.5,
    )
    y = guide.paragraph(
        p,
        guide.margin,
        y + 10,
        "Tip Mario and the seat forward slightly. Guide his boots under the steering wheel, "
        "level the seat, and press it onto the four mounting studs.",
        guide.inner,
        10.4,
        15.5,
    )
    guide.linked(p, STOCK_GUIDE_URL, "Open the official LEGO 72037 instructions (Mario steps 419–700)", y + 12)
    guide.box(
        p,
        y + 34,
        "Check that Mario clears the dashboard and steering wheel. Turn the front wheels by hand before powering on.",
        warning=True,
    )

    # Closing Page 2: Service Access & First Bench / Floor Commissioning
    p2 = guide.page("Service access and commissioning")
    guide.heading(p2, "Final checks", "SERVICE & COMMISSIONING", "Verify service access and bench tests")
    no_mario = kart.flat(0.0, include_mario=False, include_body=True)
    service_mods = kart.service_modules["mario-and-seat-deck"] | kart.service_modules["front-hood"] | kart.service_modules["rear-engine-hatch"]
    serviced = [pt for pt in no_mario if pt.name not in service_mods]
    guide.images(
        p2,
        [
            (painter.picture(no_mario, new=None, view=TOP, up=FRONT_UP), "Complete cockpit · yellow power pad accessible with Mario seated"),
            (painter.picture(serviced, new=None, view=TOP, up=FRONT_UP), "Seat bucket, hood & engine hatch lifted · direct USB-C & 88013 access"),
        ],
        100,
        245,
    )
    y2 = 368
    for title, body in (
        ("1. Service access check",
         "Press the yellow power button with Mario seated. Lift the seat for USB-C charging and lift the hood to reach the steering motor."),
        ("2. Check the kart with the wheels raised",
         "Check both drive directions. The gears should turn freely and the cables should stay clear. "
         "Use the commissioning checklist to set the steering limits."),
        ("3. Check the kart at low speed",
         "Follow commissioning-checklist.md for the floor trial. Check the wheels, seat, and cables "
         "after gentle starts and stops. Record the results before driving faster."),
    ):
        guide.text(p2, guide.margin, y2, title, 10.6, INK, True)
        y2 = guide.paragraph(p2, guide.margin, y2 + 15, body, guide.inner, 9.8, 14.5) + 10
    guide.box(
        p2,
        y2 + 4,
        "Physical assembly, bench steering calibration under load, cable strain relief, and floor driving remain open until hardware tests pass.",
        warning=True,
    )


def build_assembly_pdf(kart, out_dir: Path, *, wiring: dict | None = None) -> dict:
    """Render the disassembly, build steps, and final checks into a PDF and step index."""
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = build_plan(kart)
    if wiring is None:
        wiring = compute_wiring(kart, steer_angles=(-25.0, 0.0, 25.0))

    manifest = []
    rolling = []
    with TemporaryDirectory(prefix="72037-kart-pdf-") as tmp:
        scratch = Path(tmp)
        procurement = export_provisional_procurement(kart, scratch / "procurement")
        painter = InstructionRenderer(kart.lib, scratch)
        guide = KartGuide(painter)
        _write_opening(guide, painter, kart, plan, procurement)

        for idx, (chapter, op_item, new, previous) in enumerate(plan, 1):
            page = guide.page(f"{idx:02d} {op_item.title}")
            guide.heading(page, chapter, f"STEP {idx:02d} OF {len(plan):02d}", op_item.title)
            images = detail_images(kart, painter, chapter, op_item, new, previous, wiring, rolling)
            cards = part_cards_for_step(op_item, new, painter)
            card_rows = (len(cards) + (1 if len(cards) <= 2 else 2)) // (2 if len(cards) <= 2 else 3) if cards else 0
            # Adapt diagram height cleanly so every page stays generously spaced and never overflows y=798
            single_h = 285 if card_rows >= 3 or op_item.note else 320
            if op_item.donor_module:
                dual_h = 158 if card_rows >= 3 else 178
            elif card_rows >= 3 or op_item.note:
                dual_h = 210
            else:
                dual_h = 250 if card_rows <= 1 else 235
            y = guide.diagrams(page, images, 98, single_h=single_h, dual_h=dual_h) + 16
            y = guide.paragraph(page, guide.margin, y, op_item.instruction, guide.inner, 10.2, 14.8)
            if op_item.note:
                y = guide.box(page, y + 6, op_item.note, warning=(op_item.special in ("motor", "wiring"))) + 14
            if op_item.special == "motor":
                guide.linked(page, MOTOR_MEASUREMENTS_URL, "Independent BuWizz motor output measurements (Brick Experiment Channel)", y + 4)
                y += 20
            bottom = guide.part_cards(page, cards, y + 6) if cards else y
            if bottom > 798:
                raise ValueError(f"Instruction page {page.number + 1} (Step {idx}: {op_item.title}) overflows at {bottom:.1f} pt")
            manifest.append({
                "step": idx,
                "pdf_page": page.number + 1,
                "chapter": chapter,
                "title": op_item.title,
                "custom_pieces": sum(1 for pt in new if "(#" not in pt.name),
                "donor_shell_pieces": sum(1 for pt in new if "(#" in pt.name),
                "placements": [pt.name for pt in new],
            })
            rolling.extend(new)

        _write_closing(guide, painter, kart)
        total_pages = len(guide.document)
        pdf_path = out_dir / PDF_NAME
        guide.write(pdf_path)

    index_payload = {
        "manual": PDF_NAME,
        "milestone": "V5 M3.1 Prototype Release",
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
    return {"pdf_path": str(pdf_path), "index_path": str(index_path), "pages": total_pages, "steps": len(manifest)}


if __name__ == "__main__":
    from ldraw.cad.model import Kart
    kart = Kart()
    res = build_assembly_pdf(kart, Path("build/kart"))
    print(f"Generated {res['pdf_path']} ({res['pages']} pages, {res['steps']} steps)")
