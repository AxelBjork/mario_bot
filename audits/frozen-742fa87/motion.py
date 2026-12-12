"""Reconstruct the linkage and use contact to bound the possible drive transmission."""
from parts import *
from math import degrees,radians,atan2,acos,atan,tan,hypot,sqrt
from scipy.optimize import brentq
from itertools import combinations

gear=pick(steer,10928)
rack=pick(steer,3743)
arm=pick(steer,6536)
plate=pick(steer,3738)
pivots=[p for p in steer if p.part=='32062.dat']
R=10. # pitch-radius hypothesis, checked below against the actual tooth profiles
norm=np.linalg.norm

def first(test,lo,hi):
    assert not test(lo) and test(hi)
    for _ in range(24):
        mid=(lo+hi)*.5
        if test(mid):hi=mid
        else:lo=mid
    return hi

def one(group,part,side):
    p,=[p for p in group if p.part==str(part)+'.dat' and side*p.p[0]>0]
    return p

def linkage(side):
    knuckle=one(steer,'42003',side)
    k=one(steer,3706,side).p
    a=one(steer,32002,side).p
    u=one(steer,32062,side).p
    rod=one(steer,32063,side)
    # Verify both cylindrical endpoints and keyed kingpin from local part frames.
    assert np.allclose((knuckle.p+knuckle.r@[0,-20,0])[[0,2]],k[[0,2]])
    for p in steer:
        if p.part=='32056.dat' and side*p.p[0]>0:
            assert np.allclose((p.p+p.r@[0,0,40])[[0,2]],k[[0,2]])
            assert np.allclose((p.p+p.r@[20,0,0])[[0,2]],a[[0,2]])
    assert np.allclose((rod.p+rod.r@[0,0,50*side])[[0,2]],a[[0,2]])
    assert np.allclose((rod.p-rod.r@[0,0,50*side])[[0,2]],u[[0,2]])
    return tuple(np.array([p[0],0.,p[2]]) for p in (k,a,u))

links={i:linkage(i) for i in [-1,1]}
k,a,u=links[1]
toggle=sqrt((norm(a-k)+norm(a-u))**2-(k[2]-u[2])**2)-abs(k[0]-u[0])

def solve(s,side):
    # Analytic inverse via cosine law, with branch chosen continuously from neutral.
    k,a,u=links[side]
    w=u-s*X-k
    l=norm(a-k)
    alpha=acos((norm(w)**2+l*l-norm(u-a)**2)/(2*l*norm(w)))
    v=rot(Y,-side*degrees(alpha))@w*l/norm(w)
    angle=degrees(atan2(np.cross(a-k,v)[1],(a-k)@v))
    link=k+v-(u-s*X)
    assert abs(norm(link)-norm(a-u))<1e-6
    mu=degrees(acos(np.clip(abs(link@v)/(l*norm(link)),0,1)))
    yaw=degrees(atan2(-side*link[2],side*link[0]))
    return angle,mu,yaw

def state(s):
    l,ml,_=solve(s,-1)
    r,mr,_=solve(s,1)
    eq=degrees(atan(2/(1/tan(radians(l))+1/tan(radians(r))))) if abs(s)>1e-6 else 0
    return l,r,eq,ml,mr

def tooth_limits(deg):
    g=gear.turn(gear.p,Z,deg)
    nominal=R*radians(deg)
    assert not hits(g,rack.move(-nominal*X))
    return [nominal+sign*first(lambda t:hits(g,rack.move(-(nominal+sign*t)*X)),0,3) for sign in (-1,1)]

def stop(side):
    pin=pick(frame,61332,[side*30,-40,370])
    return first(lambda deg:hits(pin,arm.turn(arm.p,Z,side*deg)),90,105)

