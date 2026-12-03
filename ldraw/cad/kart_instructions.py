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
    CHAPTERS,
    FRONT_UP,
    ISO,
    MARIO_SECTIONS,
    TOP,
    UP,
    build_plan,
)
from ldraw.cad.pdf import ACCENT, AMBER, INK, LINE, PANEL, SECONDARY, WARM, Guide
from ldraw.cad.render import Renderer
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.wiring import compute_wiring

PDF_NAME = "72037-v5-m3-assembly.pdf"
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
BLUE_PIN_PARTS = {"42924.dat", "3673.dat", "32002.dat"}

PART_NAMES = {
    "10928": "8T reinforced spur gear",
    "11477": "1 × 2 curved slope",
    "15038": "Original rear wheel rim",
    "15068": "2 × 2 curved slope",
    "15100": "Right-angle pin connector",
    "22169": "88013 Powered Up L motor",
    "2741": "Original steering wheel",
    "3001": "2 × 4 brick",
    "3005": "1 × 1 brick",
    "3010": "1 × 4 brick",
    "3020": "2 × 4 plate",
    "3021": "2 × 3 plate",
    "3022": "2 × 2 plate",
    "3024": "1 × 1 plate",
    "3031": "4 × 4 plate",
    "3034": "2 × 8 plate",
    "3035": "4 × 8 plate",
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
    "32192": "Angled connector #4 (135°)",
    "32278": "15L liftarm",
    "32316": "5L liftarm",
    "32523": "3L liftarm",
    "32524": "7L liftarm",
    "32525": "11L liftarm",
    "3460": "1 × 8 plate",
    "3623": "1 × 3 plate",
    "3648b": "24T spur gear",
    "3673": "2L smooth pivot pin",
    "3701": "1 × 4 Technic brick",
    "3706": "6L axle",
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
    "43857": "2L liftarm",
    "44294": "7L axle",
    "44771": "Original rear tyre",
    "4519": "3L axle",
    "54200": "1 × 1 cheese slope",
    "56908": "Original front wheel rim",
    "60484": "3 × 3 T-shaped liftarm",
    "61332": "2L friction pin",
    "6536": "Axle & pin perpendicular sleeve",
    "6541": "1 × 1 Technic brick",
    "89678": "Half pin with stud (3/4)",
    "e6523148_print": "Original yellow front hubcap",
    "e6523149_print": "Original yellow rear hubcap",
    "t1116c01": "BuWizz 3.0 Pro hub",
    "t1190c01": "BuWizz drive motor",
}

BL_OVERRIDE = {
    "22169": "88013 / 22169",
    "42924": "6558 (3L pin)",
    "61332": "2780 (2L pin)",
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
    """Highlights new parts in crisp teal/blue against muted cool-grey prior context."""

    def __init__(self, library, scratch: Path):
        super().__init__(library, size=(840, 520))
        self.scratch = scratch
        self.active = None
        self.label_font = ImageFont.load_default(size=20)
        self.icons = {}

    def scene(self, placements):
        faces, colors = super().scene(placements)
        if self.active is None:
            return faces, colors
        first = 0
        for p in placements:
            count = len(self.lib.mesh(p.part)[0])
            end = first + count
            if p.name not in self.active:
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

    def picture(self, placed, new=None, *, view=ISO, up=UP, annotate=None, icon=False):
        self.active = None if new is None else {p.name for p in new}
        file = self.scratch / "diagram.png"
        self.save(placed, file, view, up, "", annotate=annotate)
        with Image.open(file) as graphic:
            cropped = graphic.crop((0, 35, graphic.width, graphic.height))
            if icon:
                cropped.thumbnail((170, 105), Image.Resampling.LANCZOS)
            stream = BytesIO()
            cropped.save(stream, format="JPEG", quality=93 if not icon else 88, subsampling=0)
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
            if not (p.p[0] < -15.0 and any(k in p.name for k in ("spine", "cheek", "cradle leg")))
        ]
        p_sec = painter.picture(sec_parts, new, view=(-0.94, -0.22, 0.35), annotate=painter.markers())
        return [
            (p_exp, "Slide 88013 forward pins & push 7L shaft through 8T pinion from rear"),
            (p_sec, "Sectional view · verify positive +1.77 mm 8T pinion-to-rack tooth mesh"),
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
            title = f"{side.capitalize()} side · installed position"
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
            elif special == "rear-stack" and any(p.part in ("3706.dat", "3737.dat") for p in added):
                shifts = {"3706.dat": 60.0, "3737.dat": 85.0}
                moved = [replace(p, p=p.p + sign * shifts[p.part] * X) for p in added]
                arrows = [(q.p, p.p) for q, p in zip(moved, added, strict=True)]
                examples = [*_focused(operation, previous, side), *moved]
                title = f"{side.capitalize()} gearbox · slide 6L input & 10L wheel axles inward"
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
                title = f"{side.capitalize()} wheel · slide spindle, wheel & flush cap inward"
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
            (exploded, "Bring the new parts into place"),
            (render, "Check the seated positions"),
        ]
    return [(render, "Check the seated positions")]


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
        self.text(p, self.margin, 821, "LEGO 72037  /  RC V5 MILESTONE 3 ASSEMBLY GUIDE", 8, SECONDARY, True)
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
            "title": "LEGO 72037 RC V5 Milestone 3 Assembly Instructions",
            "subject": "Step-by-step workbench instructions for the 224 mm V5 M3 hybrid RC kart",
            "author": "Mario Bot project",
            "keywords": "72037, LEGO, LDraw, Technic, BuWizz, V5, Milestone 3, assembly",
        })
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


