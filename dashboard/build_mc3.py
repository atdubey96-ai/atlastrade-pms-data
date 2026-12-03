"""Post-process data.json from build_mc2.py: add daily history (last N sessions) and the snapshot's
current technicals per stock, daily series for indices, then gzip+base64 the payload for inlining."""
import json, gzip, base64, os, math
import pandas as pd, numpy as np

B = os.path.dirname(os.path.abspath(__file__))
N = 180
D = json.load(open(f'{B}/data.json'))
snap = json.load(gzip.open(f'{B}/snap22/stocks.json.gz'))
SN = {x['symbol']: x for x in snap['stocks']}
SNAPD = snap['asOfDate']
IH = {i['name'].lower(): i for i in json.load(gzip.open(f'{B}/snap22/idx.json.gz'))['indices']}

def r4(x, sig=4):
    if x is None: return None
    try: x = float(x)
    except: return None
    if not math.isfinite(x): return None
    if x == 0: return 0
    d = max(0, sig - int(math.floor(math.log10(abs(x)))) - 1)
    v = round(x, d)
    return int(v) if d == 0 else v

def load(path, vol=False):
    cols = ['Date', 'Close'] + (['Volume'] if vol else [])
    df = pd.read_csv(path, usecols=cols, parse_dates=['Date']).dropna(subset=['Close'])
    return df.drop_duplicates('Date', keep='last').set_index('Date')

n50 = load(f'{B}/eod/daily/nifty 50.csv')
EODLAST = str(n50.index[-1].date())
# when eod2 already has the snapshot day, the snapshot point replaces it instead of being appended twice
days = list(n50.index[-N:-1] if EODLAST >= SNAPD else n50.index[-(N - 1):])
cal = pd.DatetimeIndex(days)
DAYS = [str(d.date()) for d in days] + [SNAPD]

def daily(path, vol, nowc, nowv):
    df = load(path, vol).reindex(cal)
    c = df['Close'].ffill() if df['Close'].notna().any() else df['Close']
    first = df['Close'].first_valid_index()
    if first is not None: c[c.index < first] = np.nan
    cs = [r4(v) for v in c.values]
    last = next((v for v in reversed(cs) if v is not None), None)
    nc = nowc if (nowc and last and 0.6 < nowc / last < 1.6) else last
    cs.append(r4(nc))
    out = {'d': cs}
    if vol:
        vv = df['Volume'].fillna(0).values
        out['v'] = [r4(v / 1000, 2) for v in vv] + [r4((nowv or 0) / 1000, 2)]
    return out

NOWF = {  # short key: (source, field)
    'p': 'close', 'ch': 'changePct', 'o': 'open', 'h': 'high', 'l': 'low', 'm20': 'sma20', 'm50': 'sma50', 'm200': 'sma200',
    'e21': ('metrics', 'ema21'), 'rsi': 'rsi14', 'atr': 'atr14', 'rv': 'rvol', 'dl': 'deliveryPct', 'h52': 'dist52wHighPct',
    'l52': 'dist52wLowPct', 'r5': ('metrics', 'return5'), 'r21': ('metrics', 'return21'), 'to': ('metrics', 'turnover20'),
    'adx': ('metrics', 'ADX'), 'macd': ('tv', 'technicals.macd_macd'), 'msig': ('tv', 'technicals.macd_signal'),
    'a50': ('metrics', 'emaAboveRun50'), 'b50': ('metrics', 'emaBelowRun50'), 'a200': ('metrics', 'emaAboveRun200'),
    'b200': ('metrics', 'emaBelowRun200'), 'ath': 'allTimeHigh', 'ed': 'earningsDate', 'fiih': 'fiiHoldingPct',
}
def getf(x, f):
    if isinstance(f, tuple):
        src = x.get('metrics') if f[0] == 'metrics' else (x.get('tradingview') or {}).get('values')
        return (src or {}).get(f[1])
    return x.get(f)

miss = 0
for s in D['stocks']:
    x = SN.get(s['s'], {})
    fresh = x.get('asOfDate') == SNAPD
    now = {}
    if fresh:
        for k, f in NOWF.items():
            v = getf(x, f)
            if isinstance(v, bool): v = int(v)
            now[k] = v if isinstance(v, str) else r4(v)
        pm = x.get('presetMatches') or {}
        now['pat'] = [k.replace('lib-', '') for k, v in pm.items() if v]
    else: miss += 1
    s['now'] = now
    p = f"{B}/eod/daily/{s['s'].lower()}.csv"
    s.update(daily(p, True, x.get('close') if fresh else None, x.get('volume') if fresh else None))

for i in D['indices']:
    h = IH.get(i['k'].replace(' index', ''))
    nv = None
    if h:
        recs = [r for r in h['records'] if r['date'] <= SNAPD and r.get('close')]
        if recs and recs[-1]['date'] > DAYS[-2]: nv = recs[-1]['close']
        if recs and recs[-1]['date'] == SNAPD: i['ch'] = r4(recs[-1].get('change_pct'))
    i.update(daily(f"{B}/eod/daily/{i['k']}.csv", False, nv, None))

D['days'] = DAYS
D['snapDate'] = SNAPD
D['eodDaily'] = min(EODLAST, SNAPD)
raw = json.dumps(D, separators=(',', ':'))
gz = gzip.compress(raw.encode(), 9)
b64 = base64.b64encode(gz).decode()
open(f'{B}/data3.b64', 'w').write(b64)
print('stocks without fresh snapshot', miss, 'raw MB', len(raw) / 1e6, 'gz MB', len(gz) / 1e6, 'b64 MB', len(b64) / 1e6, DAYS[0], DAYS[-3:])
