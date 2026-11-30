#!/usr/bin/env python3
"""Make a printable A4 assembly preview from the Technic revision placements.

Requires the existing rendering dependencies and PyMuPDF.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
import pymupdf as pdf

from generate import ROOT
from geometry import Library, Placement, X, Y, Z
from render import Renderer
from revision import TechnicKart

REPORTS = ROOT / "models/72037-rc-v2"
STOCK_GUIDE = "https://www.lego.com/en-us/service/building-instructions/72037"
DONOR = {"15038.dat", "44771.dat", "56908.dat", "41897.dat",
         "44375b.dat", "35394.dat"}
NAMES = {
    "10928": "8T spur gear", "15100": "Right-angle friction pin", "18654": "1L round spacer",
    "22169": "Powered Up L motor (88013)", "3005": "1 × 1 brick",
    "3029": "4 × 12 seat plate", "3032": "4 × 6 plate", "32062": "2L axle",
    "32073": "5L axle", "32123b": "Half bush", "32278": "15L liftarm",
    "32316": "5L liftarm", "32449": "Thin 4L liftarm", "32523": "3L liftarm",
    "32525": "11L liftarm", "35394": "Stock front cap", "3648b": "24T spur gear",
    "3673": "2L smooth pin", "3706": "6L axle", "3708": "12L axle",
    "3713": "Full bush", "39793": "3 × 3 perpendicular block", "40490": "9L liftarm",
    "41239": "13L liftarm", "41897": "Stock front tyre", "42003": "Knuckle cross block",
    "42924": "3L friction pin", "43857": "2L liftarm", "44294": "7L axle",
    "44375b": "Stock rear cap", "44771": "Stock rear tyre", "4519": "3L axle",
    "60484": "T-shaped liftarm", "61332": "2L friction pin",
    "6143": "2 × 2 keyed round brick", "6632": "Thin 3L keyed liftarm",
    "69778": "12T spur gear", "69779": "20T spur gear", "87761": "7L steering rack",
    "89678": "Half pin with stud", "t1116c01": "BuWizz 3.0 Pro", "t1190c01": "BuWizz drive motor",
    "15038": "Stock rear rim", "56908": "Stock front rim",
}


@dataclass(frozen=True)
class Step:
    group: str
    title: str
    select: tuple[tuple[str, str], ...]
    context: tuple[tuple[str, str], ...]
    instructions: tuple[str, ...]
    note: str = ""
    view: tuple = (1, -1.05, 1)
    up: tuple = (0, -1, 0)
    detail: str = ""


LEFT = "drive-left"
RIGHT = "drive-right"
C = "technic-chassis"
FRAME = "front-frame"
STEER = "front-steering"
SEAT = "hub-and-seat"


def cases(section, *patterns):
    return tuple((section, pattern) for pattern in patterns)


def rear(*patterns):
    return tuple((side, f"{side} {pattern}") for side in (LEFT, RIGHT) for pattern in patterns)


STEPS = (
    Step("Main frame", "Pin the longitudinal chassis",
         cases(C, "longitudinal rail *", "upper side rail *", "90-degree rear chassis joint *",
               "longitudinal splice pin *", "lower chassis joint pin *", "pinned transverse crossmember *"),
         (),
         ("Lay the two 15L rails parallel with the holes facing up. Place the 9L reinforcements above their rear sections.",
          "Pin the two 11L crossmembers below the main rails. The two 3 × 3 perpendicular blocks sit below the rails between the crossmembers.",
          "Orient the perpendicular holes in the blocks left to right. Leave both outboard holes on each block open for the rear modules."),
         "Keep the four pins that join the rear modules aside for step 06.",
         (1, -1.5, 1)),
    Step("Rear drive", "Make the motor cages",
         rear("motor", "motor rail *", "gearbox cage rail *", "motor pin *",
              "motor cage exit rail", "cage exit pin *"),
         (),
         ("Build a left and right module. Face each motor’s two red outputs outboard and use the rearward socket for the input axle.",
          "Fit an upper and lower 9L rail over the motor mounting faces. The 11L outer rail is on top and the 15L outer rail is below it.",
          "Seat four 3L pins in each motor/rail row. Add the separate 5L exit rail at the forward end of the lower cage with three 2L pins."),
         "Right module shown. Mirror the layout on the left. The parts list is for both modules.",
         (1, -1, 1), detail="right"),
    Step("Rear drive", "Add the gearbox inner webs",
         rear("bearing rail 160", "upper bearing web", "outer bearing inner web pin",
              "rear gearbox cross tie spacer", "box vertical web *", "web pin *"),
         rear("motor", "motor rail *", "gearbox cage rail *", "motor cage exit rail"),
         ("Pin the two 5L vertical webs to the cage rails ahead of the motor output line.",
          "Set the inner 13L bearing rail between the two cage levels. Reserve the aligned 3L cross tie pins for when the middle rail is in place.",
          "Place the 3L rear cross tie spacer and pin the short upper bearing web to the top cage. Keep the outside of the box open."),
         "The 13L bearing rail and rear spacer need to be held in position until step 05.",
         (1, -1.1, -1), detail="right"),
    Step("Rear drive", "Preload the axles and gears",
         rear("input axle", "input thrust inner", "pinion", "wheel axle", "wheel inner collar", "driven gear"),
         rear("bearing rail 160", "motor"),
         ("Choose a matched gear pair for both sides. The 6L input axle carries the smaller gear at the motor output. The 12L wheel axle carries the larger gear two hole pitches farther aft.",
          "Place one half bush on the inboard side of each bearing, then load the gears with the outer rails still off. Keep the long end of the wheel axle outboard.",
          "Turn the axles by hand so the teeth interleave before closing the bearing cage."),
         "The large gear and small gear centres are two Technic hole pitches apart (16 mm).",
         (1, -1.1, -1), detail="gear"),
    Step("Rear drive", "Close the rear bearing boxes",
         rear("bearing rail 200", "outer bearing T", "outer bearing vertical spacer", "outer bearing round pin",
              "outer bearing brace pin", "outer bearing brace lower pin", "gearbox rear cross tie *",
              "gearbox front cross tie *", "input outer collar", "wheel outer collar"),
         rear("bearing rail 160", "gearbox cage rail *", "upper bearing web",
              "box vertical web *", "rear gearbox cross tie spacer", "input axle", "wheel axle",
              "pinion", "driven gear"),
         ("Thread the middle 13L rail over both shafts. Install the two front and two rear blue cross ties through all three layers.",
          "With the stem pointing up, slide the T liftarm over the two shafts. Fasten its centre and upper brace through the upright 2L spacer.",
          "Install the two outer half bushes against the T liftarm. Turn the shafts and confirm the bearings stay seated."),
         "Finish both gearboxes before fitting the rear wheels.", (1, -1.05, -1), detail="right"),
    Step("Main frame", "Join the rear drive modules",
         cases(C, "rear chassis face pin *"),
         cases(C, "*") + rear("motor", "motor rail *", "gearbox cage rail *", "motor cage exit rail",
                               "bearing rail *", "outer bearing T", "wheel axle"),
         ("Set both motors behind the main frame with the longer wheel axles pointing outboard.",
          "Align each 5L exit rail to the outboard faces of its 3 × 3 perpendicular block. Push two 2L friction pins in from each outside face.",
          "Push and pull the two rear modules independently to check the frame joints before any wheels are installed."),
         "The two rear outputs remain mechanically independent.", (1, -1.8, -1)),
    Step("Front frame", "Build the front bearing box",
         cases(FRAME, "lower kingpin crossbeam", "upper kingpin crossbeam", "front lower rail *",
               "front rail extension *", "narrow nose rail *", "narrow nose kingpin splice *",
               "front rail overlay *", "front splice pin *", "front bridge pin *",
               "front extension splice *", "rear motor support side pin *", "kingpin bridge through-pin *",
               "rear steering motor support", "rear motor support lower crossbeam",
               "rear motor support bottom crossbeam", "rear motor support attachment *")
         + cases(STEER, "* steering knuckle", "* short kingpin", "* lower kingpin collar"),
         cases(C, "longitudinal rail *"),
         ("Attach the three-layer motor crossbrace one hole pitch behind the long 15L kingpin beams. Join the front rails to the main frame with the top overlays and lower rails.",
          "Set the cross blocks between the long beams, with the spindle seats facing forward. Send a 5L axle down through each pivot and fit the lower half bush.",
          "Fasten the two narrow nose rails one hole inboard of the chassis extensions. Leave the top of each kingpin free for the steering arms."),
         "The lower and upper kingpin beams are both 15L.", (1, -1.1, 1), detail="front-box"),
    Step("Front steering", "Install the rack, guides and stops",
         cases(FRAME, "rack *", "pinion front brace crossmember", "front brace crossmember pin *")
         + cases(STEER, "rack cross slide"),
         cases(FRAME, "* kingpin crossbeam", "narrow nose rail *", "rear steering motor support"),
         ("Pin down the 11L rack tray, the two 9L guide crossmembers to either side, and the forward 9L shaft-brace crossmember.",
          "Set the 7L rack on the tray with its teeth up. Pin the four round side guides. The two rear right-angle guides point their molded pins inward.",
          "Mount the end-stop blocks at the outer tray holes. Center the rack with the two end holes equidistant from the chassis center."),
         "Leave the motor-side beams off until the next step so the rack can be lowered onto the tray.",
         (0.8, -1.5, 1)),
    Step("Front steering", "Fit the horizontal servo drive",
         cases(FRAME, "steering motor side rail *", "steering motor mount pin *",
               "steering motor rear mount *")
         + cases(STEER, "Powered Up steering motor", "rack drive *", "rack pinion *", "pinion bearing *"),
         cases(FRAME, "rack *", "pinion front brace crossmember", "rear steering motor support")
         + cases(STEER, "rack cross slide"),
         ("Mount the 88013 with its output facing forward. Pin the motor to the two 3L lateral rails and clip the rails to both sets of right-angle connectors.",
          "Pass the 6L shaft through the 12T pinion into the motor output. Add the front bearing on its paired right-angle supports and spacers, then fit the half bush.",
          "Turn the shaft by hand. Keep the assembly unpowered if the rack drags or binds."),
         "Nominal CAD tooth interference remains here. The mesh needs physical verification before calibration.",
         (1, -0.75, 1), detail="mesh"),
    Step("Front steering", "Connect the two steering links",
         cases(STEER, "* upper kingpin collar", "* steering arm *", "* tie *"),
         cases(STEER, "rack cross slide", "* short kingpin", "* steering knuckle", "Powered Up steering motor")
         + cases(FRAME, "upper kingpin crossbeam", "rack end stop block *", "rack tray"),
         ("Fit two thin keyed 3L arms onto each kingpin. Point all four arms forward and retain each pair with its upper half bush.",
          "Use one 5L link per side. Fit the smooth 2L pin at the rack end, through the end hole of the rack and the inner end of the link.",
          "At each outer joint, use a 3L axle with a half bush above the link and another under the two arms. Sweep the linkage by hand from a centered position."),
         "Each rod uses its first and last holes. Both wheels should move together without preloading the links.",
         (1, -1.8, 1)),
    Step("Wheel interfaces", "Fit the front spindles and wheels",
         cases(STEER, "* spindle", "* spindle inner *", "* front rim", "* front tyre",
               "* front cap thrust collar", "* front hubcap adapter", "* stock front hubcap *"),
         cases(STEER, "right steering knuckle", "right short kingpin")
         + cases(FRAME, "* kingpin crossbeam"),
         ("Pass each 7L spindle through its steering knuckle. Fit a half bush on the inboard side and a full bush between the knuckle and rim.",
          "Fit the stock small rim and tyre. Add the outside full bush against the rim shoulder.",
          "Slide the dark 2 × 2 keyed round brick onto the axle and press the stock small cap onto it. Check the wheel turns freely and the collars stay seated."),
         "Repeat for the left wheel. The parts list is for both sides.",
         (1, -0.75, 1), detail="front-wheel"),
    Step("Wheel interfaces", "Fit the rear wheels and caps",
         rear("rim", "tyre", "wheel cap thrust collar", "rear hubcap adapter", "stock rear hubcap *"),
         rear("outer bearing T", "wheel axle", "wheel outer collar", "bearing rail 200"),
         ("Slip the assembled large stock rim and tyre onto the rear axle, up to the inboard half bush fitted in step 05.",
          "Fit the full bush from the outside so it meets the rim shoulder. Slide the larger wheel’s keyed round-brick adapter up to the bush.",
          "Press the stock large dish onto the round brick following the factory cap connection. Repeat on the other side."),
         "Use stock steps 387–389 for rim, tyre and dish identification. The conversion supplies the axle and thrust stack.",
         (1, -0.85, 1), detail="rear-wheel"),
    Step("Electronics", "Fit the hub cradle and skids",
         cases(SEAT, "BuWizz hub", "hub *") + cases("secondary-trim", "*"),
         cases(C, "longitudinal rail *", "pinned transverse crossmember *")
         + cases(FRAME, "lower kingpin crossbeam"),
         ("Fit the 3L X-axis docks to the four hub side holes. Pin each dock’s two right-angle connectors to its corresponding 3L fork beneath it.",
          "Pin the four forks to the rear and front chassis crossmembers. Keep the USB-C socket and button facing up.",
          "Under the lower front kingpin beam, fit the two thin skid liftarms with the four 2L axles. Their keyed holes locate the skids."),
         "The upper drawing shows the hub cradle. The lower drawing looks up at the front skid mounting.",
         (1, -1.7, 1), detail="cradle"),
    Step("Seat and figure", "Attach the removable seat deck",
         cases(SEAT, "seat *", "removable 6x4 seat deck")
         + cases("stock-mario-interface", "*"),
         cases(SEAT, "BuWizz hub", "hub *") + cases(C, "upper side rail *",
                                                   "longitudinal rail *", "pinned transverse crossmember *"),
         ("Push four studded half pins into the top side rails, two per side. Fit two 1 × 1 bricks on top of each stud.",
          "Place the wide 4 × 12 plate across all four stacks. Attach the 4 × 6 seat deck over it, then use the studs on the deck to fit Mario’s original base.",
          "Retain the complete stock figure. Check both feet around the motor and hub before driving. Lift the figure and the seat top plates together to reach the power button and charging socket."),
         "The PDF shows the actual base plate. Refer to LEGO steps 419–700 for the figure.", (1, -1.45, 1)),
)


def donor(part):
    return part.part in DONOR or part.name.startswith("Mario bottom plate")


def selected(kart, rules):
    return [p for section, parts in kart.sections.items() for p in parts
            if any(section == group and fnmatchcase(p.name, pattern) for group, pattern in rules)]


class StepRenderer(Renderer):
    def __init__(self, library):
        super().__init__(library, size=(1120, 660))
        self.added = None

    def scene(self, placements):
        if self.added is None:
            return super().scene(placements)
        faces, colors = [], []
        for part in placements:
            mesh, vertex_colors = self.lib.mesh(part.part)
            faces.append(mesh @ part.r.T + part.p)
            if part.name not in self.added:
                color = (.66, .69, .73)
            elif donor(part):
                color = (.82, .64, .29)
            elif part.part == "42924.dat":
                color = (.11, .26, .79)
            else:
                color = (.06, .48, .75)
            triangles = np.tile(color, (len(mesh), 1))
            if part.part in ("t1190c01.dat", "22169.dat"):
                triangles[vertex_colors == 4] = (.72, .12, .12)
            colors.append(triangles)
        return np.concatenate(faces), np.concatenate(colors)

    def picture(self, placements, added, filename, forward, up):
        self.added = None if added is None else {p.name for p in added}
        self.save(placements, filename, forward, up, "")
        with Image.open(filename) as image:
            cropped = image.crop((0, 35, image.width, image.height))
            stream = BytesIO()
            cropped.save(stream, format="JPEG", quality=94, subsampling=0)
        return stream.getvalue()


def wheel_stack(positions, front):
    entries = (
        (("* spindle inner collar",), -22),
        (("* spindle inner spacer",), 23),
        (("* front rim", "* front tyre"), 48),
        (("* front cap thrust collar",), 80),
        (("* front hubcap adapter",), 113),
        (("* stock front hubcap *",), 150),
    ) if front else (
        (("* rim", "* tyre"), 55),
        (("* wheel cap thrust collar",), 88),
        (("* rear hubcap adapter",), 122),
        (("* stock rear hubcap *",), 165),
    )
    exploded = []
    for p in positions:
        shift = next((dx for patterns, dx in entries if any(fnmatchcase(p.name, t) for t in patterns)), 0)
        exploded.append(replace(p, p=p.p + shift * X))
    return exploded


def views(step, base, alternate, render, folder, index):
    new = selected(base, step.select)
    combined = {p.name: p for p in selected(base, step.context) + new}
    positions = list(combined.values())
    if step.detail in ("right", "rear-wheel", "gear"):
        positions = [p for p in positions if p.name.startswith("drive-right ")]
    if step.detail == "front-wheel":
        positions = [p for p in positions if p.name.startswith("right ")]
    if step.detail in ("rear-wheel", "front-wheel"):
        positions = wheel_stack(positions, step.detail == "front-wheel")
    if step.detail == "cradle":
        skid_parts = {"lower kingpin crossbeam", *(p.name for p in base.sections["secondary-trim"])}
        skids = [p for p in positions if p.name in skid_parts]
        upper = [p for p in positions if p.name not in skid_parts]
        return [
            (render.picture(upper, new, folder / f"{index}a.png", step.view, step.up),
             "Hub, docks and the four chassis forks"),
            (render.picture(skids, new, folder / f"{index}b.png", (1, 1, 1), -Z),
             "Skid liftarms from underneath"),
        ]
    first = render.picture(positions, new, folder / f"{index}a.png", step.view, step.up)
    if step.detail == "gear":
        alt_new = selected(alternate, step.select)
        alt_parts = [p for p in selected(alternate, step.context) + alt_new
                     if p.name.startswith("drive-right ")]
        second = render.picture(alt_parts, alt_new, folder / f"{index}b.png", step.view, step.up)
        return [(first, "8 to 24 teeth  ·  3:1"), (second, "12 to 20 teeth  ·  1.67:1")]
    if step.detail == "mesh":
        detail = [p for p in positions if p.name in ("rack cross slide", "rack drive pinion",
                                                     "rack drive axle", "rack pinion front bearing")]
        second = render.picture(detail, detail, folder / f"{index}b.png", (1, -.6, 1), -Y)
        return [(first, "Motor, shaft and front bearing"), (second, "Rack teeth and pinion")]
    if step.detail.endswith("wheel"):
        caption = "Right side shown  ·  Parts separated along the axle for clarity"
    elif step.detail == "right":
        caption = "Right module shown  ·  Repeat as a mirror on the left"
    else:
        caption = "Blue shows parts added in this step"
    return [(first, caption)]


INK = (.09, .16, .24)
SECONDARY = (.25, .33, .42)
ACCENT = (.06, .37, .59)
LINE = (.85, .89, .93)
PANEL = (.95, .97, .99)
AMBER = (.50, .30, .055)
WARM = (.99, .95, .86)
WHITE = (1, 1, 1)
FONTS = Path("/usr/share/fonts/truetype/dejavu")


class Guide:
    width, height = pdf.paper_size("a4")
    margin = 38
    inner = width - 2 * margin

    def __init__(self):
        self.document = pdf.open()
        self.icons = {}
        self.regular = pdf.Font(fontfile=str(FONTS / "DejaVuSans.ttf"))
        self.bold = pdf.Font(fontfile=str(FONTS / "DejaVuSans-Bold.ttf"))
        self.outline = []
        self.links = []

    def page(self, name):
        p = self.document.new_page(width=self.width, height=self.height)
        p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
        p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
        self.outline.append([1, name, p.number + 1])
        self.rule(p, 802)
        self.text(p, self.margin, 820, "LEGO 72037  /  TECHNIC RC REVISION", 8, SECONDARY, True)
        label = f"{p.number + 1:02d}"
        self.text(p, self.width - self.margin - self.bold.text_length(label, 9), 820,
                  label, 9, SECONDARY, True)
        return p

    def text(self, page, x, y, value, size=11, color=INK, bold=False):
        font = self.bold if bold else self.regular
        if x + font.text_length(value, size) > self.width - self.margin + .1:
            raise ValueError(f"Text exceeds the page margin on page {page.number + 1}: {value!r}")
        page.insert_text((x, y), value, fontsize=size,
                         fontname="guideBold" if bold else "guide", color=color)

    def wrap(self, text, size, width, bold=False):
        font = self.bold if bold else self.regular
        word_lines = []
        current = ""
        for word in text.split():
            sentence = f"{current} {word}" if current else word
            if current and font.text_length(sentence, size) > width:
                word_lines.append(current)
                current = word
            else:
                current = sentence
        if current:
            word_lines.append(current)
        return word_lines

    def paragraph(self, page, x, y, value, width, size=11, leading=15,
                  color=INK, bold=False):
        for line in self.wrap(value, size, width, bold):
            self.text(page, x, y, line, size, color, bold)
            y += leading
        return y

    def rule(self, p, y):
        p.draw_line((self.margin, y), (self.width - self.margin, y), color=LINE, width=.7)

    def heading(self, p, section, label, title):
        self.text(p, self.margin, 54, section.upper(), 10, ACCENT, True)
        length = self.bold.text_length(label, 10)
        self.text(p, self.width - self.margin - length, 54, label, 10, SECONDARY, True)
        self.text(p, self.margin, 91, title, 26, INK, True)

    def box(self, p, top, value, warning=False):
        width = self.inner - 26
        lines = self.wrap(value, 10, width)
        height = 16 + 14 * len(lines)
        p.draw_rect(pdf.Rect(self.margin, top, self.width - self.margin, top + height),
                    color=None, fill=WARM if warning else PANEL)
        self.paragraph(p, self.margin + 12, top + 16, value, width, 10, 14,
                       AMBER if warning else SECONDARY)
        return top + height

    def images(self, p, images, top, height):
        gap = 12
        tile = (self.inner - gap * (len(images) - 1)) / len(images)
        for index, (image, caption) in enumerate(images):
            x = self.margin + index * (tile + gap)
            p.draw_rect(pdf.Rect(x, top, x + tile, top + height), color=LINE, fill=PANEL, width=.6)
            p.insert_image(pdf.Rect(x + 2, top + 2, x + tile - 2, top + height - 19), stream=image)
            self.text(p, x + 8, top + height - 5, caption, 8.6, SECONDARY)
        return top + height

    def contents(self, p, top, rows):
        col_width = (self.inner - 18) / 2
        for index, (section, steps, target) in enumerate(rows):
            col, row = index % 2, index // 2
            x, y = self.margin + col * (col_width + 18), top + row * 30
            self.text(p, x, y, section, 10.2, INK, True)
            self.text(p, x, y + 13, steps, 8.8, SECONDARY)
            self.links.append((p.number,
                               {"kind": pdf.LINK_GOTO,
                                "from": pdf.Rect(x, y - 11, x + col_width, y + 15),
                                "page": target}))

    def cover(self, picture):
        p = self.page("Cover and guide index")
        self.text(p, self.margin, 60, "LEGO 72037  /  MARIO & STANDARD KART", 11, ACCENT, True)
        self.text(p, self.margin, 111, "RC chassis assembly", 36, INK, True)
        self.text(p, self.margin, 137, "Technic revision  ·  8:24 and 12:20 rear gear options",
                  12, SECONDARY)
        p.insert_image(pdf.Rect(self.margin, 158, self.width - self.margin, 455), stream=picture)
        self.box(p, 464, "Engineering assembly preview. Build-ready status is open. The rear "
                 "gearboxes cleared sampled CAD rotation. The steering mesh and Mario foot fit "
                 "still need physical confirmation.", warning=True)
        self.text(p, self.margin, 539, "What this guide covers", 13, INK, True)
        self.paragraph(p, self.margin, 559, "Build the conversion modules with standard LEGO "
                       "Technic parts, two BuWizz drive motors, one BuWizz 3.0 Pro and a Powered Up "
                       "L motor. Reuse the donor tyres, rims, printed hubcaps and the assembled Mario figure.",
                       self.inner, 10.7, 15)
        self.text(p, self.margin, 620, "Blue parts are added in each step. Grey parts show context.",
                  10, ACCENT, True)
        self.text(p, self.margin, 637, "Gold highlights donor parts. Dark blue distinguishes long friction pins.",
                  9.5, SECONDARY)
        self.contents(p, 671, [
            ("Main frame and motor cages", "Steps 01–06", 1),
            ("Front frame and steering", "Steps 07–10", 7),
            ("Original wheels and hubcaps", "Steps 11–12", 11),
            ("Electronics and Mario’s seat", "Steps 13–14", 13),
            ("Bench checks and stock references", "Page 16", 15),
        ])

    def parts(self, p, new, at, gear_alternate):
        by_part = Counter((part.part, donor(part)) for part in new)
        if gear_alternate:
            by_part.pop(("10928.dat", False))
            by_part.pop(("3648b.dat", False))
        line = at
        self.text(p, self.margin, line, "Parts for this step", 11.5, INK, True)
        y = line + 19
        repeat = sorted(by_part.items(), key=lambda row: (row[0][1], row[0][0]))
        if gear_alternate:
            repeat += [(("option8.dat", False), 2), (("option12.dat", False), 2)]
        col_width = (self.inner - 12) / 2
        for index, ((part, stock), qty) in enumerate(repeat):
            col, row = index % 2, index // 2
            x, baseline = self.margin + col * (col_width + 12), y + row * 26
            description = NAMES.get(part[:-4], part[:-4])
            catalog = part[:-4]
            if part == "option8.dat":
                description, catalog = "8T/24T pair", "10928 + 3648b"
            elif part == "option12.dat":
                description, catalog = "12T/20T pair", "69778 + 69779"
            if part == "3032.dat" and stock:
                description = "Original Mario base plate"
            palette = AMBER if stock else ACCENT
            if part in self.icons:
                p.insert_image(pdf.Rect(x, baseline - 11, x + 34, baseline + 9),
                               stream=self.icons[part])
            self.text(p, x + 41, baseline + 2, f"{qty}×", 9.6, palette, True)
            self.text(p, x + 66, baseline + 2, description, 9.1)
            catalog_x = x + col_width - self.regular.text_length(catalog, 8.4)
            if x + 66 + self.regular.text_length(description, 9.1) + 6 > catalog_x:
                raise ValueError(f"Part label and ID overlap for {part}")
            self.text(p, catalog_x, baseline + 2, catalog, 8.4, SECONDARY)
            p.draw_line((x, baseline + 13), (x + col_width, baseline + 13), color=LINE, width=.45)
        return y + ((len(repeat) + 1) // 2) * 26

    def step(self, idx, step, images, new):
        p = self.page(f"{idx:02d} {step.title}")
        self.heading(p, step.group, f"STEP {idx:02d} / {len(STEPS):02d}", step.title)
        height = 253 if len(images) != 1 else 282
        y = self.images(p, images, 106, height) + 22
        for index, instruction in enumerate(step.instructions, start=1):
            self.text(p, self.margin, y, f"{index}.", 11, ACCENT, True)
            y = self.paragraph(p, self.margin + 21, y, instruction, self.inner - 21,
                               size=10.6, leading=15) + 5.5
        if step.note:
            y = self.box(p, y - 5, step.note, warning=step.detail == "mesh") + 19
        self.rule(p, y - 13)
        bottom = self.parts(p, new, y + 3, step.detail == "gear")
        if bottom > 795:
            raise ValueError(f"Page {p.number + 1} has too much content ({bottom:.0f} pt)")

    def completion(self, picture):
        p = self.page("Bench checks and stock references")
        self.heading(p, "Before power", "CHECKLIST", "Check fit, access and movement")
        y = self.images(p, [(picture, "Assembled conversion chassis before installing Mario")],
                        108, 236) + 24
        for title, body in (
            ("Mechanical", "Roll all four wheels by hand. Check the left and right drives separately. "
             "Turn the steering gently in both directions. Check that the rack moves freely to its stops "
             "and that the links, rims and collars remain seated."),
            ("Electronics", "With the seat off, connect one rear motor to each Power Functions port and "
             "the 88013 to a Powered Up port. Route the leads away from the wheels and gears. Lift the "
             "removable seat top to reach USB-C and the power button."),
            ("Mario and calibration", "Fit the stock figure in its seated pose and check foot and hand "
             "clearance. The padded foot envelopes overlap the electronics in CAD. Resolve the steering "
             "mesh and figure fit before low-power calibration with the wheels raised."),
        ):
            self.text(p, self.margin, y, title, 11.5, INK, True)
            y = self.paragraph(p, self.margin, y + 17, body, self.inner, 10.6, 15) + 10
        self.rule(p, y)
        link = "Official LEGO 72037 instructions"
        self.text(p, self.margin, y + 19, link, 10.5, ACCENT, True)
        p.insert_link({"kind": pdf.LINK_URI, "from": pdf.Rect(self.margin, y + 7, self.margin
                      + self.bold.text_length(link, 10.5), y + 22), "uri": STOCK_GUIDE})
        self.paragraph(p, self.margin, y + 38, "Stock steps 387–389 cover rims, tyres and caps. "
                       "Steps 419–700 cover the retained figure. The review package contains full BOMs, "
                       "part aliases and the per-ratio CAD validation reports.", self.inner, 9.8, 14)
        if y + 82 > 795:
            raise ValueError("Completion page has too much content")

    def write(self, destination):
        for page, link in self.links:
            self.document[page].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({"title": "LEGO 72037 RC chassis assembly",
                                    "subject": "Technic conversion assembly preview with two rear reductions",
                                    "author": "Mario Bot project",
                                    "keywords": "72037, LEGO, LDraw, Technic, assembly, BuWizz"})
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)



def part_icons(kart, renderer, folder):
    parts = {p.part: p for p in kart.flat()}
    out = {}
    for part, example in sorted(parts.items()):
        model = Placement(example.name, part, example.color, np.zeros(3))
        raw = renderer.picture([model], [model], folder / "part.png", (1, -.8, 1), -Y)
        with Image.open(BytesIO(raw)) as image:
            image.thumbnail((180, 110), Image.Resampling.LANCZOS)
            stream = BytesIO()
            image.save(stream, format="JPEG", quality=90)
            out[part] = stream.getvalue()
    return out

def verify_coverage(kart):
    actual = Counter(part.name for step in STEPS for part in selected(kart, step.select))
    expected = Counter(p.name for p in kart.flat())
    if actual != expected:
        raise ValueError(f"Missing assembly parts {list((expected - actual).elements())}. "
                         f"Repeated assembly parts {list((actual - expected).elements())}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "build/ldraw/library/ldraw")
    parser.add_argument("--output", type=Path, default=REPORTS / "72037-rc-assembly.pdf")
    args = parser.parse_args()
    library = Library(args.library)
    base, alternate = (TechnicKart(library, ratio) for ratio in ("8-24", "12-20"))
    verify_coverage(base)
    verify_coverage(alternate)
    renderer = StepRenderer(library)
    book = Guide()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        book.icons = part_icons(base, renderer, folder)
        hero = renderer.picture(base.flat(), None, folder / "cover.png", (1, -1.02, 1), -Y)
        book.cover(hero)
        for index, step in enumerate(STEPS, start=1):
            new = selected(base, step.select)
            pictures = views(step, base, alternate, renderer, folder, index)
            book.step(index, step, pictures, new)
        top = renderer.picture(base.flat(), None, folder / "complete.png", -Y, Z)
        book.completion(top)
        book.write(args.output)
    print(f"{args.output} · {len(book.document)} pages")


if __name__ == "__main__":
    main()
