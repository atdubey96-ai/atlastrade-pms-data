#!/usr/bin/env bash
# Daily dashboard refresh: pulls the newest public NSE data, rebuilds the payload and writes index.html.
# Usage: bash refresh.sh [workdir]   -> prints the path of the built page on the last line.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
W="${1:-$HOME/dashrefresh}"
rm -rf "$W"; mkdir -p "$W/snap22"
cp "$SRC"/build_mc2.py "$SRC"/build_mc3.py "$SRC"/mc_matched.json "$SRC"/template.html "$W"/
cd "$W"
retry(){ for i in 1 2 3 4; do "$@" && return 0; sleep $((2**i)); done; return 1; }

# eod2: daily OHLCV, only the files the dashboard uses
retry git clone -q --depth 1 --filter=blob:none --no-checkout https://github.com/BennyThadikaran/eod2_data eod
python3 -I - "$W" <<'PY'
import json, sys, subprocess
W = sys.argv[1]
syms = {r['sym'].lower() for r in json.load(open(f'{W}/mc_matched.json')) if r.get('sym')}
tree = subprocess.run(['git', '-C', f'{W}/eod', 'ls-tree', '-r', '--name-only', 'HEAD', 'daily/'], capture_output=True, text=True, check=True).stdout.split('\n')
keep = [p for p in tree if p.endswith('.csv') and (p[6:-4] in syms or p.startswith('daily/nifty '))]
open(f'{W}/eod_files.txt', 'w').write('\0'.join(keep))
print('eod files', len(keep))
PY
# the on-demand blob fetches occasionally fail mid-batch; retry, already-fetched blobs are cached
(cd eod && retry bash -c 'xargs -0 -n 300 git checkout -q HEAD -- < ../eod_files.txt')
# eod2 syncs only weekly: top it up with NSE's own daily files when nsearchives.nseindia.com is reachable
cp "$SRC"/fetch_bhav.py "$W"/
python3 -I fetch_bhav.py "$W/eod/daily" || echo "NSE top-up failed; continuing with eod2 only"

# chartsmaze: tags, fundamentals, the newest same-day snapshot and index history.
# If that repo is unreachable, fall back to the cached copy in cache/ plus technicals computed from eod2 (make_snap.py).
cp "$SRC"/make_snap.py "$W"/; mkdir -p cache; cp "$SRC"/cache/* cache/
if retry git clone -q --depth 1 --filter=blob:none --no-checkout https://github.com/Anny26022/chartsmaze_clone cm; then
  cd cm
  retry git checkout -q HEAD -- frontend/public/data/stocks.json frontend/public/data/current.json \
    "DO NOT DELETE EDL PIPELINE/all_stocks_fundamental_analysis.json.gz" "DO NOT DELETE EDL PIPELINE/all_indices_history_v2.json.gz"
  REV=$(python3 -I -c "import json;print(json.load(open('frontend/public/data/current.json'))['revision'])")
  retry git checkout -q HEAD -- "frontend/public/data/revisions/$REV/stocks.json.gz"
  cp "frontend/public/data/revisions/$REV/stocks.json.gz" ../snap22/stocks.json.gz
  cp "DO NOT DELETE EDL PIPELINE/all_indices_history_v2.json.gz" ../snap22/idx.json.gz
  # keep the cache current for the fallback
  cp ../snap22/stocks.json.gz "$SRC"/cache/snapshot.json.gz; cp frontend/public/data/stocks.json "$SRC"/cache/stocks.json
  cp "DO NOT DELETE EDL PIPELINE/all_stocks_fundamental_analysis.json.gz" "$SRC"/cache/fundamentals.json.gz
  cd ..
  echo "source: chartsmaze snapshot"
  # chartsmaze's daily commit can lag NSE; if eod2 (topped up from NSE) has a newer day, recompute the snapshot from it
  SNAP=$(python3 -I -c "import json,gzip;print(json.load(gzip.open('snap22/stocks.json.gz'))['asOfDate'])")
  EOD=$(tail -1 "eod/daily/nifty 50.csv" | cut -d, -f1)
  if [[ "$EOD" > "$SNAP" ]]; then
    echo "chartsmaze snapshot $SNAP older than NSE $EOD: recomputing technicals from eod2"
    cp snap22/stocks.json.gz cache/snapshot.json.gz
    python3 make_snap.py "$W"
  fi
else
  echo "chartsmaze unreachable: using cached fundamentals and eod2-computed technicals"
  rm -rf cm; mkdir -p "cm/frontend/public/data" "cm/DO NOT DELETE EDL PIPELINE"
  cp cache/stocks.json cm/frontend/public/data/stocks.json
  cp cache/fundamentals.json.gz "cm/DO NOT DELETE EDL PIPELINE/all_stocks_fundamental_analysis.json.gz"
  python3 make_snap.py "$W"
fi

python3 build_mc2.py
python3 build_mc3.py
python3 -I - "$W" <<'PY'
import sys, json, gzip, base64
W = sys.argv[1]
t = open(f'{W}/template.html').read(); assert t.count('__DATA__') == 1
b = open(f'{W}/data3.b64').read()
open(f'{W}/index.html', 'w').write(t.replace('__DATA__', b))
D = json.loads(gzip.decompress(base64.b64decode(b)))
print('stocks', len(D['stocks']), 'snapshot close', D['snapDate'], 'daily history to', D['eodDaily'])
PY
echo "$W/index.html"
