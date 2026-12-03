import json, csv, os, math, gzip
import pandas as pd, numpy as np

B = os.path.dirname(os.path.abspath(__file__))
snap0 = json.load(open(f'{B}/cm/frontend/public/data/stocks.json'))
snap = json.load(gzip.open(f'{B}/snap22/stocks.json.gz'))
SN = {x['symbol']: x for x in snap['stocks']}
for x in snap0['stocks']:
    if x['symbol'] not in SN: snap['stocks'].append(x); SN[x['symbol']] = x
SNAPD = pd.Timestamp(snap['asOfDate'])
IH = {i['name'].lower(): i for i in json.load(gzip.open(f'{B}/snap22/idx.json.gz'))['indices']}
fund = {f['symbol']: f for f in json.load(gzip.open(f'{B}/cm/DO NOT DELETE EDL PIPELINE/all_stocks_fundamental_analysis.json.gz'))}
START = '2019-01-01'

SECTOR_MERGE = {
    'Energy': 'Oil & Gas', 'Transport Services': 'Transport & Logistics', 'Aviation': 'Transport & Logistics',
    'Services': 'Transport & Logistics', 'Logistics & Cargo': 'Transport & Logistics', 'Transport': 'Transport & Logistics',
    'Engineering Services': 'Transport & Logistics',
}
FIX = {  # (sector, industry) -> (sector, industry)
    ('Cables', 'Cables - Power'): ('Industrial Products', 'Cables - Electricals'),
    ('Diamond, Gems and Jewellery', 'Diamond Cutting / Jewellery'): ('Consumer Goods', 'Jewellery & Watches'),
    ('Consumer Durables', 'Gems Jewellery & Watches'): ('Consumer Goods', 'Jewellery & Watches'),
    ('Capital Goods - Electrical Equipment', 'Electric Equipment'): ('Capital Goods', 'Electrical Equipment'),
    ('Utilities', 'Power Generation'): ('Power', 'Power Generation'),
    ('Capital Goods', 'Iron & Steel Products'): ('Capital Goods', 'Industrial Products'),
    ('Engineering Services', 'Dredging'): ('Transport & Logistics', 'Dredging'),
}

def load(path):
    df = pd.read_csv(path, usecols=['Date', 'Close'], parse_dates=['Date']).dropna()
    df = df[df.Date >= START].drop_duplicates('Date', keep='last').set_index('Date')['Close']
    return df[df > 0]

# weekly calendar from Nifty 50: last trading day of each week
n50 = load(f'{B}/eod/daily/nifty 50.csv')
wk = n50.groupby(n50.index.to_period('W-FRI')).apply(lambda s: s.index[-1])
WEEKS = list(pd.DatetimeIndex(wk.values))
widx = pd.DatetimeIndex(WEEKS)

def weekly(s):
    s = s[~s.index.duplicated()]
    w = s.groupby(s.index.to_period('W-FRI')).last()
    w.index = w.index.map(lambda p: wk.get(p, pd.NaT))
    w = w[w.index.notna()]
    return w.reindex(widx)

def r4(x):
    if x is None or not np.isfinite(x): return None
    if x == 0: return 0
    d = max(0, 4 - int(math.floor(math.log10(abs(x)))) - 1)
    v = round(float(x), d)
    return int(v) if d == 0 else v

EXTRA = 1 if SNAPD.to_period('W-FRI') != WEEKS[-1].to_period('W-FRI') and SNAPD > WEEKS[-1] else 0
STALE = []
def extra(last, new):
    if last is None or not np.isfinite(last): return None
    if new and 0.6 < new / last < 1.6: return r4(new)
    STALE.append(1); return r4(last)
