"""Top up eod2 daily CSVs with NSE's official end-of-day files for every trading day after eod2's last date.
Needs nsearchives.nseindia.com allowed in the cloud environment's network settings. Non-fatal: if NSE is
unreachable it prints why and exits 0, leaving eod2 as is.
  stocks:  products/content/sec_bhavdata_full_DDMMYYYY.csv (OHLC, volume, trades, delivery)
  indices: content/indices/ind_close_all_DDMMYYYY.csv
NSE's PREV_CLOSE is adjusted for splits/bonuses, so a mismatch with our last close rescales that file's history."""
import csv, io, os, sys, datetime as dt, urllib.request, urllib.error

D = sys.argv[1]  # eod/daily
H = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36',
     'Accept': '*/*', 'Referer': 'https://www.nseindia.com/'}

def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=60) as r:
            return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return None if e.code == 404 else ('ERR', e.code)
    except Exception as e:
        return ('ERR', str(e))

def last_date(path):
    with open(path, 'rb') as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 400)); tail = f.read().decode().strip().split('\n')[-1]
    return tail.split(',')[0]

def rescale(path, k):
    rows = list(csv.reader(open(path)))
    for r in rows[1:]:
        for i in (1, 2, 3, 4):
            try: r[i] = f'{float(r[i]) * k:.2f}'
            except (ValueError, IndexError): pass
        try: r[5] = str(round(float(r[5]) / k))
        except (ValueError, IndexError): pass
    csv.writer(open(path, 'w', newline='')).writerows(rows)

files = {f[:-4]: f'{D}/{f}' for f in os.listdir(D) if f.endswith('.csv')}
start = dt.date.fromisoformat(last_date(f'{D}/nifty 50.csv')) + dt.timedelta(days=1)
today = dt.date.today()
added = []
d = start
while d <= today:
    if True:  # weekends too: special sessions (Muhurat, Budget day) publish a bhavcopy; other days 404
        ds, iso = d.strftime('%d%m%Y'), d.isoformat()
        sb = get(f'https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ds}.csv')
        if isinstance(sb, tuple):
            print('NSE unreachable, keeping eod2 data:', sb[1]); sys.exit(0)
        # on some holidays NSE serves the previous session's file under the new date: only accept a file dated that day
        if sb and d.strftime('%d-%b-%Y') not in sb[:2000]:
            sb = None
        if sb:
            n = adj = 0
            best = {}
            for r in csv.DictReader(io.StringIO(sb)):
                r = {k.strip(): (v or '').strip() for k, v in r.items()}
                s, ser = r['SYMBOL'].lower(), r['SERIES']
                if ser not in ('EQ', 'BE', 'BZ') or s not in files: continue
                if s in best and best[s]['SERIES'] == 'EQ': continue
                best[s] = r
            for s, r in best.items():
                p = files[s]
                if last_date(p) >= iso: continue
                prev = float(r['PREV_CLOSE'] or 0)
                lastc = float(open(p).read().strip().split('\n')[-1].split(',')[4] or 0)
                if prev and lastc and abs(prev / lastc - 1) > 0.02:
                    rescale(p, prev / lastc); adj += 1
                vol, trades = r['TTL_TRD_QNTY'], r['NO_OF_TRADES']
                dlv = r['DELIV_QTY'] if r['DELIV_QTY'] not in ('', '-') else ''
                qpt = f'{float(vol) / float(trades):.2f}' if trades not in ('', '0', '-') else ''
                with open(p, 'a') as f:
                    f.write(f"{iso},{r['OPEN_PRICE']},{r['HIGH_PRICE']},{r['LOW_PRICE']},{r['CLOSE_PRICE']},{vol},{r['SERIES']},{trades},{qpt},{dlv}\n")
                n += 1
            ix = get(f'https://nsearchives.nseindia.com/content/indices/ind_close_all_{ds}.csv')
            m = 0
            if ix and not isinstance(ix, tuple):
                for r in csv.DictReader(io.StringIO(ix)):
                    r = {k.strip(): (v or '').strip() for k, v in r.items()}
                    k = r['Index Name'].lower()
                    p = files.get(k) or files.get(k + ' index')
                    if not p or last_date(p) >= iso: continue
                    v = lambda c: '' if r.get(c, '') in ('', '-') else r[c]
                    with open(p, 'a') as f:
                        f.write(f"{iso},{v('Open Index Value')},{v('High Index Value')},{v('Low Index Value')},{v('Closing Index Value')},{v('Volume')},{v('P/E')},,,,\n")
                    m += 1
            added.append(iso); print(iso, 'stocks', n, 'rescaled', adj, 'indices', m)
    d += dt.timedelta(days=1)
print('NSE top-up days:', added or 'none (eod2 already current or NSE file not out yet)')
