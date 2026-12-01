"""Illustrations and assembly guide for the integrated V4 candidate."""
from dataclasses import replace

import numpy as np

from geometry import I, O, X, Y, Z, Placement


STEPS = [
    ("Assemble both gearboxes", "gears-exploded",
     "Reuse the two mirrored V3.1 cages. Fit each input axle and 8T pinion before closing the bearing cage. "
     "Slide the wheel axle through all three bearings and the 24T gear. Fit the thrust collars and donor wheel stack. "
     "Use the outer slower motor socket shown in the output detail. Spin each output by hand before pinning the cages to the rails."),
    ("Pin the main chassis", "chassis",
     "Connect the two 13L rails to the retained rear cage splices. Install rear cross ties and then the forward "
     "transverse crossmembers. Leave the top open for the controller and front axle. "
     "Use the subassembly LDraw labels to identify pin positions and confirm each friction pin is fully seated."),
    ("Install the front steering assembly", "axle-exploded",
     "Build the wheel ends, tie beam and motor bridge using the standalone steering-module MPD. "
     "The two main rails replace the bench crossbar in the integrated model. Add the outboard round spacers between "
     "the front frame layers, then close the sandwich with the through-pins. Fit each spindle and hubcap before the hood. "
     "Sweep the linkage by hand between its positive stops."),
    ("Pin the controller and lay the leads", "wiring",
     "Install the forward right-angle docks and rear forks from the sides. Lay the two PF leads into their distinct "
     "inboard corridors and bring the steering lead from the left bridge to Powered Up port 0. Verify plug retention, "
     "relaxed bends and sufficient usable length by dry fitting. Restrain slack to fixed members clear of the wheels and gears."),
    ("Dry-fit original Mario", "mario-dry-fit",
     "Build Mario from the official instructions and test the complete figure on the removable 6 x 4 seat deck. "
     "Check full clutch engagement, heel clearance above the steering motor, both gloves beside the hood, and the absence "
     "of cable contact. Lift the figure, seat plates and exhaust wings to charge or reach the power button."),
    ("Fit the exterior and check travel", "exterior-front",
     "Fit the hood above its pinned nose support. Fit both blue and red pod modules to their two saddles each. "
     "Seat the two exhaust wings on the outboard deck studs after checking USB-C access with the wings removed. "
     "Fit the donor yellow hubcaps and repeat the wheel, cable, glove and shoe checks through the entire range."),
    ("Commission at low power", "top",
     "Support the chassis with both rear wheels raised. Confirm opposite motor orientations produce common forward travel. "
     "Run Center Steer at low power, align the front wheels to true neutral and trim each direction independently. "
     "Limit the first tests to about 15 degrees equivalent each way. Follow the checklist before testing the rolling chassis, "
     "then repeat with Mario and the exterior fitted."),
]


