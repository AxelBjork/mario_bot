"""Call the repository validators on small in-memory negative controls. No file writes."""
from parts import *
from ldraw.cad.model import Kart
from ldraw.cad.geometry import Placement
from ldraw.cad.penetration import run_penetration_audit, check_containment
from ldraw.cad.connectivity import run_connectivity_audit
from ldraw.cad.audit import _pinion_rack_mesh_check
from ldraw.cad.validation import _shaft_coaxiality_and_engagement
from types import SimpleNamespace
import trimesh

def control():
    k=Kart()
    exported=Counter(tuple(t.split()[1:]) for t in (K/'72037-kart.mpd').read_text().splitlines() if t.startswith('1 ') and t.endswith('.dat'))
    assert exported==Counter(tuple(p.line().split()[1:]) for p in k.flat(0.0))
    print('regenerated neutral placements matching MPD',sum(exported.values()))
    def convert(i,p):return Placement("item"+str(i),p.part,p.color,p.p,p.r)
    def pair(label,*seq):
        ps=[convert(i,p) for i,p in enumerate(seq)]
        pen=run_penetration_audit(k,None,quiet=True,placements_override=ps)
        conn=run_connectivity_audit(k,None,quiet=True,placements_override=ps)
        print(label,'interferences',len(pen['interferences_all']),'snap components',conn['verified_snap_graph']['component_count'],'defects',conn['defects_by_assembly'])
    a=byline
    pair('stand aligned',sline[90],sline[114].move(10*X))
    pair('stand as exported',sline[90],sline[114])
    for i,j in [(921,923),(1108,1113),(1114,1065),(1152,1153),(435,443),(157,158),(426,328)]:
        pair(f'current {i}/{j}',a[i],a[j])
    pair('double pin same bore',a[157],a[158],a[158])
    pair('two round pins one hole',a[326],a[328],a[328].move(-20*X))
    pair('pivot displaced into guide',a[310],a[442].move(-20*Z))
    pair('detached bearing',a[323].move(8*Y),a[386])
    pair('duplicate round pins',a[328],a[328])
    pair('round in keyed',a[157],replace(a[158],part='61332.dat'))
    pair('motor wrong height',a[426],a[328].move(-20*Y))
    pair('hub lowering',a[202],a[203].move(-20*Y))
    box=trimesh.creation.box(extents=[6,6,6]).triangles.copy()
    def bounds(m):return m,m.min((0,1)),m.max((0,1))
    print('fully contained boxes',check_containment(*bounds(box*4),*bounds(box)))
    for p in (a[432],a[432].move(10*Y),a[432].turn(a[432].p,X,180),a[432].turn(a[432].p,X,180).move(-8*Y)):
        g=_pinion_rack_mesh_check(k.lib,'test',convert(0,a[428]),convert(1,p),X,Z)
        print('rack',p.p,'y orientation',p.r[1,1],'projection mm',g['radial_tooth_overlap_mm'],'pass',g['pass'],'surface hit',hits(a[428],p))
    for delta in [O,100*Z,X]:
        model=SimpleNamespace(kin=k.kin,flat=lambda d:[replace(p,p=p.p+delta) if p.name=='steering primary shaft' else p for p in k.flat(d)])
        q=_shaft_coaxiality_and_engagement(model)
        print('shaft shifted LDU',delta,q['all_coaxial_and_seated'])
if __name__=='__main__':control()
