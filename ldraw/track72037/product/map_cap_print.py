"""Reproject the stock M artwork onto the physical 6957 cap carrier."""
import argparse
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"rc72037"))
from geometry import Library


def project(library,target):
    mesh,_ = library.mesh("6957.dat")
    badge,colors = library.mesh("7212p01.dat")
    faces = mesh[:,:, [0,2]]
    va = faces[:,0]
    axis_b,axis_c = faces[:,1]-va, faces[:,2]-va
    determinant = axis_b[:,0]*axis_c[:,1]-axis_b[:,1]*axis_c[:,0]
    usable = abs(determinant)>1e-8
    va,axis_b,axis_c,determinant = (a[usable] for a in (va,axis_b,axis_c,determinant))
    y = mesh[usable,:,1]

    def surface(x,z):
        dx,dz = (np.array((x,z))-va).T
        u = (dx*axis_c[:,1]-dz*axis_c[:,0])/determinant
        v = (axis_b[:,0]*dz-axis_b[:,1]*dx)/determinant
        hits = (u>-1e-6)&(v>-1e-6)&(u+v<1+1e-6)
        heights = y[:,0]+u*(y[:,1]-y[:,0])+v*(y[:,2]-y[:,0])
        return float(heights[hits].min()-.045) if np.any(hits) else None

    text = ["0 Brick Round Dome Half with Mario Cap M Oval (LEGO element 6523150)",
            "0 Name: e6523150.dat","0 Author: Mario Bot project","0 BFC CERTIFY CCW",
            "0 // Native 6957 mould. Stock 7212p01 emblem reprojection for visual review.",
            "0 // The illustrated cap print alignment is provisional.",
            "1 16 0 0 0 1 0 0 0 1 0 0 0 1 6957.dat"]
    # The dome photo has an oval white badge. Only its printed surface is changed.
    for triangle,color in zip(badge,colors):
        if not np.all(abs(triangle[:,1])<.001):
            continue
        if color not in (4,16):
            continue
        if color==16:
            # Include only the white pattern complement on the top face.
            color=15
        for array in subdivide(triangle[:,[0,2]],6):
            output=[]
            for x,z in array:
                x *= .70
                z = -31+z*.37
                h = surface(x,z)
                if h is None:
                    break
                output.extend((x,h,z))
            if len(output)==9:
                text.append(f"3 {color} "+" ".join(f"{i:.4f}" for i in output))
    target.write_text("\n".join(text)+"\n",encoding="utf-8")


def subdivide(p,n):
    a,b,c=p
    row_b,row_c=(b-a)/n,(c-a)/n
    for i in range(n):
        for j in range(n-i):
            x=a+i*row_b+j*row_c
            yield np.array([x,x+row_b,x+row_c])
            if i+j<n-1:
                yield np.array([x+row_b+row_c,x+row_c,x+row_b])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library",type=Path,default=Path("build/ldraw/library/ldraw"))
    parser.add_argument("--output",type=Path,default=HERE/"reference/parts/e6523150.dat")
    args=parser.parse_args()
    project(Library(args.library),args.output)