stocks = []
ADJ = []
GENUINE = {'RPOWER', 'RELINFRA'}
MCM = {r['sym']: r for r in json.load(open(f'{B}/mc_matched.json')) if r['sym']}
sel = [x for x in snap['stocks'] if x['symbol'] in MCM]
for x in sel:
    p = f"{B}/eod/daily/{x['symbol'].lower()}.csv"
    if not os.path.exists(p): continue
    s = load(p)
    if len(s) < 30: continue
    w = weekly(s)
    # forward-fill gaps inside listed life only (suspensions)
    first = w.first_valid_index()
    w.loc[first:] = w.loc[first:].ffill()
    # back-adjust unadjusted corporate actions (demergers, bonus gaps): >55% weekly gap
    if x['symbol'] not in GENUINE:
        v = w.values.copy()
        for i in range(len(v) - 1, 0, -1):
            if np.isfinite(v[i]) and np.isfinite(v[i-1]) and v[i-1] > 0:
                r = v[i] / v[i-1]
                if r < 0.45 or r > 2.2:
                    v[:i] = v[:i] * r; ADJ.append(x['symbol'])
        w = pd.Series(v, index=w.index)
    sec, ind = MCM[x['symbol']]['Sector'], MCM[x['symbol']]['Industry']
    f = fund.get(x['symbol'], {})
    im = x.get('indexMemberships') or []
    stocks.append(dict(
        s=x['symbol'], n=x['name'], sec=sec, ind=ind, mc=r4(x['marketCapCrore'] or MCM[x['symbol']]['mcap']),
        pe=r4(x.get('peRatio')), roe=r4(x.get('roePct')), roce=r4(x.get('rocePct')),
        sg=r4(x.get('ttmSalesGrowthPct', x.get('yoySalesGrowthPct'))), pg=r4(x.get('ttmNetProfitGrowthPct', x.get('yoyNetProfitGrowthPct'))),
        de=r4(x.get('debtToEquity')), ph=r4(x.get('promoterHoldingPct')),
        fii=r4(x.get('fiiChangePctQoq')), dii=r4(x.get('diiChangePctQoq')),
        dy=r4(x.get('dividendYieldPct')), sg5=r4(x.get('salesGrowth5yPct', f.get('sales_growth_5_years_percent'))),
        n50=1 if 'Nifty 50' in im else 0, fno=1 if x.get('isFno') else 0,
        c=[r4(v) if pd.notna(v) else None for v in w.values] + [extra(w.values[-1], x.get('close') if x.get('asOfDate') == snap['asOfDate'] else None)] * EXTRA,
        dlast=str(s.index[-1].date()),
    ))

# cap bucket by mcap rank (SEBI style: top100 large, 101-250 mid, rest small)
order = sorted(stocks, key=lambda z: -(z['mc'] or 0))
for i, z in enumerate(order):
    z['cap'] = 'L' if i < 100 else ('M' if i < 250 else 'S')

IDX = ['nifty 50', 'nifty 500', 'nifty next 50', 'nifty midcap 150', 'nifty smallcap 250', 'nifty microcap 250',
       'nifty bank', 'nifty it', 'nifty auto', 'nifty pharma', 'nifty fmcg', 'nifty metal', 'nifty realty', 'nifty energy',
       'nifty psu bank', 'nifty private bank', 'nifty media', 'nifty financial services', 'nifty healthcare index',
       'nifty consumer durables', 'nifty oil & gas', 'nifty infrastructure', 'nifty pse', 'nifty cpse', 'nifty commodities',
       'nifty india consumption', 'nifty india defence', 'nifty chemicals', 'nifty capital markets', 'nifty india digital',
       'nifty housing', 'nifty mnc', 'nifty services sector', 'nifty india manufacturing', 'nifty200 momentum 30',
       'nifty500 momentum 50', 'nifty india railways psu', 'nifty power', 'nifty cement', 'nifty capital goods',
       'nifty hospitals', 'nifty india tourism', 'nifty transportation & logistics', 'nifty insurance', 'nifty nbfc']
indices = []
for name in IDX:
    p = f'{B}/eod/daily/{name}.csv'
    if not os.path.exists(p): print('missing', name); continue
    w = weekly(load(p))
    first = w.first_valid_index()
    w.loc[first:] = w.loc[first:].ffill()
    nice = name.replace('nifty', 'Nifty').title().replace('Nifty', 'Nifty').replace('It', 'IT').replace('Fmcg', 'FMCG').replace('Psu', 'PSU').replace('Pse', 'PSE').replace('Cpse', 'CPSE').replace('Mnc', 'MNC').replace('Nbfc', 'NBFC').replace('Index', '').strip()
    nv = None
    h = IH.get(name.replace(' index', ''))
    if h:
        recs = [r for r in h['records'] if r['date'] <= snap['asOfDate'] and r.get('close')]
        if recs and recs[-1]['date'] > str(WEEKS[-1].date()): nv = recs[-1]['close']
    else: print('no recent index', name)
    indices.append(dict(k=name, n=nice, c=[r4(v) if pd.notna(v) else None for v in w.values] + [extra(w.values[-1], nv)] * EXTRA))

out = dict(
    weeks=[str(d.date()) for d in WEEKS] + [str(SNAPD.date())] * EXTRA, asof=str(SNAPD.date()) if EXTRA else str(WEEKS[-1].date()), eodAsOf=str(WEEKS[-1].date()), fundAsOf=snap['asOfDate'],
    stocks=stocks, indices=indices,
)
out['mcRows']=5159; out['mcMatched']=len(stocks)
json.dump(out, open(f'{B}/data.json', 'w'), separators=(',', ':'))
print('adjusted', ADJ); print('extra', EXTRA, 'stale extra points', len(STALE))
print(len(stocks), len(indices), len(WEEKS), WEEKS[0], WEEKS[-1], os.path.getsize(f'{B}/data.json') / 1e6, 'MB')
from collections import Counter
print(Counter(z['dlast'] for z in stocks).most_common(5))
