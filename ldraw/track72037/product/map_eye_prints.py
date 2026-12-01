#!/usr/bin/env python3
"""Project official 72037 catalogue eye prints onto the genuine 87079 mould."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

# Visible top-face corners read from the 192 px official element images.
CORNERS = ((1,91),(138,41),(191,81),(50,137))
ELEMENTS = ("6523152","6523153")
CHECKSUMS = {'6523152': '4f6a597134f46f2d76bc42a9bf0cfe26fd40af5cfa5ca7dd59fd2dd5f01dd27d', '6523153': '70f32788d4926f667bd70dce7ee291e19f0ced40c4e751951b3e9b517d95b290'}


def project_print(image, destination, element):
    src = np.asarray(image.convert("RGB"),float)
    width,height = 146,72
    u,v = np.meshgrid(np.linspace(.015,.985,width),np.linspace(.025,.975,height))
    a,b,c,d = np.asarray(CORNERS)
    points = ((1-u)*(1-v))[...,None]*a+(u*(1-v))[...,None]*b+(u*v)[...,None]*c+((1-u)*v)[...,None]*d
    xx,yy = np.rint(points).astype(int).transpose(2,0,1)
    red,green,blue = src[yy,xx].transpose(2,0,1)
    labels = np.zeros_like(red,dtype=int)
    labels[(red<106)&(blue>red+20)&(green>red+12)] = 1
    labels[(labels==1)&(green>98)] = 73
    labels[(red<85)&(green<75)&(blue<100)&(labels==0)] = 512
    labels[(abs(red-blue)<16)&(abs(red-green)<13)&(red>108)] = 15
    # Merge each run of equal print colour. The 0.015 LDU offset is a render
    # representation of the ink. The carrier is unchanged LEGO part 87079.
    def point(col,row):
        return f"{(col/width-.5)*78:.4f} -0.015 {(row/height-.5)*38:.4f}"
    headers = [f"0 Tile 2 x 4 with 72037 Mario Eye Pattern (LEGO element {element})",
               f"0 Name: e{element}.dat","0 Author: Mario Bot project",
               "0 BFC CERTIFY CCW","0 // Ink projected from the official catalogue photograph.",
               "0 // Source artwork LEGO Group. Mechanical carrier LDraw 87079.dat.",
               "1 16 0 0 0 1 0 0 0 1 0 0 0 1 87079.dat"]
    for row,samples in enumerate(labels):
        edges = np.flatnonzero(np.diff(np.r_[0,samples,0])!=0)
        for start,end in zip(edges,edges[1:]):
            color = int(samples[start])
            if not color:
                continue
            if color==512:
                color=0
            corners = [point(start,row),point(start,row+1),point(end,row+1),point(end,row)]
            headers.append(f"4 {color} "+" ".join(corners))
    destination.write_text("\n".join(headers)+"\n",encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images",type=Path)
    parser.add_argument("destination",type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True,exist_ok=True)
    for element in ELEMENTS:
        path = args.images/f"{element}.jpg"
        expected = CHECKSUMS[element]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"{element}: expected pinned official catalogue image")
        with Image.open(path) as image:
            project_print(image,args.destination/f"e{element}.dat",element)


if __name__=="__main__":
    main()
