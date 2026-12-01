"""Two removable LEGO body treatments on the frozen Milestone C rolling chassis."""
from dataclasses import replace

import numpy as np

from geometry import X, Y, Z, rotation, axes
from model import IntegratedKart
from reference_model import STOCK_BASE_LINE, STOCK_TO_KART, in_rc_frame

MARIO_BASE = "Mario base plate, official step 419"
MARIO_MODULES = ("mario-body","mario-head","mario-cap")
DONOR_HOOD = (*range(1393,1395),1403,1404,1405,*range(1406,1425),
              *range(1426,1433),*range(1434,1471))
STOCK_COLUMN = (*range(1294,1301),1302)


def color_locked(part):
    return not any(word in part.name for word in ("stud pin","backing","anchor pin","hinge pin"))


def figure(kart, stock, ids):
    base = next(p for p in kart.sections.pop("stock-mario-interface")
                if p.name.startswith("Mario bottom plate"))
    kart.sections.pop("mario-lower-body")
    for idx in sorted(ids):
        p = stock[idx]
        placed = in_rc_frame(p,stock[STOCK_BASE_LINE],base.p)
        label = "mario-body"
        if p.p[1]<-372:
            label = "mario-cap" if p.p[1]<-497 and p.color==4 or idx in kart.hat_ids else "mario-head"
        name = MARIO_BASE if idx==STOCK_BASE_LINE else f"Mario stock {idx}"
        kart.sections[label].append(replace(placed,name=name))
        kart.donor_sources[name] = idx
    return base.p


def remove_trial_trim(kart):
    kart.sections["body-panels"] = [p for p in kart.sections["body-panels"]
                                   if p.name.startswith("pod saddle")]
    kart.sections["retained-bodywork"] = [p for p in kart.sections["retained-bodywork"]
                                         if p.name.startswith(("nose stud pin","nose lower donor layer"))]


def sculpt_nose(kart, stock, original):
    add = lambda name,part,pos,color,r=np.eye(3):kart.put("hood",name,part,pos,color,r)
    if original:
        add("Blue wraparound bumper", "3033", (10,-46,550),1)
        anchor = stock[1417]
        transform = rotation(Y,90) @ anchor.r.T
        target = np.array([10,-62,570])
        # Preserve the sculpted stock assembly for the donor-first study.
        for idx in DONOR_HOOD:
            p = stock[idx]
            name = f"Original hood module {idx}"
            kart.sections["hood"].append(replace(p,name=name,p=target+transform@(p.p-anchor.p),r=transform@p.r))
            kart.donor_sources[name]=idx
    else:
        add("Blue wraparound bumper", "3033", (10,-46,550),1)
        add("Red bonnet deck", "3032", (10,-54,530),4)
        add("Red nose tip deck", "3020", (10,-54,590),4)
        for side in (-1,1):
            x = 10+60*side
            add(f"White curved bonnet shoulder {side}", "93273",(10+90*side,-46,530),15)
            add(f"Red bonnet cheek foot {side}","3001",(x,-78,550),4,rotation(Y,90))
            add(f"Curve of red hood {side}","42918",(x,-102,530),4,rotation(Y,180))
        add("Red lift for badge", "3001", (10,-78,590),4)
        add("Upper red badge bed", "3001", (10,-102,590),4)
        add("Donor M nose emblem", "7212p01", (10,-110,590),15,rotation(Y,180))


