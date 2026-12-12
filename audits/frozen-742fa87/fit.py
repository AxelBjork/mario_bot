"""Audit local seating and assembly paths without writing any proposed model."""
from parts import *
from scan import vox,overlap
import tempfile,subprocess
from studs import clashes

tests=[(921,923),(1054,1056),(1108,1113),(1108,1115),(1114,1065),(1116,1066),(1152,1153),(90,114),(435,443),(435,446)]

def pairs():
    n=labels()
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'before.mpd'
        path.write_bytes(subprocess.check_output(['git','show','544ed2d:models/kart/72037-kart.mpd']))
        old=read(path)
    older=set(p.key for p in old)
    for i,j in tests:
        a,b=[(sline if i==90 else byline)[k] for k in (i,j)]
        print(a,b,'same in 544ed2d',a.key in older and b.key in older,'samples',overlap(vox(a),vox(b)))
    print('same rack stack 40 LDU aft in 544ed2d',all(byline[i].move(-40*Z).key in older for i in [435,442,443,444,445,446,447]))
    for group,delta in [(range(923,928),10*X),(range(1056,1061),-10*X),(range(1113,1117),-10*Z),([1153],-10*Z),([114,115],10*X)]:
        src=sline if 114 in group else byline
        box=[src[i].move(delta) for i in group]
        hits=[]
        for a in box:
            for b in kart+stand:
                if b in [src[i] for i in group]:continue
                if np.all(np.minimum(a.box[1],b.box[1])-np.maximum(a.box[0],b.box[0])>.05):
                    v=overlap(vox(a),vox(b))
                    if v:hits.append((a.line,b.line,v))
        print('local check',list(group),delta,'residual external samples',hits)
    # Record how much stock panel geometry is retained.
    src={labels_key:val for labels_key,val in n.items() if val.startswith('Original step')}
    print('original-labelled placements in kart',len(src))
    for section in sorted(set(p.section for p in kart if p.key in src)):
        a=[p for p in subset(kart,section) if p.key in src]
        print(section,len(a))
def insert():
    a=byline
    for i,j,move in [(202,203,-20*Y),(213,214,-20*Y),(334,433,-8*Y),(364,434,-8*Y),(440,444,-10*Y),(441,447,-10*Y)]:
        print('obstruction',i,j,'offset',move,'samples',overlap(vox(a[i]),vox(a[j].move(move))))
    pre=[p for p in kart if p.section in ('drive-left','drive-right','technic-chassis','front-frame','front-steering','steering-wheel-linkage')]
    strikes=set()
    for part in hub[:23]:
        for q in pre:
            delta=np.minimum(part.box[1]+160*Y,q.box[1])-np.maximum(part.box[0],q.box[0])
            if np.any(delta<.05):continue
            for dy in range(161):
                m=part.move(dy*Y)
                if np.all(np.minimum(m.box[1],q.box[1])-np.maximum(m.box[0],q.box[0])>.05) and hits(m,q):
                    strikes.add((part.line,q.line))
                    break
    print('prejoined from below, all surface candidates',sorted(strikes))


def mounting():
    from itertools import combinations
    from studs import section,closest
    a=byline
    print('Mount bore centers from nested definitions')
    for i in [25,79,199,426,394,410]:
        p=a[i]
        for name,c,r in references(p.part,{'connhole.dat','connhol3.dat','bush0.dat','47157.dat'},p.p,p.r):
            if i in (25,79) and abs(c[0])!=120:continue
            if i==426 and c[1] != -40 and name!='47157.dat':continue
            print(i,name,c.round(3))
    pins=[p for p in kart+stand if p.part[:-4] in ('42924','61332','2780','32002','43093','89678','4274','32073','32062','44294','4519','3705','3706','3707','87083','32209')]
    print('pin and axle pairs',len(pins),'fasteners tested')
    for p,q in combinations(pins,2):
        if np.all(np.minimum(p.box[1],q.box[1])-np.maximum(p.box[0],q.box[0])>.05) and hits(p,q):
            print('fastener surface candidate',p,q)
    for i,j,move,axis in [(28,26,10*X,X),(34,32,10*X,X),(327,329,-10*X,X),(328,326,-10*X,X),
                           (341,339,-10*X,X),(204,202,-10*Y,Y),(209,208,-10*X,X)]:
        pin,part=a[i].move(move),a[j]
        collar=pin.p-10*pin.r[:,0] if pin.part=="42924.dat" else pin.p
        coords=part.mesh-collar
        if axis is X:coords=coords[:,:,[1,0,2]]
        radius=closest(section(coords,.02))
        print('collar in throat',i,j,'pin offset',move,'hole apothem',round(radius,3),'samples',overlap(vox(pin),vox(part)))
    for i in [299,302]:
        for side in [-1,1]:
            j=522 if side==-1 else 521
            p=a[i].move(40*side*X)
            print('bumper axle at 40 LDU offset',i,j,'samples',overlap(vox(p),vox(a[j])))
            p=a[i].move(100*side*X)
            print('outer trim in approach at 100 LDU',
                [q.line for q in kart if 468<=q.line<=645 and np.all(np.minimum(p.box[1],q.box[1])-np.maximum(p.box[0],q.box[0])>.05) and overlap(vox(p),vox(q))])
    print('pinion above seat vs tie, samples',overlap(vox(a[428].move(-20*Y)),vox(a[388])))
    print('gear shaft approach candidates')
    shaft=a[427]
    print([q.line for q in frame+steer+subset(kart,'technic-chassis') if q!=shaft and
           np.all(np.minimum(shaft.box[1],q.box[1])-np.maximum(shaft.box[0]-160*Z,q.box[0])>.05)
           and any(hits(shaft.move(-i*Z),q)for i in range(161))])
    for side in (-1,1):
        p=replace(a[409],p=np.array([60.*side,-40.,460.]),r=rot(Z,-90))
        print('trial pin .4 LDU pitch, samples with plate and rod',side,
              [overlap(vox(p,.4),vox(a[j],.4)) for j in [435,440 if side<0 else 441]])
if __name__=='__main__':
    pairs()
    insert()
    mounting()
