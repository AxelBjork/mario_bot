"""Render the V4 workbench sequence from the released LDraw placement list."""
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

from assembly_pdf import ACCENT, INK, SECONDARY, Guide, NAMES, STOCK_GUIDE
from construction_steps import CHAPTERS, FRONT_UP, ISO, TOP, UP, select
from geometry import Placement, X, Y, Z
from render import Renderer

PDF_NAME = "72037-v4-product-assembly.pdf"
STEP_INDEX = "construction-steps.json"
MARIO_MODULES = ("mario-body", "mario-head", "mario-cap")
MOTOR_MEASUREMENTS = "https://brickexperimentchannel.wordpress.com/2023/11/15/characteristics-of-lego-parts/#buwizz-motor"
RIM_KEYS = {"56908", "41897", "15038", "44771", "35394", "44375b", "7212p01", "2741"}
LEAD_COLORS = ("#9c4019", "#573b98", "#007465")
MARK_BLUE = "#004b78"
ASSEMBLY_NAMES = {
    "15100": "Right-angle connector pin", "18654": "1L round spacer", "22169": "Powered Up L motor",
    "3001": "2 × 4 brick", "3009": "1 × 6 brick", "3020": "2 × 4 plate", "3022": "2 × 2 plate",
    "3024": "1 × 1 plate", "3033": "6 × 10 plate", "3035": "4 × 8 plate", "3737": "10L axle",
    "3795": "2 × 6 plate", "4032a": "2 × 2 round plate", "4150": "2 × 2 round tile",
    "3941": "2 × 2 round brick", "42003": "Axle and pin cross block", "4274": "Half pin with stud",
    "42918": "8 × 2 curved slope", "44728": "Downward bracket", "61068": "Curved engine slope",
    "11477": "2 × 1 curved slope", "15573": "1 × 2 centre-stud jumper", "2431": "1 × 4 tile",
    "2741": "Original steering wheel", "32056": "Thin 3 × 3 keyed elbow", "59605": "Thin 3 × 3 keyed elbow",
    "6536": "Axle and pin sleeve", "6541": "1 × 1 Technic brick", "7212p01": "Original printed M badge",
    "93273": "4 × 1 curved shoulder", "98100": "2 × 2 truncated cone",
}


def construction_plan(kart):
    ordered = [(section, piece) for section, parts in kart.sections.items()
               if section not in MARIO_MODULES for piece in parts]
    accounted = set()
    plan = []
    for chapter, operations in CHAPTERS:
        recent = []
        for step in operations:
            for rule in (*step.take, *step.context):
                if not select(ordered, (rule,)):
                    raise ValueError(f"{step.title}: no such placement {rule}")
            new = select(ordered, step.take)
            names = {p.name for p in new}
            if names & accounted or len(names) != len(new):
                raise ValueError(f"{step.title}: repeated placement {sorted(names & accounted)}")
            extra = select(ordered, step.context)
            if any(p.name not in accounted for p in extra):
                raise ValueError(f"{step.title}: unbuilt context {[p.name for p in extra if p.name not in accounted]}")
            previous = list({p.name:p for p in [*extra, *recent]}.values())
            plan.append((chapter, step, new, previous))
            recent.extend(new)
            accounted.update(names)
    expected = {p.name for _,p in ordered}
    if accounted != expected or len(expected) != len(ordered):
        raise ValueError(f"Unassigned instruction placements: {sorted(expected - accounted)}")
    return plan