def figures(kart, out, routes, transfer):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from render import Renderer
    from v31_instructions import callouts

    r = Renderer(kart.lib)
    dest = out/"renders"
    dest.mkdir(exist_ok=True)
    full = kart.flat()
    for name,camera,up in (("exterior-front",(1,-1,1),-Y),("exterior-rear",(-1,-1,-1),-Y),
                           ("top",-Y,Z),("front",Z,-Y),("side",X,-Y)):
        r.save(full,dest/f"{name}.png",camera,up,"V4 Track Edition | Partial stock Mario CAD")
    offsets = {"drive-left":-168*X,"drive-right":168*X,"front-frame":150*Z,
               "front-steering":150*Z-95*Y,"controller-mount":55*Y,
               "body-panels":-115*Y,"stock-mario-interface":-210*Y,"mario-lower-body":-210*Y,
               "retained-bodywork":240*Z}
    exploded = [replace(p,p=p.p+offsets.get(name,0)) for name,parts in kart.sections.items() for p in parts]
    r.save(exploded,dest/"exploded.png",(1,-1,1),-Y,"Vehicle module positions")
    motor = Placement("BuWizz motor", "t1190c01.dat", 71, O, I)
    slow = kart.drive_output[0]
    fast = next(p for p, _, _ in kart.motor_outputs if p[0] != slow[0])
    r.save([motor],dest/"motor-output.png",Z,-Y,"BuWizz motor | Look at the output side",
           annotate=callouts([(slow,"Use outer output",(.67,.21),"#11645e"),
                             (fast,"Inner output",(.54,.79),"#264668")]))
    mechanics = [p for name in ("technic-chassis","front-frame","drive-left","drive-right")
                 for p in kart.sections[name]]
    r.save(mechanics,dest/"chassis.png",(1,-1,1),-Y,"Pinned chassis and cage attachments")
    gears = [p for p in kart.sections["drive-right"] if p.part!="41897.dat"]
    exploded = []
    for p in gears:
        distance = 155 if "rim" in p.name or "cap" in p.name else (60 if "bearing rail" in p.name else 0)
        exploded.append(replace(p,p=p.p+distance*X))
    r.save(exploded,dest/"gears-exploded.png",(1,-1,-1),-Y,"Rear cage and wheel stack")
    axle = [replace(p,p=p.p+(-90*Y if name=="motor-mount" else 0))
            for name,parts in kart.axle.sections.items() for p in parts]
    r.save(axle,dest/"axle-exploded.png",(1,-1,1),-Y,"Standalone steering module")
    servo = [p for name,parts in kart.sections.items() if name not in ("body-panels","mario-lower-body","stock-mario-interface")
             for p in parts]
    seat = next(p for p in servo if p.name == "removable 6x4 seat deck")
    r.save(servo,dest/"seat-fit.png",(-1,-1,-1),-Y,"Open chassis and removable figure seat",
           annotate=callouts([(seat.p,"Lift this deck",(.65,.20),"#264668")]))
    shoes = [p for p in full if "shoe toe disc" in p.name]
    cuffs = [p for p in full if "glove cuff" in p.name]
    markers = [(shoes[1].p,"Check both shoes",(.60,.59),"#8c3d12"),
               (cuffs[0].p,"Check both gloves",(.54,.19),"#264668"),
               (seat.p,"Check seat clutch",(.08,.26),"#11645e")]
    r.save(full,dest/"mario-dry-fit.png",(1,-2,1),-Y,"Complete figure dry fit | Partial CAD landmarks",
           annotate=callouts(markers))

    fig,ax=plt.subplots(figsize=(8,5),layout="constrained")
    footprint = [p for p in mechanics if p.name.startswith("longitudinal rail")]
    for index,p in enumerate(footprint):
        low,high=kart.lib.bounds(p.part)
        corners=np.array([p.p+p.r@np.array([x,y,z]) for x in (low[0],high[0])
                          for y in (low[1],high[1]) for z in (low[2],high[2])])
        x,z=corners[:,0]*.4,corners[:,2]*.4
        ax.fill([x.min(),x.max(),x.max(),x.min()],[z.min(),z.min(),z.max(),z.max()],color="0.8",
                label="main rail" if index==0 else None)
    for route in routes:
        points = np.asarray(route["waypoints_ldu"])*.4
        ax.plot(points[:,0],points[:,2],".-",label=route["name"])
    ax.set(xlabel="Lateral position (mm)",ylabel="Longitudinal position (mm)",aspect="equal",
           title="Cable corridors in plan view")
    ax.legend(loc="upper right")
    fig.savefig(dest/"wiring.png",dpi=150)
    plt.close(fig)
    fig,axes = plt.subplots(2,2,figsize=(10,7),layout="constrained")
    rows = transfer["points"]
    for ax,key_labels in zip(axes.flat,[
        (("left_deg","Left wheel"),("right_deg","Right wheel"),("equivalent_deg","Equivalent")),
        (("left_error_deg","Left error"),("right_error_deg","Right error")),
        (("wheel_deg_per_motor_deg","Equivalent"),("left_deg_per_motor_deg","Left wheel"),("right_deg_per_motor_deg","Right wheel")),
        (("angular_mechanical_advantage","Equivalent steering"),),
    ]):
        for key,label in key_labels:
            ax.plot([row["motor_deg"] for row in rows],[row[key] for row in rows],label=label)
        for endpoint in transfer["operating_motor_deg"]:
            ax.axvline(endpoint,color="0.55",linestyle=":")
        ax.set_xlabel("Motor angle (degrees)")
        ax.grid(alpha=.22)
        ax.legend()
    for ax,label in zip(axes.flat,("Steering angle (degrees)","Ackermann error (degrees)",
                                  "Gain (degrees / degree)","Ideal angular mechanical advantage")):
        ax.set_ylabel(label)
    fig.savefig(out/"steering-transfer.png",dpi=145)
    plt.close(fig)