def pods_and_rear(kart):
    for side in (-1,1):
        label = "left" if side<0 else "right"
        r = rotation(Y,90)
        section = f"{label}-pod"
        add = lambda name,p,at,color,rot=np.eye(3):kart.put(section,f"{label} {name}",p,at,color,rot)
        # From the pinned two-stud saddles, use plates across both
        # longitudinal anchors before adding the curved upper panels.
        add("blue pod undertray","3035",(side*150,-26,310),1,r)
        add("blue sill floor","3035",(side*150,-34,310),1,r)
        add("blue panel bottom stripe","3009",(side*180,-58,310),1,r)
        add("white panel belt line","3009",(side*180,-82,310),15,r)
        add("black pod inner wall","3001",(side*150,-58,270),0,r)
        add("black pod rear wall","3001",(side*150,-58,350),0,r)
        add("red cover subframe","3035",(side*160,-90,310),4,r)
        add("red curved cover","42918",(side*160,-114,350),4)
        add("red trailing edge","11477",(side*190,-90,250),4)
        add("red leading edge","11477",(side*190,-90,370),4,rotation(Y,180))

        sec = "rear-engine"
        orientation = np.eye(3) if side>0 else rotation(Y,180)
        # The motor case occupies the cavities behind neighbouring cage bores.
        # One unobstructed bore per cage supports a removable linked deck.
        kart.put("rear-engine-docks", f"Engine platform integrated pin {label}", "15100",
                 (side*120,-40,80),0,orientation)
        kart.pin("rear-engine-docks",f"Engine platform stud pin {label}",
                 (side*120,-50,80),axes(-Y,X,Z),"89678")
        kart.put(sec,f"{label} exhaust dock deck","3032",(side*130,-58,50),0)
        x=10+100*side
        kart.put(sec,f"Exhaust black outer collar {label}","98100",(x,-90,50),0)
        kart.put(sec,f"Exhaust metallic aft barrel {label}","3941",(x,-114,50),80)
        kart.put(sec,f"Exhaust yellow bezel {label}","4032a",(x,-122,50),14)
        kart.put(sec,f"Exhaust dark outlet {label}","4150",(x,-130,50),0)
    kart.put("rear-engine","Rear black engine deck","3029",(10,-66,50),0)
    for x in (-30,50):
        kart.put("rear-engine",f"Dark curved engine cover {x}","61068",
                 (x,-66,50),0)
    kart.put("rear-engine","Engine rail silver inset","2431",(10,-74,80),80)



def cockpit(kart, stock, datum):
    origin = in_rc_frame(stock[1302],stock[STOCK_BASE_LINE],datum)
    wheel = replace(origin,p=origin.p+39*Z)

    pivot = np.array([10.,-148.,520.])
    # The centre stud jumper offsets the mount by a legal half stud. The
    # round hole in 6541 takes the same 2L pin as the cross-block 6536.
    kart.put("cockpit","Column offset jumper","15573",(30,-62,520),72)
    for y in (-86,-110,-134):
        kart.put("cockpit",f"Column backing {y}","3005",(30,y,520),0)
    kart.put("cockpit","Column perforated anchor","6541",(30,-158,520),0,rotation(Y,90))
    kart.pin("cockpit","Decorative column anchor pin",(20,-148,520),r=np.eye(3))
    displacement = pivot-wheel.p
    advance = np.sqrt(displacement@displacement-20**2)
    angle = np.arctan2(displacement[1],displacement[2])-np.arctan2(20,advance)
    v = np.array([0.,np.sin(angle),np.cos(angle)])
    x_axis= -X
    cross_axis=np.cross(x_axis,v)
    connector=axes(v,cross_axis,x_axis)
    collar = pivot-20*cross_axis
    kart.put("cockpit","Column keyed sleeve","6536",collar,72,connector)
    kart.put("cockpit","One-piece steering wheel axle","3737",wheel.p+91*v,0,connector)
    wheel_matrix=axes(STOCK_TO_KART@X,v,np.cross(STOCK_TO_KART@X,v))
    kart.sections["cockpit"].append(replace(wheel,name="Original decorative steering wheel",r=wheel_matrix))
    kart.donor_sources["Original decorative steering wheel"] = 1302


class ProductKart(IntegratedKart):
    def __init__(self, library, stock, mario, hat_ids, *, variant):
        super().__init__(library)
        self.variant = variant
        self.donor_sources = {}
        self.hat_ids = set(hat_ids)
        datum = figure(self,stock,mario)
        remove_trial_trim(self)
        sculpt_nose(self,stock,variant=="donor")
        pods_and_rear(self)
        cockpit(self,stock,datum)
        steering_fairing(self)
        self.movable_service_parts.update(p.name for section in ("cockpit","rear-engine")
                                         for p in self.sections[section])


def steering_fairing(kart):
    """Two genuine motor-case bores hold the detachable front-facing fascia."""
    section = "motor-fairing"
    for x in (-200,-160):
        kart.pin(section,f"Fairing motor pin {x}",(x,-290,460))
        kart.put(section,f"Fairing top beam {x}","32523",(x,-300,480),4)
        kart.pin(section,f"Fairing stud pin {x}",(x,-310,500),axes(-Y,X,Z),"89678")
    kart.put(section,"Open back fairing cap","3020",(-170,-318,510),4)
    kart.put(section,"Fascia downward bracket","44728",(-170,-326,520),4,rotation(Y,180))
    panel_frame=rotation(X,-90)@rotation(Y,90)
    kart.put(section,"Steering fascia red panel","3035",(-170,-246,542),4,panel_frame)