def _write_opening(guide: KartGuide, painter: InstructionRenderer, kart, plan, out_dir: Path):
    # Page 1: Cover & Clickable Table of Contents
    p = guide.page("Cover and contents")
    guide.heading(p, "LEGO 72037 RC CONVERSION", "V5 MILESTONE 3 · HYBRID", "Assembly instructions")
    hero = painter.picture(kart.flat(0.0, include_mario=True, include_body=True), new=None, view=(1.0, -0.78, 1.05))
    guide.images(p, [(hero, "224 mm wheelbase · dual 3:1 BuWizz drives · positive-mesh 8T:3743 steering · 1,996 pcs")], 96, 248)
    y = guide.box(
        p,
        354,
        "PROVISIONAL WORKBENCH GUIDE (build_ready = false). All 63 steps are CAD-verified at 0 static/dynamic "
        "interferences, 26/26 bearing checks, and 3/3 positive gear meshes. Verify slower motor sockets, hand-spin "
        "freedom, steering centering, and cable slack on the bench before floor driving.",
        warning=True,
    )
    y = guide.paragraph(
        p,
        guide.margin,
        y + 18,
        "Color guide: Teal and cobalt blue highlight the newly added pieces in each step (cobalt blue = 3L pins, "
        "smooth pivot pins, and 3/4 stop pins). Cool grey shows previously assembled structure. Motors, donor wheels, "
        "and intact 72037 exterior shells keep their natural LEGO colors. Part cards show actual CAD colors and BrickLink IDs.",
        guide.inner,
        9.6,
        13.8,
    )
    # Build clickable 2-column TOC with generous top margin below the Color guide paragraph
    counts = Counter(ch for ch, _, _, _ in plan)
    first = 1
    toc_rows = [
        ("Parts prep & sorting", "BOM & workbench trays", 1),
        ("Disassemble stock 72037", "Starting from State Zero", 2),
    ]
    for ch_name in counts:
        last = first + counts[ch_name] - 1
        toc_rows.append((ch_name, f"Steps {first:02d}–{last:02d}", first + 2))
        first = last + 1
    toc_rows.append(("Install Mario & commissioning", "Final checks & service access", len(plan) + 3))
    guide.rule(p, y + 6)
    col_w = (guide.inner - 18) / 2
    row_h = 27.5
    toc_start = y + 24
    for idx, (sec_title, sub_lbl, target_page) in enumerate(toc_rows):
        col, row = idx % 2, idx // 2
        x = guide.margin + col * (col_w + 18)
        yy = toc_start + row * row_h
        guide.text(p, x, yy, sec_title, 9.6, INK, True)
        guide.text(p, x, yy + 11.5, sub_lbl, 8.2, SECONDARY)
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
        112,
        "Sort the 433 additional LEGO pieces using provisional-bom-mechanical.csv (268 hidden structural pieces — any color works), "
        "provisional-bom-cosmetic.csv (165 visible red/white/blue/black pieces — exact color required), and provisional-electronics.csv "
        "(1× BuWizz 3.0 Pro, 2× BuWizz drive motors, 1× LEGO 88013 Powered Up L motor). Keep 2L friction pins (2780), 3L friction pins (6558), "
        "2L smooth pivot pins (3673), and 3/4 frictionless pins (32002) in separate trays.",
        guide.inner,
        10.2,
        15,
    )
    ref_parts = [
        pt for pt in kart.flat(0.0, include_mario=False, include_body=False)
        if pt.part in ("56908.dat", "41897.dat", "e6523148_print.dat", "15038.dat", "44771.dat", "e6523149_print.dat", "2741.dat")
        and pt.p[0] >= 0
    ]
    guide.images(
        p2,
        [(painter.picture(ref_parts, new=None, view=(1.0, -0.9, 1.0)), "Retained donor wheels, printed yellow hubcaps & original 2741 steering wheel")],
        205,
        245,
    )
    y2 = guide.paragraph(
        p2,
        guide.margin,
        472,
        "Orientation convention: Left and right always refer to the seated driver's view. The white FRONT arrow badge in the top-left corner "
        "of every drawing points toward the nose of the kart even when viewing from underneath or behind. Where a step shows Left and Right "
        "panels, build both mirrored sides; part quantities on the cards are always the combined total needed for that step.",
        guide.inner,
        10.2,
        15,
    )
    y2 = guide.paragraph(
        p2,
        guide.margin,
        y2 + 12,
        "Keep the intact original 72037 exterior shells (red hood, blue bumper + white shoulders, left/right side pods, rear engine block, "
        "twin exhausts, seat backrest) and all 795 Mario pieces organized on your bench. If building from loose bricks instead of converting "
        "an assembled 72037, build those shells and Mario from the official LEGO 72037 instructions linked below:",
        guide.inner,
        10.2,
        15,
    )
    guide.linked(p2, STOCK_GUIDE_URL, "Open the official LEGO 72037 building instructions (LEGO.com)", y2 + 10)

    # Page 3: Starting from Assembled Original LEGO 72037 (State Zero)
    p3 = guide.page("Disassemble original LEGO 72037")
    guide.heading(p3, "Conversion from State Zero", "DISASSEMBLY", "Strip an assembled LEGO 72037")
    _, _, _, _, _, _, stock_secs = build_stock_reference()
    s0 = [pt for sec, pl in stock_secs.items() if sec not in ("display-stand", "brick-separator") for pt in pl]
    s1 = [pt for sec, pl in stock_secs.items() if sec not in ("display-stand", "brick-separator", "mario-body", "mario-head", "mario-cap", "wheel-assemblies") for pt in pl]
    s2 = [pt for sec, pl in stock_secs.items() if sec in ("original-structural-chassis", "internal-mounting-structures", "front-axle", "original-steering-mechanism", "rear-axle", "steering-wheel-and-column") for pt in pl]
    guide.images(
        p3,
        [
            (painter.picture(s0, new=None, view=(1.0, -0.78, 1.0)), "1. State Zero: assembled 72037"),
            (painter.picture(s1, new=None, view=(1.0, -0.78, 1.0)), "2. Lift Mario, stand & 4 wheels"),
            (painter.picture(s2, new=None, view=(1.0, -0.78, 1.0)), "3. Exterior off → dismantle core"),
        ],
        104,
        195,
    )
    y3 = 322
    for heading_txt, body_txt in (
        ("Stage 1 — Remove Mario, display stand & 4 wheels intact",
         "Tilt Mario's ball-jointed arms slightly up off the stock steering wheel and lift the intact 795-piece figure off the seat. "
         "Drop the display stand downward and pull all four wheels with their printed yellow hubcaps axially off the stock spindles."),
        ("Stage 2 — Detach exterior bodywork shells intact (outside inward)",
         "Release the stock pins/clips and set aside intact on your bench: twin exhaust barrels (29 pcs), red front hood (103 pcs), "
         "left & right side pods (2 × 99 pcs), unsplit blue bumper + white shoulders (178 pcs), full rear engine housing (106 pcs), "
         "curved black seat backrest (40 pcs), and the 2741 steering wheel."),
        ("Stage 3 — Dismantle the exposed internal stock chassis core",
         "Disassemble the remaining internal stock chassis backbone, unpowered front/rear axles, and stock steering linkage shown in panel 3. "
         "Harvest the donor Technic pins, beams, bricks, and plates into your build trays (1,559 of 1,972 stock pieces are reused)."),
    ):
        guide.text(p3, guide.margin, y3, heading_txt, 10.6, INK, True)
        y3 = guide.paragraph(p3, guide.margin, y3 + 15, body_txt, guide.inner, 9.8, 14.5) + 12
    guide.box(
        p3,
        y3 + 2,
        "If starting from an unopened box instead of an assembled 72037, skip disassembly: build each retained exterior shell "
        "from the official LEGO 72037 instructions when called for in Steps 48–61, and build Mario (steps 419–700) for Final Assembly.",
    )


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
        "Seat the intact 795-piece Mario figure (built via official LEGO 72037 steps 419–700) squarely onto the black 4 × 8 quick-lift "
        "seat bucket you assembled in Steps 47–48 so his base plate locks onto all four corner stud zones and his back rests flush against "
        "the curved black backrest.",
        guide.inner,
        10.4,
        15.5,
    )
    y = guide.paragraph(
        p,
        guide.margin,
        y + 10,
        "To drop the unified Mario + seat bucket into the cockpit without snagging the decorative steering wheel or rear exhausts, hold the "
        "seat bucket tilted slightly forward (~15°), lower Mario's boots beneath the steering wheel rim into the footwell, level the seat pan, "
        "and press firmly straight down onto the four chassis seat pedestals (y = −42 LDU). Reverse this smooth lift-and-tilt motion to remove "
        "the bucket in one piece for USB-C charging.",
        guide.inner,
        10.4,
        15.5,
    )
    guide.linked(p, STOCK_GUIDE_URL, "Open the official LEGO 72037 instructions (Mario steps 419–700)", y + 12)
    guide.box(
        p,
        y + 34,
        "Check Mario's boots against the dashboard and pedals, verify his hands clear the decorative steering wheel, and sweep both front "
        "wheels by hand across the full ±25° operating range (and ±29.1° stops) before powering on.",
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
         "With Mario seated, press the external yellow left-side thumb pad at the cockpit coaming pocket to toggle BuWizz power. "
         "Lift the unified Mario seat bucket as one module to plug in USB-C charging; lift the red front hood vertically to inspect the 88013."),
        ("2. Raised-wheel mechanical & electrical bench check",
         "Raise both rear wheels off the bench. Confirm independent left/right drive direction, smooth 3:1 gearbox mesh without rattle, "
         "and steering calibration starting conservatively at ±15° equivalent before stepping out to ±25.0° (±92.2° motor, red stops at ±103.1°)."),
        ("3. Low-speed floor commissioning",
         "Confirm flush yellow hubcap retention, quick-lift seat pan grip under gentle starts and braking, cable clearance under steering load, "
         "and minimum ground clearance (>= 10.4 mm overall, 11.9 mm body/chassis). Record measured hardware results before marking build_ready = true."),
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
    """Render all 63 incremental steps + opening/closing pages into an A4 PDF and step-index JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = build_plan(kart)
    if wiring is None:
        wiring = compute_wiring(kart, steer_angles=(-25.0, 0.0, 25.0))

    manifest = []
    rolling = []
    with TemporaryDirectory(prefix="72037-v5-m3-pdf-") as tmp:
        painter = InstructionRenderer(kart.lib, Path(tmp))
        guide = KartGuide(painter)
        _write_opening(guide, painter, kart, plan, out_dir)

        for idx, (chapter, op_item, new, previous) in enumerate(plan, 1):
            page = guide.page(f"{idx:02d} {op_item.title}")
            guide.heading(page, chapter, f"STEP {idx:02d} OF {len(plan):02d}", op_item.title)
            images = detail_images(kart, painter, chapter, op_item, new, previous, wiring, rolling)
            cards = part_cards_for_step(op_item, new, painter)
            card_rows = (len(cards) + (1 if len(cards) <= 2 else 2)) // (2 if len(cards) <= 2 else 3) if cards else 0
            # Adapt diagram height cleanly so every page stays generously spaced and never overflows y=798
            single_h = 285 if card_rows >= 3 or op_item.note else 320
            dual_h = 158 if (card_rows >= 3 or (card_rows >= 2 and op_item.note)) else 178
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
        "milestone": "V5 Milestone 3",
        "total_pages": total_pages,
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
