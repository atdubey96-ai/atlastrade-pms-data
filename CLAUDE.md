# Notes for Claude

This repo holds the DubeyStreet NSE sector dashboard. Read `dashboard/README.md` before changing anything: it covers the data pipeline, the one-command refresh (`bash dashboard/refresh.sh <workdir>`), and how `pms-data.txt` feeds the Zenith website.

- `pms-data.txt` on `main` is read live by the website. Only `dashboard/push_pms_data.sh` should change it; keep its format.
- If an NSE top-up reports hundreds of "rescaled" stocks, a session was missed: don't publish.