class InstructionRenderer(Renderer):
    def __init__(self, library, scratch):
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
                colors[first:end] = (.72, .76, .80)
            elif p.part not in ("t1190c01.dat", "t1116c01.dat", "22169.dat"):
                if p.part in ("42924.dat", "3673.dat"):
                    colors[first:end] = (.13, .32, .76)
                elif p.part.removesuffix(".dat") not in RIM_KEYS:
                    colors[first:end] = (.07, .56, .57)
            first = end
        return faces, colors

    def picture(self, placed, new=None, *, view=ISO, up=UP, annotate=None, icon=False):
        self.active = None if new is None else {p.name for p in new}
        file = self.scratch / "diagram.png"
        self.save(placed, file, view, up, "", annotate=annotate)
        with Image.open(file) as graphic:
            cropped = graphic.crop((0,35,graphic.width,graphic.height))
            if icon:
                cropped.thumbnail((165, 100), Image.Resampling.LANCZOS)
            stream = BytesIO()
            cropped.save(stream, format="JPEG", quality=94 if not icon else 88, subsampling=0)
        return stream.getvalue()

    def icon(self, part):
        key = (part.part,part.color)
        if key not in self.icons:
            self.icons[key] = self.picture([Placement(part.name,part.part,part.color,np.zeros(3))],icon=True)
        return self.icons[key]

    def front_indicator(self, draw, project):
        x,y = project(Z)
        u,v = project(np.zeros(3))
        length = hypot(x-u,y-v)
        if length < 1e-8:
            return
        dx,dy = (x-u)/length,(y-v)/length
        draw.rounded_rectangle((14,49,96,129), radius=9, fill="white", outline="#7d8f9d", width=2)
        x,y = 55,83
        self.arrow(draw,(x-21*dx,y-21*dy),(x+18*dx,y+18*dy))
        draw.text((55,114), "FRONT", font=self.label_font, fill=MARK_BLUE, anchor="mm")

    def arrow(self, draw, start, end, color=MARK_BLUE):
        sx,sy = start
        x,y = end
        d = hypot(x-sx,y-sy)
        if d < 2:
            return
        a,b = (x-sx)/d,(y-sy)/d
        draw.line((sx,sy,x,y),fill=color,width=3)
        draw.polygon(((x,y),(x-10*a+6*b,y-10*b-6*a),(x-10*a-6*b,y-10*b+6*a)), fill=color)

    def markers(self, points=(), paths=(), arrows=(), front=True):
        def annotate(draw, project):
            for route,color in paths:
                xy = [project(p) for p in route]
                draw.line(xy,fill="white",width=11,joint="curve")
                draw.line(xy,fill=color,width=6,joint="curve")
            for start,end in arrows:
                self.arrow(draw,project(start),project(end))
            for point,label,color in points:
                x,y = project(point)
                draw.ellipse((x-13,y-13,x+13,y+13),outline="white",width=6)
                draw.ellipse((x-13,y-13,x+13,y+13),outline=color,width=3)
                if label:
                    draw.text((x+19,y-17),label,fill=color,font=self.label_font,stroke_width=3,stroke_fill="white")
            if front:
                self.front_indicator(draw,project)
        return annotate


def side_of(piece):
    return "left" if piece.p[0] < 0 else "right"


def focused(step, placements, side):
    keys = ("knuckle","spindle","original rim","original tyre","outer thrust collar","hubcap adapter","original yellow hubcap")
    if step.special=="front-stack":
        return [p for p in placements if p.name.startswith(f"{side} ") and any(k in p.name for k in keys)]
    if step.special=="rear-wheel":
        keys = ("rim", "tyre", "outer bearing T", "wheel axle", "wheel outer collar", "wheel cap thrust collar",
                "stock rear hubcap", "rear hubcap adapter")
        return [p for p in placements if any(f"drive-{side} {k}" in p.name for k in keys)]
    return [p for p in placements if side_of(p)==side]


