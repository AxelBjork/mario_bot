"""Generate product renders and an illustrated prototype construction booklet."""
from dataclasses import replace
from pathlib import Path

import numpy as np

from geometry import X, Y, Z
from product_model import MARIO_MODULES
from product_validate import figure_parts

EXTERIOR = {"hood","left-pod","right-pod","rear-engine","cockpit","motor-fairing","rear-engine-docks","retained-bodywork","body-panels"}
def artwork(kart, original, donor_option, out, steering):
    from PIL import Image, ImageDraw, ImageFont
    from render import Renderer
    from v31 import PrototypeKart

    dest=out/"renders"
    dest.mkdir(exist_ok=True)
    renderer=Renderer(kart.lib,size=(1400,980))
    main=kart.flat()
    views = (
        ("front-three-quarter",(1,-1,1),-Y),("rear-three-quarter",(-1,-1,-1),-Y),
        ("left-profile",-X,-Y),("right-profile",X,-Y),("front",Z,-Y),("rear",-Z,-Y),
        ("top",-Y,Z),("underside",Y,Z),
    )
    for name,camera,up in views:
        renderer.save(main,dest/f"{name}.png",camera,up,f"V4 Track Edition  |  {name.replace('-', ' ')}")
    for idx,tag in enumerate(("left-lock","right-lock")):
        angle=steering["operating_motor_deg"][idx]
        renderer.save(kart.flat(angle),dest/f"{tag}.png",(1,-2,1),-Y,f"Guarded full lock  |  {angle:+.1f} degrees at the motor")
    subset=lambda names:[p for s,parts in kart.sections.items() if s in names for p in parts]
    for name,parts in (
        ("bare-chassis",subset(set(kart.sections)-EXTERIOR-set(MARIO_MODULES))),
        ("without-mario",subset(set(kart.sections)-set(MARIO_MODULES))),
        ("mario",figure_parts(kart)),
        ("hood",subset({"hood","cockpit","retained-bodywork"})),
        ("pods",subset({"left-pod","right-pod"})),
        ("motor-fairing",subset({"motor-fairing"})),
        ("rear-engine",subset({"rear-engine"})),
        ("front-module",subset({"front-frame","front-steering"})),
        ("drivetrain",subset({"drive-left","drive-right"})),
    ):
        renderer.save(parts,dest/f"{name}.png",(1,-1,1),-Y,name.replace("-"," ").capitalize())
    shifts={"drive-left":-175*X,"drive-right":175*X,"front-frame":150*Z,
            "front-steering":170*Z-95*Y,"hub-and-seat":-130*Y}
    mechanics=[replace(p,p=p.p+shifts.get(s,0)) for s,parts in kart.sections.items()
               if s not in EXTERIOR|set(MARIO_MODULES) for p in parts]
    renderer.save(mechanics,dest/"mechanical.png",(1,-1,1),-Y,"Exploded mechanical modules")
    shifts={"hood":150*Z-60*Y,"cockpit":-100*Y+60*Z,
            "left-pod":-210*X-60*Y,"right-pod":210*X-60*Y,
            "rear-engine":-190*Z-80*Y,"motor-fairing":-165*Y-100*X}
    shell=[replace(p,p=p.p+shifts.get(s,0)) for s,parts in kart.sections.items()
           if s not in MARIO_MODULES for p in parts]
    renderer.save(shell,dest/"exploded-exterior.png",(1,-1,1),-Y,"Exploded exterior modules")
    stock_parts=[p for s,parts in original.items() if s not in ("display-stand","separator") for p in parts]
    renderer.save(stock_parts,dest/"stock-72037.png",(-1,-1,-1),-Y,"Original 72037 | Imported and audited pose")
    renderer.save(original["display-stand"],dest/"stock-stand.png",(1,-1,1),-Y,"Original 72037 display stand")
    renderer.save(donor_option.flat(),dest/"donor-hood-alternative.png",(1,-1,1),-Y,"Alternative A | Stock hood packaging trial")
    renderer.save(PrototypeKart(kart.lib).flat(),dest/"v31.png",(1,-1,1),-Y,"Frozen V3.1")
    from model import IntegratedKart
    renderer.save(IntegratedKart(kart.lib).flat(),dest/"v4-c.png",(1,-1,1),-Y,"Frozen V4 Milestone C")

    board=Image.new("RGB",(1620,1120),"#eef2f5")
    draw=ImageDraw.Draw(board)
    font=ImageFont.load_default(size=23)
    for i,(tag,title) in enumerate((
        ("stock-72037","Stock LEGO 72037 reconstruction"),("v31","V3.1 prototype"),
        ("v4-c","V4 Milestone C"),("front-three-quarter","V4 product candidate"),
    )):
        x=(i%2)*800+10
        y=(i//2)*555+5
        with Image.open(dest/f"{tag}.png") as im:
            thumb=im.crop((0,35,im.width,im.height))
            thumb.thumbnail((790,515))
            board.paste(thumb,(x+(790-thumb.width)//2,y+34))
        draw.text((x+15,y+4),title,font=font,fill="#0b2338")
    board.save(dest/"comparison.png",optimize=True)
