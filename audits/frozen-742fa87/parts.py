"""Read only the actual type-1 placements. Units throughout are LDU."""
from collections import Counter
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from pathlib import Path
import numpy as np
import fcl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
K = ROOT/'models/kart'
LIB = ROOT/'build/ldraw/library/ldraw'
X,Y,Z = I = np.eye(3)
O = np.zeros(3)

def ref(words):
    v=np.asarray(words[2:14],float)
    return words[14].lower().replace('\\','/'), int(words[1],0), v[:3], v[3:].reshape((3,3))

def read(path):
    files={}
    for n,line in enumerate(path.read_text().splitlines(),1):
        a=line.split()
        if a[:2]==['0','FILE']:
            section=a[2].lower()
            files[section]=[]
        elif a[:1]==['1']:
            files[section].append((n,*ref(a)))
    def visit(s,o,r,c):
        for line,part,col,pos,rot in files[s]:
            p=o+r@pos
            m=r@rot
            color=col if col!=16 else c
            if part in files:
                yield from visit(part,p,m,color)
            else:
                yield Piece(line,s.split('.')[0],part,color,p,m)
    return list(visit(next(iter(files)),O,I,16))

@lru_cache(None)
def path(name):
    for base in (ROOT/'ldraw/cad/parts',ROOT/'ldraw/cad/data/reference/parts',ROOT/'ldraw/cad/data/reference/p',LIB/'parts',LIB/'p'):
        if (base/name).is_file():
            return base/name
    raise FileNotFoundError(name)

@lru_cache(None)
def triangles(name):
    # Double-sided triangle soup. No snap data, back-face culling or stud stripping.
    rows=[]
    for line in path(name).read_text(encoding='utf-8-sig',errors='replace').splitlines():
        a=line.split()
        if a[:1]==['1']:
            sub,_,p,r=ref(a)
            rows.append(triangles(sub)@r.T+p)
        elif a[:1] in (['3'],['4']):
            v=np.array(a[2:],float).reshape(-1,3)
            rows.append(v[[[0,1,2]]] if len(v)==3 else v[[[0,1,2],[0,2,3]]])
    return np.concatenate(rows) if rows else np.empty((0,3,3))

@lru_cache(None)
def shape(name):
    v=triangles(name).reshape(-1,3)
    b=fcl.BVHModel()
    b.beginModel(len(v)//3,len(v))
    b.addSubModel(v,np.arange(len(v)).reshape(-1,3))
    b.endModel()
    return b

def rot(d,degree):
    a=np.deg2rad(degree)
    return np.cos(a)*I+(1-np.cos(a))*np.outer(d,d)+np.sin(a)*np.cross(d,I).T

@dataclass(eq=False)
class Piece:
    line:int
    section:str
    part:str
    color:int
    p:np.ndarray
    r:np.ndarray

    def __str__(self):
        return f'{self.section}:{self.line}/{self.part[:-4]}'
    @property
    def key(self):
        return self.part,self.color,*self.p,*self.r.ravel()
    @property
    def mesh(self):
        return triangles(self.part)@self.r.T+self.p
    @cached_property
    def box(self):
        v=self.mesh.reshape(-1,3)
        return np.array([v.min(0),v.max(0)])
    @cached_property
    def obj(self):
        return fcl.CollisionObject(shape(self.part),fcl.Transform(self.r,self.p))
    def move(self,delta):
        return replace(self,p=self.p+delta)
    def turn(self,center,d,degree):
        m=rot(d,degree)
        return replace(self,r=m@self.r,p=center+m@(self.p-center))

def hits(a,b):
    return bool(fcl.collide(a.obj,b.obj,fcl.CollisionRequest(),fcl.CollisionResult()))

def gap(a,b):
    return fcl.distance(a.obj,b.obj,fcl.DistanceRequest(),fcl.DistanceResult())

def subset(parts,name):
    return [p for p in parts if p.section==name]

def pick(group,part,where=None):
    a,=[v for v in group if v.part==str(part)+'.dat' and (where is None or np.allclose(v.p,where))]
    return a

kart=read(K/'72037-kart.mpd')
stand=read(K/'stand/72037-kart-stand.mpd')
fixture=read(K/'steering-fixture/steering-fixture.mpd')
frame=subset(kart,'front-frame')
steer=subset(kart,'front-steering')
drive=subset(kart,'drive-left')
hub=subset(kart,'hub-and-electronics')

def references(name,targets,point=O,matrix=I):
    for line in path(name).read_text(encoding="utf-8-sig",errors="replace").splitlines():
        a=line.split()
        if a[:1]!=['1']:continue
        sub,_,p,r=ref(a)
        pp=point+matrix@p
        rr=matrix@r
        if sub in targets:yield sub,pp,rr
        else:yield from references(sub,targets,pp,rr)

def labels():
    model=K/'72037-kart-instructions.mpd'
    lines=model.read_text().splitlines()
    return {p.key:lines[p.line-2].removeprefix('0 // ') for p in read(model)}

byline={p.line:p for p in kart}
sline={p.line:p for p in stand}