def detail_images(kart, painter, chapter, operation, new, previous, wiring, rolling):
    special = operation.special
    if special in ("wiring", "chassis"):
        if special == "chassis":
            return [(painter.picture(rolling),"Rolling chassis before the seat and exterior")]
        # Seat and bodywork come later. All three overlaid lines are the CAD routing waypoints.
        paths = [(route["waypoints_ldu"], color) for route,color in zip(wiring["routes"], LEAD_COLORS, strict=True)]
        return [(painter.picture(rolling, [], view=TOP, up=FRONT_UP, annotate=painter.markers(paths=paths)),
                 "Top view · orange and purple PF drive leads · green Powered Up lead"),
                (painter.picture(rolling, [], view=(-1,-.38,1), annotate=painter.markers(paths=paths)),
                 "Side view · leave a smooth bend at the steering motor")]
    installed = [*previous,*new]
    paired = chapter.startswith("Rear ") or special in ("front-stack","rear-wheel","exhaust") or (
        chapter=="Side pods, fairing and exhausts" and "pod" in operation.title and "saddles" not in operation.title)
    if paired:
        result = []
        for side, sign in (("left",-1),("right",1)):
            examples = focused(operation,installed,side)
            added = [p for p in focused(operation,new,side)]
            view = (sign*abs(operation.view[0]),*operation.view[1:])
            points = []
            arrows = []
            title = f"{side.capitalize()} side · installed position"
            if special=="motor":
                motor, = added
                point = motor.p + motor.r @ kart.drive_output[0]
                points = [(point,"",MARK_BLUE)]
                view = (sign,-.12,0)
                title = f"{side.capitalize()} motor · use the circled socket"
            elif special=="rear-stack" and any(p.part in ("3706.dat","3708.dat") for p in added):
                shifts = {"3706.dat":58,"3708.dat":85}
                moved = [replace(p,p=p.p+sign*shifts[p.part]*X) for p in added]
                arrows = [(q.p,p.p) for q,p in zip(moved,added,strict=True)]
                examples = [*focused(operation,previous,side),*moved]
                title = f"{side.capitalize()} gearbox · slide both shafts inward"
            elif special in ("front-stack","rear-wheel") and any(
                    "hubcap" in p.name or p.part in ("56908.dat","15038.dat","41897.dat","44771.dat") for p in added):
                def offset(p):
                    if "hubcap" in p.name and "adapter" not in p.name:
                        return 62
                    if "collar" in p.name:
                        return 57
                    return 38
                moved = [replace(p,p=p.p+sign*offset(p)*X) for p in added]
                arrows = [(q.p,p.p) for q,p in zip(moved,added,strict=True) if "tyre" not in p.name]
                examples = [*focused(operation,previous,side),*moved]
                title = f"{side.capitalize()} wheel · slide inward along the shaft"
            elif special=="exhaust":
                points = [(p.p,"",MARK_BLUE) for p in added if p.part=="15100.dat"]
            result.append((painter.picture(examples,added,view=view,annotate=painter.markers(points,arrows=arrows)),title))
        return result
    up = FRONT_UP if operation.view==TOP else UP
    points = []
    for p in new:
        show_hole = special=="rail" and "pin" in p.name
        show_hole |= special=="arms" and p.name.endswith("-85")
        if show_hole:
            points.append((p.p,"",MARK_BLUE))
    render = painter.picture(installed,new,view=operation.view,up=up,annotate=painter.markers(points))
    if operation.spread:
        delta = np.asarray(operation.spread)
        moved = [replace(p,p=p.p+delta) for p in new]
        exploded = painter.picture([*previous,*moved],new,view=operation.view,up=up,
                                  annotate=painter.markers(arrows=[(q.p,p.p) for q,p in zip(moved,new,strict=True)]))
        return [(exploded,"Bring the new parts into place"),(render,"Check the seated positions")]
    return [(render,"Check the seated positions")]


