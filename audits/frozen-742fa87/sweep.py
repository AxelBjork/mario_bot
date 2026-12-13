"""Sample solved front motion against other assemblies, without the project pose code."""
from motion import *
def sweep():
    fixed=[p for p in kart+stand if p.section!='front-steering' or p.line==426]
    bounds=np.array([p.box for p in fixed])
    def check(p):
        cross=np.minimum(p.box[1],bounds[:,1])-np.maximum(p.box[0],bounds[:,0])
        for i in np.flatnonzero(cross.min(1)>.02):
            q=fixed[i]
            if hits(p,q):yield p.line,q.line
    flags=Counter()
    for s in np.linspace(-17.92,17.92,145):
        rackpieces=[p.move(-s*X) for p in steer if 432<=p.line<=447 and p.line not in [440,441]]
        for q in rackpieces:flags.update(check(q))
        for side in (-1,1):
            k,a,u=links[side]
            angle,mu,yaw=solve(s,side)
            rod=one(steer,32063,side).turn(u,Y,yaw).move(-s*X)
            assert np.allclose(rod.p+rod.r@[0,0,50*side]+25*Y,k+rot(Y,angle)@(a-k))
            flags.update(check(rod))
            group=[p for p in steer if p.line<426 and side*p.p[0]>0]
            rim=one(group,56908,side)
            for p in group:
                for spin in ((0,33,78) if p.part in ('41897.dat','56908.dat','4032a.dat','e6523148_print.dat') else (0,)):
                    q=p.turn(rim.p,X,spin).turn(k,Y,angle)
                    flags.update(check(q))
                    if np.all(np.minimum(q.box[1],rod.box[1])-np.maximum(q.box[0],rod.box[0])>.02) and hits(q,rod):
                        flags[q.line,rod.line]+=1
            for q in rackpieces:
                if np.all(np.minimum(q.box[1],rod.box[1])-np.maximum(q.box[0],rod.box[0])>.02) and hits(q,rod):
                    flags[q.line,rod.line]+=1
    print('145 poses, three rim phases, repeated surface candidates',sorted(flags.items()))
if __name__=='__main__':sweep()
