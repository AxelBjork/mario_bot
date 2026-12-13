"""Planar load patches on stand and nominal connector access."""
from parts import *
from shapely import Polygon,unary_union,Point,LineString
import json

def surface(p,y):
    v=p.mesh
    f=v[np.all(np.isclose(v[:,:,1],y,atol=.00001,rtol=0),1)][:,:,[0,2]]
    return unary_union([Polygon(t) for t in f if Polygon(t).area>1e-6])

def support():
    deck=unary_union([surface(p,50) for p in stand if p.box[0,1]==50])
    feet=unary_union([surface(p,146) for p in stand if p.box[1,1]==146])
    print('feet bounds',feet.bounds)
    patches=[]
    main=[]
    for p in kart:
        if p.part in ('42924.dat','61332.dat','43093.dat','2780.dat','32123b.dat'):continue
        if abs(p.box[1,1]-50)>.001:continue
        patch=surface(p,50).intersection(deck)
        if patch.area>.01:
            print(p,'flat mm²',round(patch.area*.16,2),'XZ',patch.bounds)
            patches.append(patch)
            if p.section=='technic-chassis':main.append(patch)
    support=unary_union(patches).convex_hull
    print('cradle bearing hull bounds',support.bounds)
    cg=json.loads((K/'stand/stand-validation.json').read_text())['digital_stability_estimates']
    for name,q in cg.items():
        z=q['cg_z_ldu']
        for label,poly in [('kart on cradle',support),('without hub mount contacts',unary_union(main).convex_hull),('table',feet.convex_hull)]:
            center=Point(0,z)
            assert poly.contains(center)
            rear=poly.intersection(LineString([(0,0),(0,z)])).bounds[1]
            print(name,label,'rear centerline and nearest edge mm',round(.4*(z-rear),2),round(.4*poly.boundary.distance(center),2))
    for p in kart:
        if p.part in ('41897.dat','44771.dat'):
            print(p,'table gap mm',round((146-p.box[1,1])*.4,2))
        if p.part in ('t1116c01.dat','t1190c01.dat','22169.dat'):
            d,which=min((gap(p,q),q.line)for q in stand)
            print(p,'nearest stand gap mm',round(d*.4,3),'stand line',which)
def segment_dist(x,pts):
    v=np.diff(pts,axis=0)
    w=x-pts[:-1]
    t=np.clip((v*w).sum(1)/np.maximum((v*v).sum(1),1e-12),0,1)
    return min(np.linalg.norm(w-v*t[:,None],axis=1))

def access():
    h=hub[0]
    routes=json.loads((K/'wiring.json').read_text())['routes']
    plugs=[]
    for i,(_,p,r) in enumerate(references(h.part,{'s/t1001s01.dat'},h.p,h.r)):
        plug=Piece(-1,'plug','58124c01.dat',0,p-16*Y,r)
        plugs.append(plug)
        _,boot,_=next(references(plug.part,{'s/58124s03.dat'},plug.p,r))
        print('PF',i,'bounds',plug.box.round(2).tolist(),'boot',boot,'route end',routes[i]['waypoints_ldu'][-1])
    _,p,r=list(references(h.part,{'t1117.dat'},h.p,h.r))[3]
    _,_,t=next(references('22169c01.dat',{'23816a.dat'}))
    q=Piece(-1,'plug','23816a.dat',0,p,r@rot(X,-90)@t)
    plugs.append(q.move((p[1]-q.box[1,1])*Y))
    for i,plug in enumerate(plugs):
        print('plug',i,plug.box.round(2).tolist())
        for height in (0,60):
            contacts=[]
            for part in kart:
                if part==h or np.min(np.minimum(part.box[1],plug.box[1])-np.maximum(part.box[0],plug.box[0]-height*Y))<.01:continue
                if any(hits(plug.move(-t*Y),part) for t in range(height+1)):contacts.append(part.line)
            print('lift',height,'contacts',contacts)
    for route in routes:
        pts=np.array(route['waypoints_ldu'])
        print(route['name'],'length mm',round(sum(np.linalg.norm(np.diff(pts,axis=0),axis=1))*.4,2),
              'distance to 6536 origins mm',[round(float(segment_dist(q.p,pts)*.4),2)for q in hub if q.part=='6536.dat'])
    print('hood bar direction outward',byline[615].r[:,2])
    print('rigid vertical 10 LDU lift vs bars',[hits(byline[i].move(-10*Y),byline[j])for i,j in [(767,616),(768,615),(788,615)]])
    print('actuator tip bounds',byline[236].box.tolist())
    print('USB-C 42 x 90 x 38 LDU box, candidate parts by AABB',
          [p.line for p in kart if p!=h and np.all(np.minimum(p.box[1],[31,-22,279])-np.maximum(p.box[0],[-11,-112,241])>.01)])
if __name__=='__main__':support();access()
