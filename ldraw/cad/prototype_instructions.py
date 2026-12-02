"""Illustrated assembly and dry-fit instructions for the bench prototype."""
from html import escape

from ldraw.cad.prototype_views import ASSEMBLY, render
from ldraw.cad.geometry import I, O, Y, Z, Placement
from ldraw.cad.prototype import MOTOR_MEASUREMENTS

LEGO_MANUAL = "https://www.lego.com/en-us/service/building-instructions/72037"
PDF_NAME = "72037-prototype-assembly.pdf"

STEPS = [
    ASSEMBLY[0],
    ("Identify the slower output on each BuWizz motor", "motor-output",
     "Find the red socket nearest the rounded tip, away from the raised housing and cable exit. "
     "In both mounted motors the output faces outboard and this socket is rearward. Before closing "
     "either cage, mark both sockets and count turns over equal intervals at the same low PWM. "
     "Record the results for each motor. Fit one 8T pinion to each confirmed slower socket."),
    ASSEMBLY[1],
    ASSEMBLY[2],
    ASSEMBLY[3],
    ASSEMBLY[4],
    ("Fit the front wheels and route the leads", "rolling-chassis",
     "Fit both spindles through the knuckles with the inner half bushes and full thrust bushes. Fit "
     "the donor wheels and caps. Plug each rear motor into a separate PF port and the 88013 into the "
     "planned forward Powered Up port. Turn the steering by hand and test the gearboxes manually."),
    ("Fit the controller and removable seat", "hub-and-seat",
     "Fasten the controller with the four 3L docks. Build four seat columns with a 3005 at the bottom "
     "and a donor 6541 above it. Point the four unused side holes fore/aft. Fit the continuous 4 × 12 "
     "cross plate, donor setback plate and 6 × 4 deck. Leave Mario and the nose off for the first "
     "raised-wheel and rolling tests in commissioning.md."),
    ("Seat the complete figure and check both shoes", "mario-fit",
     "After the bare chassis passes, power down. Build the full figure from official LEGO steps 419–700. "
     "Press the original bottom plate onto the 6 × 4 seat deck and check clutch at all four corners. "
     "Settle the legs at their natural seated angle. Move both wheels through the commissioning range "
     "by hand. Verify that both shoe shells clear the 88013, its lead, and the linkage. Check "
     "the gloves against the nose and any trial bodywork with the hands in their natural positions."),
    ("Check plug access, lead bends and retention", "cable-fit",
     "Lift the figure and removable seat plates to insert a USB-C plug and press the power button. "
     "Reassemble and check that neither shoe nor seat pinches a plug or cable. Run the PF leads below "
     "the seat top and route the PU cable outside the left foot zone with a short service loop. "
     "Record bend clearance and usable lead length. On the floor at reduced throttle, use short "
     "straight starts and gentle braking to verify that the figure and deck stay seated."),
    ("Add the donor nose and trial removable trim", "retained-bodywork",
     "Fit the red nose with its original emblem and short blue edges on the three stud pins. "
     "Trial any stock hood extension, blue trim, side pods or exhaust as removable modules, one at "
     "a time. Use remaining donor elements. Check wheel and linkage clearance, lead bends, cooling, "
     "gearbox access and ease of removal before taking another low-power drive."),
]


def callouts(labels, paths=()):
    """Add labels at page-relative positions and anchor their leaders to CAD features."""
    def annotate(draw, project):
        from PIL import ImageFont

        width, height = draw.im.size
        font = ImageFont.load_default(size=25)
        for points, color in paths:
            draw.line([project(p) for p in points], fill=color, width=5, joint="curve")
        for point, label, (lx, ly), color in labels:
            x, y = lx * width, ly * height
            u, v = project(point)
            w = draw.textlength(label, font=font) + 32
            h = 47
            draw.line([(u, v), (x + w / 2, y + h / 2)], fill=color, width=4)
            draw.ellipse((u-9, v-9, u+9, v+9), outline=color, width=4, fill="white")
            draw.rounded_rectangle((x, y, x + w, y + h), radius=9, fill=color)
            draw.text((x+16, y+h/2), label, fill="white", font=font, anchor="lm")
    return annotate


