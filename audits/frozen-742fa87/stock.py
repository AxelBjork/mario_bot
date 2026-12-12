"""Conservation by actual part, donor element, section and order color. No production import."""
from parts import *
import csv, json, hashlib, re
from xml.etree import ElementTree as ET
import pymupdf

data=ROOT/'ldraw/cad/data'
def rows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def inspect():
    m=json.loads((K/'artifact-manifest.json').read_text())
    for name,base in [('source_files_sha256',ROOT),('artifact_files_sha256',K),('generated_asset_files_sha256',K)]:
        table=m[name]
        diff=[f for f,d in table.items() if (base/f).is_file() and sha(base/f)!=d]
        print(name,len(table),'missing',[f for f in table if not (base/f).is_file()],'mismatches',diff)
    for f in ['72037-kart.mpd','stand/72037-kart-stand.mpd','72037-kart-instructions.mpd','steering-fixture/steering-fixture.mpd']:
        print(f,sha(K/f))
    stepped=read(K/'72037-kart-instructions.mpd')
    assert Counter(p.key for p in stepped)==Counter(p.key for p in kart)
    for f in ['72037-kart-assembly.pdf','stand/72037-kart-stand-assembly.pdf','steering-fixture/steering-fixture-assembly.pdf']:
        if not (K/f).exists():continue
        d=pymupdf.open(K/f)
        print(f,len(d),'pages',sha(K/f))
        if f.startswith('72037'):
            steps=json.loads((K/'construction-steps.json').read_text())['steps']
            print('step titles missing verbatim after whitespace normalization',
                  [x['step'] for x in steps if x['title'].lower().replace(' ','') not in ''.join(d[x['pdf_page']-1].get_text().lower().split())])
    donor=read(K/'stock/stock-72037.mpd')
    for name in ("mario-body","mario-head","mario-cap"):
        for p,q in zip(subset(donor,name),subset(kart,name),strict=True):
            assert (p.part,p.color)==(q.part,q.color) and np.allclose(p.r,q.r) and np.allclose(q.p-p.p,[0,-72.5,20],atol=.001), (p,q)
    print('kart, stepped, fixture, stand, donor',*(len(s) for s in (kart,stepped,fixture,stand,donor)))
    print('fixture outside kart ignoring pin color',sum((Counter((p.part,*p.key[2:])for p in fixture)-Counter((p.part,*p.key[2:])for p in kart)).values()))
    print('fixture outside kart including color',[str(p) for p in fixture if p.key not in {q.key for q in kart}])
    print('Mario placements',sum(p.section.startswith('mario') for p in kart))
    R=rows(K/'donor-allocation-ledger.csv')
    assert Counter((p.section,p.part,p.color)for p in kart)==Counter((r['section'],r['ldraw_part'],int(r['ldraw_color']))for r in R)
    S={r['element_id']:r for r in rows(data/'stock-inventory.csv')}
    available=Counter({k:int(v['qty']) for k,v in S.items()})
    direct=[r for r in R if r['source']=='donor_72037']
    orig={int(r['source_line']) for r in direct}
    assert len(orig)==len(direct)
    assert Counter(r['element_id']for r in direct if r['section'].startswith('mario'))==Counter({r['element_id']:int(r['qty']) for r in rows(data/'stock-mario.csv')})
    matches=json.loads((data/'reference/placement-audit.json').read_text())['matches']
    raw=(data/'reference/72037-dbix.ldr').read_text(encoding='utf-8-sig').splitlines()
    for r in direct:
        i=int(r['source_line'])
        if i==9999: continue # donor nose omitted from DBIX
        a=raw[i-1].split()
        key=re.sub(r'(\d+)[a-z]$',r'\1',a[-1][:-4].removeprefix('bl_'))+'/'+a[1]
        assert r['element_id'] in matches[key],(r,key)
    rep={'32525':'64290','32123b':'42136','40490':'64289','32056':'59605','6536':'40146','32140':'42137','3069b':'3069','4032a':'4032'}
    BL={'3069b':'3069','3070b':'3070','32123b':'4265c','3648b':'3648','42924':'6558','61332':'2780'}
    blcolor={0:'11',1:'7',4:'5',15:'1',71:'86',72:'85'}
    stockcolor={'Black':0,'Bright Blue':1,'Bright Red':4,'White':15,'Medium Stone Grey':71,'Dark Stone Grey':72}
    assert {r['element_id']for r in direct if int(r['source_line'])==9999}=={'6532794'}
    O=ET.parse(ROOT/'docs/ordered-parts.xml').getroot()
    ordered=Counter()
    for item in O:
        assert item.findtext('ITEMTYPE')=='P'
        ordered[item.findtext('ITEMID'),item.findtext('COLOR')]+=int(item.findtext('QTY'))
    print('XML SHA256',sha(ROOT/'docs/ordered-parts.xml'))
    print('XML rows, distinct ID/color pairs, pieces',len(O),len(ordered),sum(ordered.values()))
    exact,flex,donork,e=Counter(),Counter(),Counter(),Counter()
    for r in R:
        k=r['ldraw_part'][:-4]
        if r['source']=='rc_electronics':e[k]+=1
        elif r['source']=='additional_lego':
            t=BL.get(k,k)
            assert t==r['bricklink_id']
            if r['visible_exact_color_required']=='True':
                c=blcolor[int(r['ldraw_color'])]
                assert c==r['bricklink_color_id']
                exact[t,c]+=1
            else:flex[t]+=1
        else:
            eid=r['element_id']
            if r['source']=='donor_72037_repurposed':
                assert rep.get(k,k)==S[eid]['lego_design']
                if r['visible_exact_color_required']=='True':assert S[eid]['lego_color']==r['color_name']
            donork[eid]+=1
    assert e=={'22169':1,'t1116c01':1,'t1190c01':2}
    assert not donork-available
    assert available-donork==Counter({r['element_id']:int(r['unused_qty']) for r in rows(K/'unused-donor-parts.csv')})
    donors,order_s,stand_model=Counter(),Counter(),Counter()
    for r in rows(K/'stand/stand-inventory.csv'):
        k=r['ldraw_part'][:-4]
        qty=int(r['qty'])
        c=stockcolor[r['color']]
        stand_model[k+'.dat',c]+=qty
        if r['source'].startswith('donor'):
            code={'32532':'1680','3069b':'3069'}.get(k,k)
            eid,=[i for i,v in S.items() if v['lego_design']==code and v['lego_color']==r['color']]
            donors[eid]+=qty
        else:order_s[BL.get(k,k),blcolor[c]]+=qty
    assert stand_model==Counter((p.part,p.color)for p in stand)
    assert not (donork+donors)-available
    assert not (order_s+exact)-ordered
    remaining=ordered-(order_s+exact)
    for part,qty in flex.items():
        for key in sorted(remaining):
            if key[0]!=part: continue
            used=min(qty,remaining[key])
            remaining[key]-=used
            qty-=used
        assert qty==0,(part,qty)
    print('donor kart direct, repurposed, stand, spare',len(orig),sum(donork.values())-len(orig),sum(donors.values()),sum((available-donork-donors).values()))
    print('order kart exact, flex, stand, spare',*(sum(c.values())for c in (exact,flex,order_s,remaining)))
    print('electronics',dict(e))
    for code in ('32002','4265c','89678','6558','3705','32056'):
        for (part,col),qty in ordered.items():
            if part==code:print(part,col,'ordered',qty,'left',remaining[part,col])
    sheet=rows(K/'stand/combined-inventory-reconciliation.csv')
    assert ordered=={(r['bricklink_id'],r['bricklink_color_id']):int(r['ordered_available']) for r in sheet}
    assert remaining==Counter({(r['bricklink_id'],r['bricklink_color_id']):int(r['remaining_contingency_spare']) for r in sheet})
    print('all balances agree by ID/color')
if __name__=='__main__': inspect()
