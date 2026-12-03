#!/usr/bin/env bash
# Push the dashboard's packed data (text of <script id="mkt-data">) to
# atdubey96-ai/atlastrade-pms-data as pms-data.txt on main, only when its
# snapDate is newer than the file already there.
# Usage: push_pms_data.sh <index.html> [clone_dir]
set -euo pipefail
PAGE=${1:?index.html path}
# default is a separate clone: this script hard-resets it to origin/main, so never point it at your working copy
REPO_DIR=${2:-$HOME/pms-data-push}
URL=https://github.com/atdubey96-ai/atlastrade-pms-data
HERE=$(cd "$(dirname "$0")" && pwd)

if [ -d "$REPO_DIR/.git" ]; then
  git -C "$REPO_DIR" fetch -q --depth 1 origin main
  git -C "$REPO_DIR" reset -q --hard origin/main
else
  git clone -q --depth 1 -b main "$URL" "$REPO_DIR"
fi

NEW=$(mktemp)
rc=0
python3 -I "$HERE/pms_extract.py" "$PAGE" "$REPO_DIR/pms-data.txt" "$NEW" || rc=$?
if [ "$rc" = 3 ]; then echo "pms-data unchanged (snapDate not newer)"; exit 0; fi
[ "$rc" = 0 ] || exit "$rc"

SNAP=$(cat "$NEW.date")
cp "$NEW" "$REPO_DIR/pms-data.txt"
cd "$REPO_DIR"
git add pms-data.txt
git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit -q -m "pms-data: snapDate $SNAP"
git push -q origin HEAD:main
echo "pms-data pushed snapDate $SNAP"