def illustrations(kart, out, stats):
    renderer = render(kart, out, "bench prototype", show_nose_on_rolling_chassis=False)
    folder = out / "renders"
    selected = kart.drive_output[0]
    inner = next(p for p, _, _ in kart.motor_outputs if p[0] != selected[0])
    orange, blue, teal = "#8c3d12", "#264668", "#11645e"
    motor = Placement("BuWizz motor", "t1190c01.dat", 71, O, I)
    renderer.save([motor], folder / "motor-output.png", Z, -Y,
                  "BuWizz motor  |  look straight at the two red output sockets",
                  annotate=callouts([
                      (selected, "Use outer socket (slower)", (.64, .21), teal),
                      (inner, "Inner socket (faster)", (.48, .79), blue),
                  ]))

    parts = {p.name: p for p in kart.flat()}
    renderer.save(kart.flat(), folder / "mario-fit.png", (1, -2, 1), -Y,
                  "Stock Mario dry-fit  |  partial CAD shows the clearance landmarks",
                  annotate=callouts([
                      (parts["removable 6x4 seat deck"].p, "Check seat clutch", (.09, .27), teal),
                      (parts["Mario shoe toe disc 1"].p, "Check both shoes", (.68, .68), orange),
                      (parts["Mario glove cuff -1"].p, "Check both gloves", (.50, .14), blue),
                  ]))

    visible = [p for p in kart.flat() if not p.name.startswith("Mario ")]
    top = {"seat transverse studded plate", "donor seat setback plate", "removable 6x4 seat deck"}
    bare = [p for p in visible if p.name not in top]
    clear = stats["estimated"]["figure_and_cable_clearance"]
    service = {z["name"]: tuple((lo + hi) / 2 for lo, hi in zip(z["min_ldu"], z["max_ldu"]))
               for z in clear["service_access"]}
    paths = [(route["waypoints_ldu"], color)
             for route, color in zip(clear["routing_waypoints"], (orange, orange, teal), strict=True)]
    steering = clear["routing_waypoints"][-1]["waypoints_ldu"]
    renderer.save(bare, folder / "cable-fit.png", -Y, Z,
                  "Seat plates lifted  |  suggested cable paths and charging access",
                  annotate=callouts([
                      (service["USB-C plug insertion and grip"], "USB-C plug", (.65, .25), blue),
                      (service["Power button fingertip"], "Power button", (.06, .37), blue),
                      (steering[4], "PU steering lead", (.66, .52), teal),
                      (paths[1][0][2], "Two separate PF leads", (.65, .78), orange),
                  ], paths))


def construction(out):
    start = """<!doctype html><html lang="en"><meta charset="utf-8"><title>72037 bench prototype assembly</title>
<style>body{font:16px/1.53 system-ui;max-width:57rem;margin:2rem auto;padding:0 1rem;color:#17283d}
section{margin:2rem 0}img{width:100%;display:block}aside{background:#e8f4f3;padding:1rem}
@media print{section{break-inside:avoid}img{max-height:14cm;object-fit:contain}}</style>
<h1>LEGO 72037 bench prototype assembly</h1>
<aside>Build the 3:1 rolling chassis first. Confirm the slower drive sockets, then complete the
<a href="commissioning.md">raised-wheel and slow-floor checks</a> before fitting Mario and bodywork.
Use the <a href="commissioning-record.template.json">commissioning record</a> for measured results.</aside>"""
    sections = []
    for index, (title, image, comment) in enumerate(STEPS, 1):
        links = (f'<p><a href="{MOTOR_MEASUREMENTS}">Independent BuWizz motor measurements</a></p>'
                 if image == "motor-output" else
                 f'<p><a href="{LEGO_MANUAL}">Official LEGO 72037 instructions</a></p>'
                 if image == "mario-fit" else "")
        sections.append(f'<section><h2>{index:02} {escape(title)}</h2><p>{escape(comment)}</p>'
                        f'<img src="renders/{image}.png" alt="{escape(title)}">{links}</section>')
    (out / "construction.html").write_text(start + "\n".join(sections) + "\n", encoding="utf-8")


def pdf_construction(out, stats):
    from ldraw.cad.pdf import ACCENT, INK, Guide
    from pymupdf import Rect

    guide = Guide()
    p = guide.page("bench prototype assembly")
    guide.heading(p, "LEGO 72037", "bench prototype  ·  3:1", "RC prototype assembly")
    guide.images(p, [((out / "renders/rolling-chassis.png").read_bytes(),
                      "Rolling chassis with the original donor wheels")], 116, 324)
    verdict = ("Suitable for prototype construction." if
               stats["statuses"]["suitable_for_physical_prototype_construction"] else
               "Prototype acceptance checks are pending.")
    guide.box(p, 451, f"{verdict} The slower sockets, mechanical play, "
              "cable bends, Mario fit and low-speed behavior require physical confirmation.", warning=True)
    steer = stats["verified_geometry"]["steering"]["command_range_deg"][1]
    clearance = stats["verified_geometry"]["nominal_dimensions"]["ground_clearance_mm"]
    guide.paragraph(p, guide.margin, 526, f"Run the initial checks with both rear wheels raised. "
                    f"Start at approximately ±15° steering. The modeled command range is ±{steer}° "
                    f"and nominal ground clearance is {clearance:.1f} mm.", guide.inner, 11, 16)
    guide.contents(p, 610, [
        ("Pinned chassis and motor outputs", "Steps 01–02", 1),
        ("Rear drive and front box", "Steps 03–05", 3),
        ("Steering, wiring and seat", "Steps 06–08", 6),
        ("Mario dry-fit and trim", "Steps 09–11", 9),
    ])
    for index, (title, diagram, instructions) in enumerate(STEPS, 1):
        p = guide.page(title)
        guide.text(p, guide.margin, 54, f"STEP {index:02} / {len(STEPS):02}", 10, ACCENT, True)
        top = guide.paragraph(p, guide.margin, 90, title, guide.inner, 24, 28, INK, True)
        p.insert_image(Rect(guide.margin, top + 8, guide.width - guide.margin, 460),
                       stream=(out / "renders" / f"{diagram}.png").read_bytes())
        end = guide.paragraph(p, guide.margin, 493, instructions, guide.inner, 12, 19)
        note = {"motor-output": "Measure both sockets on each actual motor and record the "
                                "result before transferring the 8T pinion.",
                "mario-fit": "The figure illustration shows partial reference geometry. Use the complete stock figure.",
                "cable-fit": "The cable lines give a path to try. Check slack and bend clearance on the bench."}
        if diagram in note:
            guide.box(p, end + 10, note[diagram], warning=True)
    guide.write(out / PDF_NAME)
