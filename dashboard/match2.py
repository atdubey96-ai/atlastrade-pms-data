import csv, json, re, sys, difflib, bisect, os
mc=list(csv.DictReader(open(sys.argv[1])))
cz=json.load(open(sys.argv[2]))['stocks']
eod=set(f[:-4] for f in os.listdir(sys.argv[3]))  # checked-out daily files may be partial; use list file instead
eod=set(l.strip()[6:-4] for l in open(sys.argv[4]))
STOP=r'\b(limited|ltd|the|of|india|indian|co|company|corporation|corp|and|inds?|industries|enterprises?|services?|technologies|technology|solutions?)\b'
def norm(s):
    s=(s or '').lower().replace('&',' and ')
    s=re.sub(STOP,' ',s); return re.sub(r'[^a-z0-9]','',s)
def raw(s): return re.sub(r'[^a-z0-9]','',(s or '').lower().replace('&','and'))
ALIAS={'Kotak Mahindra':'KOTAKBANK','FSN E-Co Nykaa':'NYKAA','Nippon':'NAM-INDIA','General Insuran':'GICRE','Billionbrains G':'GROWW',
 'GE Shipping':'GESHIP','EIH':'EIHOTEL','Authum Invest':'AIIL','Indian Renew':'IREDA','CG Consumer':'CROMPTON','NSDL':'NSDL',
 'Honasa Consumer':'HONASA','Amber Enterpris':'AMBER','Brainbees Solu':'FIRSTCRY','India Shelter':'INDIASHLTR','Dixon Technolog':'DIXON','SBI':'SBIN','Chola Invest.':'CHOLAFIN','Bank of India':'BANKINDIA','Tanfac Ind':'TANFACIND','Guj Heavy Chem':'GHCL','New India Assur':'NIACL','GMDC':'GMDCLTD','Bectors Food':'BECTORFOOD'}
def mcap(x):
    try: return float(x.replace(',',''))
    except: return 0.0
cands=[]
for s in cz:
    if s['symbol'].lower() not in eod: continue
    cands.append(dict(sym=s['symbol'],keys={norm(s['name']),norm(s['symbol'])},mc=s.get('marketCapCrore') or 0,name=s['name'],raw=raw(s['name'])))
SYMIDX={c['sym']:c for c in cands}
KEYIDX={}
for c in cands:
    for k in c['keys']: KEYIDX.setdefault(k,[]).append(c)
used={}; out=[]
for r in mc:
    p=(r['Moneycontrol URL'] or '').rstrip('/').split('/'); slug=p[-2] if len(p)>2 else ''
    keys={norm(r['Stock']),norm(slug)}-{''}
    m=mcap(r['Market Cap (Rs Cr)'])
    best=None
    if r['Stock'] in ALIAS and ALIAS[r['Stock']] in SYMIDX:
        c=SYMIDX[ALIAS[r['Stock']]]; rec=dict(r); rec.update(mcap=m,sym=c['sym'],score=1.0,czname=c['name']); out.append(rec); continue
    rs=raw(r['Stock'])
    exact=[c for k in keys for c in KEYIDX.get(k,[])]
    pool=exact if exact else ([c for c in cands if c['mc'] and 0.55<c['mc']/m<1.8] if m else [])
    for c in pool:
        if c['keys']&keys: sc=1.0
        elif len(rs)>=8 and (c['raw'].startswith(rs) or c['raw'].startswith(rs[:-1])): sc=0.97
        else:
            sc=max(difflib.SequenceMatcher(None,a,b,autojunk=False).ratio() for a in keys for b in c['keys'] if a and b) if keys else 0
            if sc<0.6 or c['raw'][:3]!=rs[:3]: continue
        ratio=(c['mc']/m) if m and c['mc'] else None
        if ratio is not None and not (0.55<ratio<1.8): 
            if sc<1.0: continue
            sc-=0.15
        elif ratio is None and sc<0.9: continue
        if not best or sc>best[0]: best=(sc,c)
    rec=dict(r); rec['mcap']=m; rec['sym']=None; rec['score']=0
    if best and best[0]>=0.8:
        rec['sym']=best[1]['sym']; rec['score']=round(best[0],2); rec['czname']=best[1]['name']
    out.append(rec)
# resolve duplicates: one symbol -> keep highest score
from collections import defaultdict
by=defaultdict(list)
for i,r in enumerate(out):
    if r['sym']: by[r['sym']].append(i)
dups=0
for sym,ix in by.items():
    if len(ix)>1:
        ix.sort(key=lambda i:-out[i]['score'])
        for i in ix[1:]: out[i]['sym']=None; dups+=1
json.dump(out,open('mc_matched.json','w'))
ok=[r for r in out if r['sym']]
print('rows',len(out),'matched',len(ok),'dups dropped',dups,'fuzzy',sum(1 for r in ok if r['score']<1))
print('matched >=1000cr', sum(1 for r in out if r['mcap']>=1000 and r['sym']), 'of', sum(1 for r in out if r['mcap']>=1000))
miss=sorted([r for r in out if not r['sym']],key=lambda r:-r['mcap'])
print('top unmatched:',[(r['Stock'],r['mcap']) for r in miss[:40]])
fz=sorted([r for r in ok if r['score']<0.9],key=lambda r:-r['mcap'])
print('low-score sample:',[(r['Stock'],r['czname'],r['score']) for r in fz[:60]]); print('n<0.9',len(fz))