def performance_plot(data, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig,axes=plt.subplots(2,3,figsize=(13,7.5),layout="constrained")
    styles = ("-", "--", ":")
    for run,style in zip(data["runs"],styles):
        label=run["name"].replace("_"," ")
        for ax,i,names in ((axes[0,0],0,("t_s","steering_deg")),(axes[0,1],1,("t_s","speed_mps")),
                           (axes[0,2],2,("x","y")),(axes[1,0],3,("x","y")),
                           (axes[1,1],4,("x","y")),(axes[1,2],5,("x","y"))):
            maneuver=run["maneuvers"][i]
            points=maneuver["trace"]
            ax.plot(*([p[name] for p in points] for name in names),style,label=label)
            ax.set_title(maneuver["name"].replace("_"," ").capitalize())
            ax.set_xlabel("Time (s)" if i<2 else "X (m)")
            ax.set_ylabel(("Angle (degrees)" if i==0 else "Speed (m/s)") if i<2 else "Y (m)")
            ax.grid(alpha=.2)
            if i>=2:
                ax.set_aspect("equal",adjustable="datalim")
    axes[0,0].legend()
    fig.savefig(out/"driving-comparison.png",dpi=145)
    plt.close(fig)


def guide(out, transfer):
    from assembly_pdf import Guide

    maker = Guide()
    p=maker.page("V4 assembly and dry fit")
    maker.heading(p,"LEGO 72037","TRACK EDITION / V4","Prototype assembly")
    image=lambda key:(out/"renders"/f"{key}.png").read_bytes()
    maker.images(p,[(image("exterior-front"),"Vehicle with modeled stock Mario lower assemblies")],116,325)
    maker.box(p,459,"Complete the original figure from the LEGO manual and dry-fit it before ordering any remedial "
                     "parts. The illustrated model contains a partial representation of the original figure.",warning=True)
    for index,(title,view,copy) in enumerate(STEPS,1):
        p=maker.page(title)
        maker.heading(p,f"Step {index:02}","224 MM TRACK CHASSIS",title)
        views = [(image(view),title)]
        if index==1:
            views.append((image("motor-output"),"Confirmed LDraw socket position"))
        if index==5:
            views.append((image("seat-fit"),"Seat deck and access"))
        maker.images(p,views,105,300)
        maker.paragraph(p,maker.margin,433,copy,maker.inner,11,17)
        if index==1:
            maker.paragraph(p,maker.margin,580,"On the mounted motors the intended socket is rearward and faces outboard. "
                            "Confirm each motor physically before driving.",maker.inner,10,15)
        if index==7:
            l,r=transfer["commissioning_motor_deg"]
            maker.box(p,585,f"Starting endpoints relative to true neutral are approximately {l:.1f}° and +{r:.1f}° "
                             "at the motor. Confirm both endpoints with angle marks on the wheels.")
    maker.write(out/"72037-v4-assembly.pdf")