def front():
    print('KINGPIN / ARM / RACK (XZ)',[p[[0,2]].tolist() for p in links[1]])
    print('toggle LDU',round(toggle,5),'operating s',round(brentq(lambda s:state(s)[2]-25,1,18),4))
    print('stop first surface degrees', [round(stop(i),5) for i in (-1,1)])
    print('deg    s(LDU)   L     R      eq     mu_L   mu_R    flank_min  flank_max')
    for deg in (0,55,92.22,97.40,stop(1),97.75):
        s=radians(deg)*R
        print(*(f'{x:7.3f}' for x in (deg,s,*state(s),*tooth_limits(deg))))
    angles=np.linspace(-97.75,97.75,393)
    band=np.array([tooth_limits(d) for d in angles])
    print('rack free window width LDU min/max',np.round(np.ptp(band,axis=1)[[np.argmin(np.ptp(band,axis=1)),np.argmax(np.ptp(band,axis=1))]],4))
    print('minimum toggle margin including backlash LDU',round(toggle-abs(band).max(),4))
    for side in (-1,1):
        rail=pick(frame,32524,[side*40,-60,530])
        bush=pick(steer,'32123b',[side*60,-43,460])
        high=bush.move(-4*Y)
        for t in (bush,bush.move(-3.99*Y),bush.move(-4.01*Y)):
            print(t,'Y',t.p[1],'plate hit',hits(t,plate))
        s0=first(lambda s:hits(high.move(-side*s*X),rail),0,17)
        print('raised bush vs rail',side,'first s LDU',round(s0,4),'eq deg',round(state(s0)[2],3))
        print('min relief from rail at s=16.10 LDU',round(first(lambda h:not hits(high.move(-side*16.1*X+h*Y),rail),0,2),4))
        # Diagnostic only. Loose 32002 long leg down, collar above plate.
        spare=replace(one(steer,32002,side),p=bush.p+3*Y,r=rot(Z,-90))
        print('spare 32002 bounds',spare.box.round(2).tolist(),'min rail gap',round(min(gap(rail,spare.move(-side*X*t)) for t in np.linspace(0,18,37)),3))
        for t in np.linspace(-18,18,73):
            moving=spare.move(t*X)
            for other in frame:
                if np.all(np.minimum(moving.box[1],other.box[1])-np.maximum(moving.box[0],other.box[0])>0):
                    assert not hits(moving,other), (moving,other)
    for moving in [gear,arm]:
        obstacles=[q for q in kart+stand if not (q.section=='front-steering' and 426<=q.line<=432)
                   and q.box[0,2]<moving.box[1,2] and q.box[1,2]>moving.box[0,2]
                   and np.all(np.maximum(q.box[0]-moving.p,moving.p-q.box[1])<=36)]
        print(moving,'other strikes through 97.6 deg',
              [str(q)for q in obstacles if any(hits(moving.turn(moving.p,Z,d),q)for d in np.linspace(-97.6,97.6,197))])
    # Projection check is separate from the phased flank search.
    print('rack/pinion radial tip overlap mm',round(.4*(gear.box[1,1]-rack.box[0,1]),4))

def rear():
    for name in ['drive-left','drive-right']:
        group=subset(kart,name)
        small=pick(group,10928)
        large=pick(group,'3648b')
        motor=pick(group,'t1190c01')
        print(name,'output centers',[p.tolist() for _,p,r in references(motor.part,{'991.dat'},motor.p,motor.r)])
        print('cd mm',norm(small.p-large.p)*.4)
        angles=np.linspace(0.,45,181)
        pair=[(small.turn(small.p,X,d),large.turn(large.p,X,-d/3)) for d in angles]
        print('pitch sweep hits',sum(hits(a,b) for a,b in pair),'fixed output +7.5deg phase hits',sum(hits(a,b.turn(b.p,X,7.5)) for a,b in pair))
        print('inner/outer rail, T, axle, collar, wheel, adapter abs X extents')
        for p in group:
            if p.part in ('41239.dat','60484.dat','3706.dat','3707.dat','32123b.dat','15038.dat','4032a.dat'):
                print(p,sorted(abs(p.box[:,0]).tolist()))
        # Both wheels on same axis as drive gear. Gap against fixed cage and external body.
        rim=pick(group,15038)
        collar=pick(group,'32123b',[np.sign(rim.p[0])*235,0,-40])
        rub=[]
        for d in range(360):
            c=collar.turn(collar.p,X,-3*d)
            w=rim.turn(rim.p,X,d)
            if hits(c,w):
                rub.append((first(lambda s:not hits(c,w.move(s*np.sign(rim.p[0])*X)),0,1.5),d))
        print('input collar to rim hits of 360 phases',len(rub),'max outward relief LDU, phase',max(rub,default=None))
        wheel=[p for p in group if p.part in ('44771.dat','15038.dat','e6523149_print.dat')]
        nearby=[q for q in kart+stand if q not in group[-13:] and
                np.all(q.box[1]>rim.p-[70,100,100]) and np.all(q.box[0]<rim.p+[70,100,100])]
        for part in wheel:
            close=[q for q in nearby if np.all(np.minimum(part.box[1],q.box[1])-np.maximum(part.box[0],q.box[0])>0)]
            h={str(q) for deg in range(0,360,5) for q in close if hits(part.turn(rim.p,X,deg),q)}
            print(part,'72 spin poses vs fixed cage, kart and stand',sorted(h))

if __name__=='__main__':
    front()
    rear()
