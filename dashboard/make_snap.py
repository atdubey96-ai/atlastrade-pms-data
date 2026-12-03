"""Fallback when the chartsmaze repo is unreachable: rebuild a same-schema snapshot (snap22/stocks.json.gz,
snap22/idx.json.gz) from eod2 daily OHLCV plus the last cached chartsmaze snapshot (names, mcap, fundamentals).
Technicals are computed here; chart patterns are limited to a few simple ones."""
import json, gzip, os, sys, math
import pandas as pd, numpy as np

W = sys.argv[1]
base = json.load(gzip.open(f'{W}/cache/snapshot.json.gz'))
D = f'{W}/eod/daily'

def ohlcv(path):
    df = pd.read_csv(path, parse_dates=['Date']).dropna(subset=['Close'])
    return df.drop_duplicates('Date', keep='last').set_index('Date').sort_index()

def fin(x):
    return None if x is None or not np.isfinite(x) else float(x)

def wilder(s, n):
    return s.ewm(alpha=1 / n, adjust=False).mean()

n50 = ohlcv(f'{D}/nifty 50.csv')
ASOF = str(n50.index[-1].date())
out, n = [], 0
for x in base['stocks']:
    p = f"{D}/{x['symbol'].lower()}.csv"
    if not os.path.exists(p): continue
    df = ohlcv(p)
    if len(df) < 60 or str(df.index[-1].date()) != ASOF: continue
    c, h, l, v = df['Close'], df['High'], df['Low'], df['Volume'].fillna(0)
    pc = c.shift()
    d = c.diff()
    rsi = 100 - 100 / (1 + wilder(d.clip(lower=0), 14) / wilder(-d.clip(upper=0), 14))
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    atr = wilder(tr, 14)
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    ndm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi, ndi = 100 * wilder(pdm, 14) / atr, 100 * wilder(ndm, 14) / atr
    adx = wilder(100 * (pdi - ndi).abs() / (pdi + ndi), 14)
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sig = macd.ewm(span=9, adjust=False).mean()
    y = df.iloc[-252:]
    last, prev = c.iloc[-1], c.iloc[-2]
    rvol = v.iloc[-1] / v.iloc[-51:-1].mean() if v.iloc[-51:-1].mean() > 0 else None
    dlv = df['DLV_QTY'].iloc[-1] / v.iloc[-1] * 100 if 'DLV_QTY' in df and v.iloc[-1] > 0 and pd.notna(df['DLV_QTY'].iloc[-1]) else None
    chg = (last / prev - 1) * 100
    pm = {
        'lib-52w-high-breakout': bool(last >= h.iloc[-253:-1].max()),
        'lib-volume-surge': bool(rvol and rvol >= 2 and chg > 0),
        'lib-20d-high-thrust': bool(last > h.iloc[-21:-1].max() and chg >= 3),
        'lib-momentum-burst': bool(chg >= 4 and rvol and rvol >= 1.5),
    }
    y0 = dict(x)
    old = x.get('close')
    y0.update(asOfDate=ASOF, close=fin(last), changePct=fin(chg), open=fin(df['Open'].iloc[-1]), high=fin(h.iloc[-1]),
              low=fin(l.iloc[-1]), volume=fin(v.iloc[-1]), sma20=fin(c.iloc[-20:].mean()), sma50=fin(c.iloc[-50:].mean()),
              sma200=fin(c.iloc[-200:].mean()) if len(c) >= 200 else None, rsi14=fin(rsi.iloc[-1]), atr14=fin(atr.iloc[-1]),
              rvol=fin(rvol) if rvol else None, deliveryPct=fin(dlv) if dlv is not None else None,
              dist52wHighPct=fin((last / y['High'].max() - 1) * 100), dist52wLowPct=fin((last / y['Low'].min() - 1) * 100),
              allTimeHigh=max(fin(h.max()) or 0, x.get('allTimeHigh') or 0),
              marketCapCrore=x['marketCapCrore'] * last / old if x.get('marketCapCrore') and old else x.get('marketCapCrore'),
              presetMatches=pm)
    y0['metrics'] = dict(x.get('metrics') or {}, ema21=fin(c.ewm(span=21, adjust=False).mean().iloc[-1]),
                         return5=fin((last / c.iloc[-6] - 1) * 100), return21=fin((last / c.iloc[-22] - 1) * 100),
                         turnover20=fin((c * v).iloc[-20:].mean() / 1e7), ADX=fin(adx.iloc[-1]),
                         emaAboveRun50=None, emaBelowRun50=None, emaAboveRun200=None, emaBelowRun200=None)
    y0['tradingview'] = {'values': {'technicals.macd_macd': fin(macd.iloc[-1]), 'technicals.macd_signal': fin(sig.iloc[-1])}}
    out.append(y0); n += 1

json.dump(dict(base, stocks=out, asOfDate=ASOF, source='eod2 fallback'), gzip.open(f'{W}/snap22/stocks.json.gz', 'wt'))
idx = []
for f in os.listdir(D):
    if not f.startswith('nifty'): continue
    df = ohlcv(f'{D}/{f}').iloc[-260:]
    ch = df['Close'].pct_change() * 100
    idx.append(dict(name=f[:-4].replace(' index', ''), records=[dict(date=str(i.date()), close=float(r), change_pct=fin(ch[i]))
                                                               for i, r in df['Close'].items()]))
json.dump(dict(indices=idx), gzip.open(f'{W}/snap22/idx.json.gz', 'wt'))
print('fallback snapshot', ASOF, 'stocks', n, 'indices', len(idx))
