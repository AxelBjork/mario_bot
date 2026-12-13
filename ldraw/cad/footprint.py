"""Vehicle mesh points and planar convex hulls."""
import numpy as np

def mesh_points(library, parts):
    return np.concatenate([(library.mesh(p.part)[0] @ p.r.T + p.p).reshape(-1, 3) for p in parts])


def projected_hull(points):
    """Convex outline in chassis or world coordinates."""
    points = sorted(set(map(tuple,np.round(points,5))))
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def half(order):
        chain = []
        for point in order:
            while len(chain)>1 and cross(chain[-2],chain[-1],point)<=0:
                chain.pop()
            chain.append(point)
        return chain[:-1]
    return np.array(half(points)+half(reversed(points)))
