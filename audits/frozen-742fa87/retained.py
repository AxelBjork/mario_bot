"""Distinguish inherited internal overlap flags from new interfaces."""
from parts import *
from collections import defaultdict
def check():
    stock=read(K/'stock/stock-72037.mpd')
    originals=defaultdict(list)
    for p in stock:originals[p.part,p.color].append(p)
    @lru_cache(None)
    def candidates(p):
        return [q for q in originals[p.part,p.color] if np.allclose(p.r,q.r,atol=2e-6)]
    def co_moved(a,b):
        return any(np.allclose(p.p-q.p,a.p-b.p,atol=.002,rtol=0) for p in candidates(a) for q in candidates(b) if p!=q)
    items={str(q):q for q in kart+stand}
    saved=(HERE/'screen.txt').read_text().splitlines()
    inherited=0
    other=[]
    for row in saved:
        weight,l,r=row.split()
        a,b=items[l],items[r]
        if a in kart and b in kart and co_moved(a,b):inherited+=1
        elif int(weight)>=40:other.append((int(weight),l,r))
    print('voxel candidates',len(saved),'with donor pair in same relative pose',inherited)
    print('remaining >=40 samples (rank only)')
    for row in sorted(other,reverse=True): print(*row)
    names=labels()
    for sec in ['front-bumper-shoulders','front-hood','left-pod','right-pod','rear-engine','exhaust-assemblies','cockpit']:
        group=[q for q in subset(kart,sec) if names[q.key].startswith('Original step')]
        offsets=Counter(tuple((q.p-p.p).round(2).tolist()) for q in group for p in candidates(q))
        shift=offsets.most_common(1)[0][0]
        print(sec,'dominant donor shift',shift,'matching',sum(any(np.allclose(q.p-p.p,shift,atol=.01)for p in candidates(q))for q in group),'of',len(group))
    for j,k in [(1324,1251),(1344,1257)]:
        a,b=byline[j],byline[k]
        print('exhaust radial offset LDU',j,k,round(float(np.linalg.norm(np.cross(a.p-b.p,b.r[:,0]))),5))
if __name__=='__main__':check()
