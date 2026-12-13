"""Look for hard walls within actual stud cylinders, including studs hidden by the standard audit."""
from parts import *

@lru_cache(None)
def studs(name):
    return list(references(name,{'stud.dat','stud2.dat','stud2a.dat','stud2b.dat','stud6.dat'}))

def section(v,y):
    # Intersect local triangles with a plane. Compute all crossed edges.
    enter=v[:,:,1]<y
    m=v[(enter.any(1))&(~enter.all(1))]
    a=m.reshape(-1,3)
    b=m[:,[1,2,0]].reshape(-1,3)
    use=(a[:,1]<y)!=(b[:,1]<y)
    a,b=a[use],b[use]
    return (a+(b-a)*((y-a[:,1])/(b[:,1]-a[:,1]))[:,None])[:,[0,2]].reshape(-1,2,2)

def closest(segments):
    if not len(segments):return np.inf
    a,b=segments[:,0],segments[:,1]
    d=b-a
    t=np.clip(-(a*d).sum(1)/np.maximum(1e-14,(d*d).sum(1)),0,1)
    return np.linalg.norm(a+d*t[:,None],axis=1).min()

def clashes(seq,omit=lambda a,b:False):
    boxes=np.array([p.box for p in seq])
    for a in seq:
        for name,c,r in studs(a.part):
            p=a.p+a.r@c
            m=a.r@r
            center=p-m[:,1]*2
            for i in np.flatnonzero(np.all((boxes[:,0]<center+6.5)&(boxes[:,1]>center-6.5),axis=1)):
                b=seq[i]
                if a==b or omit(a,b):continue
                q=(b.mesh-p)@m
                seg=section(q,-1.814)
                distance=closest(seg)
                if distance<5.55:
                    yield a,b,name,p,distance

if __name__=='__main__':
    def omit(a,b):return a.section.startswith("mario") and b.section.startswith("mario")
    for a,b,n,p,d in clashes(stand+kart,omit):
        print(a,b,n,p.round(2),round(d,3))
