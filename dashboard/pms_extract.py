# Extract the mkt-data packed string from the dashboard page; exit 3 if its
# snapDate is not newer than the existing pms-data.txt.
# Usage: pms_extract.py <index.html> <old pms-data.txt> <out file>
import re, sys, gzip, base64, json, os

page, old, out = sys.argv[1:4]
m = re.search(r'<script[^>]*id="mkt-data"[^>]*>(.*?)</script>', open(page).read(), re.S)
if not m:
    sys.exit("mkt-data script not found")
packed = m.group(1).strip()


def snap(s):
    return json.loads(gzip.decompress(base64.b64decode(s)))["snapDate"]


new_date = snap(packed)
old_date = snap(open(old).read().strip()) if os.path.exists(old) else ""
print(f"snapDate new {new_date} old {old_date or 'none'}")
if new_date <= old_date:
    sys.exit(3)
open(out, "w").write(packed)
open(out + ".date", "w").write(new_date)