class ProductGuide(Guide):
    def __init__(self, painter):
        super().__init__()
        self.painter = painter

    def heading(self, page, section, label, title):
        self.text(page,self.margin,54,section.upper(),10,ACCENT,True)
        label_width=self.bold.text_length(label,10)
        self.text(page,self.width-self.margin-label_width,54,label,10,SECONDARY,True)
        title_width=self.bold.text_length(title,26)
        size=min(26,26*self.inner/title_width) if title_width else 26
        self.text(page,self.margin,91,title,size,INK,True)

    def part_cards(self, page, entries, y):
        self.text(page,self.margin,y,"Parts to add",11.5,INK,True)
        columns = 3
        gap = 7
        width = (self.inner-(columns-1)*gap)/columns
        for i,(piece,qty,row) in enumerate(entries):
            x = self.margin + (i % columns)*(width+gap)
            top = y+9+(i//columns)*43
            frame = pdf.Rect(x,top,x+width,top+40)
            page.draw_rect(frame,color=(.79,.83,.86),fill=(.96,.97,.98),width=.6)
            page.insert_image(pdf.Rect(x+3,top+3,x+48,top+37),stream=self.painter.icon(piece))
            brick = piece.part.removesuffix(".dat")
            part_id = row["bricklink_part"]
            actual_id = part_id if part_id!=brick and (brick in RIM_KEYS or brick=="32056") else brick
            title = ASSEMBLY_NAMES.get(brick,NAMES.get(brick,brick))
            label=f"{qty}× {title}"
            label_width=self.bold.text_length(label,8.0)
            label_size=min(8.0,max(6.4,8.0*(width-60)/label_width)) if label_width else 8.0
            self.text(page,x+53,top+15,label,label_size,INK,True)
            self.text(page,x+53,top+29,actual_id,8.0,SECONDARY)
        return y+9+((len(entries)+columns-1)//columns)*43

    def linked(self, p, url, title, y):
        self.text(p,self.margin,y,title,10,ACCENT,True)
        p.insert_link({"kind":pdf.LINK_URI,"from":pdf.Rect(self.margin,y-11,
                       self.margin+self.bold.text_length(title,10),y+4),"uri":url})

    def diagrams(self, page, pictures, y):
        if len(pictures)==1:
            return self.images(page,pictures,y,314)
        for picture in pictures:
            y = self.images(page,[picture],y,183)+7
        return y-7

    def write(self, destination):
        for page,link in self.links:
            self.document[page].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({"title":"LEGO 72037 V4 Track Edition assembly instructions",
                                    "subject":"224 mm prototype with dual BuWizz drive and fixed 3:1 reduction",
                                    "author":"Mario Bot project"})
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
        self.document.close()


def parts_card_groups(new, inventory):
    groups = {}
    for part in new:
        row = inventory[part.name]
        key = (part.part,part.color,row["bricklink_part"])
        if key not in groups:
            groups[key] = [part,0,row]
        groups[key][1] += 1
    return list(groups.values())


def opening(guide, painter, kart, cover, plan):
    page = guide.page("Cover and contents")
    guide.heading(page,"LEGO 72037","V4 TRACK EDITION","Assembly instructions")
    image = cover.read_bytes() if cover.is_file() else painter.picture(kart.flat())
    guide.images(page,[(image,"224 mm wheelbase · two BuWizz drive motors · fixed 8T/24T reduction")],110,290)
    y = guide.box(page,410,"Prototype instructions. Check the fit and function by hand before applying power. "
                          "Physical assembly and cable restraint still need verification.",warning=True)
    guide.paragraph(page,guide.margin,y+24,"Teal and blue indicate the new parts. Grey parts were fitted earlier. "
                    "Motors and original wheel parts use their usual colours. Parts cards show the actual CAD colours and part IDs. "
                    "Check the BOM before buying hidden pieces, which may use other colours.",guide.inner,10,15)
    counts = Counter(chapter for chapter,_,_,_ in plan)
    first = 1
    contents = [("Parts preparation","Donor set and electronics",1)]
    for name in counts:
        last = first + counts[name] - 1
        contents.append((name,f"Steps {first:02}–{last:02}",first+1))
        first = last+1
    contents.append(("Mario and final checks","Figure fitting and servicing",len(plan)+2))
    guide.contents(page,543,contents)
    p = guide.page("Parts preparation")
    guide.heading(p,"Before you start","WORKBENCH","Prepare the parts")
    guide.paragraph(p,guide.margin,128,"Sort the additional parts by ID using additional-parts.csv in the review package. "
                    "Keep short 2L friction pins, long 3L friction pins and smooth 2L pivot pins in separate trays. "
                    "Start with two BuWizz drive motors, the BuWizz 3.0 Pro and the 88013 Powered Up L motor.",guide.inner,11,17)
    reference=[p for p in kart.flat() if p.part.removesuffix(".dat") in RIM_KEYS and p.p[0]>0]
    guide.images(p,[(painter.picture(reference),"Donor wheel sets, original hubcaps and original steering wheel")],215,285)
    guide.paragraph(p,guide.margin,536,"Keep the two small front wheels and their yellow caps distinct from the larger rear set. "
                    "Take the printed red M tile from the stock hood and keep the original steering wheel. "
                    "Keep all 795 Mario pieces together. Build Mario later using the linked official instructions.",guide.inner,11,17)
    guide.linked(p,STOCK_GUIDE,"Open the official LEGO 72037 instructions",625)
    guide.paragraph(p,guide.margin,657,"Left and right refer to the seated driver's view. The arrow shows the front even when a drawing looks "
                    "up from below. Both sides are shown where you must build two mirrored copies. Parts quantities are totals for that step.",guide.inner,10,16)


def closing(guide,painter,kart,seat_studs):
    p = guide.page("Install Mario from the donor set")
    guide.heading(p,"Final assembly","DONOR FIGURE","Fit the complete Mario figure")
    facing = (1,-1.7,1)
    guide.images(p,[(painter.picture(kart.flat(),view=facing),"Mario seated on the 4 × 6 deck")],111,291)
    y = guide.paragraph(p,guide.margin,431,"Build Mario with official steps 419–699. Use step 700 for the seated pose. "
                        "Lift away the decorative column if needed. Lower Mario squarely until his original bottom plate grips the deck. "
                        "Reinstall and angle the wheel so it sits between his hands.",guide.inner,11,17)
    guide.linked(p,STOCK_GUIDE,"Open the official 72037 instructions",y+17)
    guide.box(p,y+41,f"The CAD registers {seat_studs} stud positions. Check the actual grip at every corner. Sweep the front wheels slowly. "
                        "Verify that neither shoe, glove nor cable touches the steering, nose or side pods.",warning=True)
    p = guide.page("Service access and first floor test")
    guide.heading(p,"Final checks","COMMISSIONING","Check retention and access")
    full = [p for section,parts in kart.sections.items() if section not in MARIO_MODULES for p in parts]
    service = [p for p in full if p.name not in kart.movable_service_parts]
    y = guide.diagrams(p,[(painter.picture(full,view=TOP,up=FRONT_UP),"Figure removed · seat and exhaust deck installed"),
                          (painter.picture(service,view=TOP,up=FRONT_UP),"Seat plates and exhaust deck lifted · access to the controller")],111)+19
    for text in ("Pull gently on the wheels, caps, detachable panels and seat. Check that the loose cable runs stay off both gearboxes.",
                 "Start with the seat off. Verify button access and check that the USB-C plug seats fully. Refit the seat, wheel and figure before the loaded test.",
                 "Repeat the low-speed drive check with Mario and bodywork fitted. Record steering centering, wheel retention, ground clearance, current and temperature."):
        y = guide.paragraph(p,guide.margin,y,text,guide.inner,10.6,16)+8
    guide.box(p,y+4,"Use the included commissioning record. Keep the kart at low throttle until the bare and loaded checks pass.")


def booklet(kart,out,records,wiring,seat_studs):
    plan = construction_plan(kart)
    manifest = []
    inventory = {r["placement"]:r for r in records}
    rolling = []
    with TemporaryDirectory(prefix="72037-construction-") as temp:
        painter = InstructionRenderer(kart.lib,Path(temp))
        guide = ProductGuide(painter)
        opening(guide,painter,kart,out/"renders/front-three-quarter.png",plan)
        for i,(chapter,op,new,previous) in enumerate(plan,1):
            page = guide.page(f"{i:02} {op.title}")
            guide.heading(page,chapter,f"STEP {i:02} OF {len(plan):02}",op.title)
            images = detail_images(kart,painter,chapter,op,new,previous,wiring,rolling)
            y = guide.diagrams(page,images,107)+20
            y = guide.paragraph(page,guide.margin,y,op.instruction,guide.inner,10.6,15)
            if op.note:
                y = guide.box(page,y,op.note)+23
            if op.special=="motor":
                guide.linked(page,MOTOR_MEASUREMENTS,"Independent BuWizz output measurements",y)
                y += 24
            if new:
                bottom = guide.part_cards(page,parts_card_groups(new,inventory),y+4)
            else:
                bottom = y
            if bottom > 795:
                raise ValueError(f"Instruction page {page.number+1} overflows at {bottom:.0f} pt")
            manifest.append({"step":i,"pdf_page":page.number+1,"chapter":chapter,"title":op.title,
                             "placements":[p.name for p in new]})
            rolling.extend(new)
        closing(guide,painter,kart,seat_studs)
        guide.write(out/PDF_NAME)
    (out/STEP_INDEX).write_text(json.dumps({"manual":PDF_NAME,"steps":manifest,"stock_mario_steps":"419–700",
                                           "stock_mario_placements":sum(len(kart.sections[s]) for s in MARIO_MODULES)},
                                          ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
