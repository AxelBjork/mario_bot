"""Common world grid. Broad screen only, excluding Mario-to-Mario pairs."""
from parts import *
import ctypes as ct
import tempfile,subprocess
from itertools import combinations

with tempfile.TemporaryDirectory() as td:
    so=td+'/grid.so'
    subprocess.run(['g++','-O3','-shared','-fPIC',str(HERE/'grid.cpp'),'-o',so],check=True)
    raster=ct.CDLL(so).grid
    raster.argtypes=[ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p]
    raster.restype=None

def vox(a,pitch=1.):
    v=np.ascontiguousarray(a.mesh/pitch-[.2349,.5113,.3681])
    o=np.floor(v.min((0,1))).astype(int)
    v-=o
    n=(2+v.max((0,1))).astype(np.int32)
    cells=np.zeros(n,dtype='uint8')
    raster(v.ctypes.data,len(v),n.ctypes.data,cells.ctypes.data)
    return o,cells>=2

def overlap(A,B):
    a,v=A
    b,w=B
    l=np.maximum(a,b)
    h=np.minimum(a+v.shape,b+w.shape)
    if np.min(h-l)<=0:return 0
    def cut(o,s):return s[tuple(map(slice,l-o,h-o))]
    return np.count_nonzero(cut(a,v)&cut(b,w))

def scan(seq):
    bounds=np.array([p.box for p in seq])
    cache={}
    for i,a in enumerate(seq):
        ext=np.minimum(bounds[:,1],a.box[1])-np.maximum(bounds[:,0],a.box[0])
        for j in np.flatnonzero(np.min(ext,axis=1)>.01):
            if j<=i:continue
            b=seq[j]
            if a.section.startswith('mario') and b.section.startswith('mario'):continue
            for p in (a,b):
                if p not in cache:cache[p]=vox(p)
            count=overlap(cache[a],cache[b])
            if count:print(count,a,b)
        cache.pop(a,None)
if __name__=='__main__':scan(stand+kart)
