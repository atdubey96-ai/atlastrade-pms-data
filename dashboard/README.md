# DubeyStreet sector dashboard: handoff

Everything needed to rebuild and refresh the **DubeyStreet Market Intelligence** dashboard (NSE sector › industry › stock analysis with PMS-style buy/exit signals) lives in this folder. A new Claude project only needs this repository attached; nothing else from the original project is required.

## What the dashboard is

One self-contained HTML page (`template.html` + an inlined data payload). It shows:

- **Command center:** market regime, market breadth since 2019, top buy setups, exit alerts, top gainers/losers, unusual volume.
- **Sectors:** sector heatmap, momentum grid, most promising sectors and industries, calendar-year returns, rotation history (monthly momentum rank), "where the money is moving".
- **Relative rotation graph (RRG):** daily and weekly, with quadrant roll-call and benchmark choice.
- **Sector › Industry › Stock** drill-down with per-stock chart, technicals, fundamentals and links to Screener, TradingView and NSE.
- **Trade signals, leaderboard, compare trends.**
- **My portfolio / watchlist:** kept in the viewer's browser (`localStorage`), with backup/restore.

Data is end of day only. Signals are mechanical screens, not advice (the page says so).

## Files

| File | Role |
|---|---|
| `refresh.sh` | **The one command.** Fetches all data, builds the payload, writes `index.html`. |
| `fetch_bhav.py` | Tops up eod2 daily CSVs with NSE's official bhavcopy for days eod2 doesn't have yet. |
| `make_snap.py` | Fallback: computes technicals (SMA/EMA, RSI, ATR, ADX, MACD, RVOL, delivery, 52w distance, simple patterns) from eod2 when the chartsmaze snapshot is missing or older than NSE. |
| `build_mc2.py` | Builds `data.json`: weekly closes since 2019-01 per stock and per Nifty index, sector/industry from Moneycontrol, fundamentals, cap bucket. |
| `build_mc3.py` | Adds the last 180 daily closes + volume and today's technicals, then gzip+base64 encodes to `data3.b64`. |
| `template.html` | The dashboard UI (ECharts from cdnjs). Has exactly one `__DATA__` placeholder inside `<script id="mkt-data">`. |
| `mc_matched.json` | Moneycontrol stock list matched to NSE symbols (the sector map). |
| `match2.py` | One-off tool that produced `mc_matched.json` (name + market-cap matching plus a manual alias list). Re-run only when the Moneycontrol list changes. |
| `build_mc.py` | Older weekly-only builder, kept for reference. `refresh.sh` doesn't use it. |
| `push_pms_data.sh`, `pms_extract.py` | Publish the packed payload as `pms-data.txt` on `main` of this repo for the Zenith/Atlas website. |
| `cache/` | Last good chartsmaze snapshot, `stocks.json` and fundamentals. Used only when chartsmaze can't be cloned. `refresh.sh` rewrites it after every successful clone. |
| `reference/` | Moneycontrol sector list (CSV + Markdown, pulled 8 Oct 2026) and the dashboard's current sector › industry list. |

## Pipeline, end to end

```
eod2_data (GitHub) ──┐
NSE bhavcopy ────────┼─> eod/daily/*.csv ──┐
                     │                      ├─> build_mc2.py ─> data.json ─> build_mc3.py ─> data3.b64
chartsmaze (GitHub) ─┴─> snap22/ (or        │                                               │
   cache/ + make_snap.py fallback) ─────────┘                                               v
mc_matched.json (sector map) ───────────────────────────────────> template.html  __DATA__ ─> index.html
                                                                                              │
                                              push_pms_data.sh ─> pms-data.txt on main ─> Zenith site
```

1. **Daily prices (eod2).** Sparse clone of `github.com/BennyThadikaran/eod2_data`, checking out only `daily/<symbol>.csv` for matched symbols and `daily/nifty *.csv`. Split/bonus adjusted, but syncs only about weekly.
2. **NSE top-up (`fetch_bhav.py`).** For every calendar day after eod2's last date it fetches `nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv` (stocks, with delivery) and `content/indices/ind_close_all_DDMMYYYY.csv` (indices) and appends rows. If NSE's `PREV_CLOSE` differs from our last close by more than 2% it rescales that stock's history (split/bonus). Non-fatal if NSE is unreachable.
   - Weekend special sessions (Muhurat, Budget day) publish a file, so every day is tried.
   - On some holidays NSE serves the previous session's file under the new date. Only a file whose date matches is accepted.
   - **A run that reports hundreds of "rescaled" stocks means a session was missed. Don't publish it.**
3. **Snapshot, tags and fundamentals (chartsmaze).** Sparse clone of `github.com/Anny26022/chartsmaze_clone`: `frontend/public/data/current.json` names the newest revision, whose `revisions/<id>/stocks.json.gz` has same-day close and technicals. Also `all_stocks_fundamental_analysis.json.gz` and `all_indices_history_v2.json.gz`. If the clone fails, `cache/` + `make_snap.py` stand in. If chartsmaze lags NSE by a day, `make_snap.py` recomputes so the page shows the NSE close.
4. **Sector mapping.** Sectors and industries follow Moneycontrol's sector analysis (`reference/moneycontrol-sector-list.csv`, 39 sectors, 208 industries, 5,159 stocks). `mc_matched.json` maps them to NSE symbols; about 2,350 have NSE price history and appear. `build_mc2.py` merges a few odd sectors and back-adjusts unadjusted demerger gaps over 55% a week (except RPOWER, RELINFRA). Cap buckets: top 100 by market cap Large, 101 to 250 Mid, rest Small.
5. **Build.** `build_mc2.py` then `build_mc3.py`, then `__DATA__` in `template.html` is replaced with `data3.b64` to produce `index.html`. The page decodes it in the browser.
6. **Publish.** In the original project `index.html` was republished daily as a claude.ai Artifact. `push_pms_data.sh <index.html>` also pushes the payload to `pms-data.txt` on `main` here, only when its `snapDate` is newer.
7. **Website link.** Ashutosh's Zenith/Atlas site (https://atlastrade-portfolio.vercel.app, deployed by them via Vercel CLI, source not on GitHub) reads `https://raw.githubusercontent.com/atdubey96-ai/atlastrade-pms-data/main/pms-data.txt` and uses it when newer than its built-in copy.

## Running it

Requirements: `bash`, `git`, Python 3 with `pandas` and `numpy`. Network access to `github.com` and, for same-day NSE closes, `nsearchives.nseindia.com` (a Claude cloud environment must allow that host in its network settings).

```bash
bash dashboard/refresh.sh ~/dashrefresh          # last line prints the path of index.html
bash dashboard/push_pms_data.sh ~/dashrefresh/index.html   # optional: update pms-data.txt for the website
```

`refresh.sh` wipes and recreates its work directory each run. `push_pms_data.sh` uses its own clone (default `~/pms-data-push`) and hard-resets it to `origin/main`, so never point it at a working copy with changes.

**Daily schedule.** The original ran at 7:07 PM IST (chartsmaze's daily commit lands about 4:45 to 7 PM IST): run `refresh.sh`, republish the page, run `push_pms_data.sh`. That schedule was paused on 2026-11-20 when the dashboard moved to Ashutosh's website. The last `snapDate` is 2026-11-19.

## Paste into a new Claude project's instructions

```
This project runs the DubeyStreet NSE sector dashboard from the repo atdubey96-ai/atlastrade-pms-data.
Read dashboard/README.md first: it explains the whole pipeline.
- Rebuild: `bash dashboard/refresh.sh ~/dashrefresh`; the last line is the built index.html. Publish it as an Artifact (reuse the same URL on refreshes).
- Data: eod2_data (GitHub) + NSE bhavcopy top-up (needs nsearchives.nseindia.com allowed in the cloud environment) + chartsmaze snapshot, with dashboard/cache as fallback.
- Before publishing, check the refresh log: hundreds of "rescaled" stocks in the NSE top-up means a missed session; don't publish, investigate.
- Website feed: `bash dashboard/push_pms_data.sh ~/dashrefresh/index.html` updates pms-data.txt on main, which the Zenith site reads. Keep pms-data.txt's format unchanged.
- UI changes go in dashboard/template.html (keep exactly one __DATA__). Data changes go in build_mc2.py / build_mc3.py.
- Sector map changes: edit or regenerate dashboard/mc_matched.json (match2.py, list in dashboard/reference/).
- End-of-day data only; signals are mechanical screens, not advice.
```
