#!/usr/bin/env bash
# Rebuild every hashed bundle in a Frappe bench, then REFUSE to pass if the
# asset index and the SPA shell do not match what is actually on disk.
#
# This is the deploy gate that closes the recurring "/studio is blank" /
# "Desk has no CSS" incident: a partial or interrupted build can no longer be
# declared done, because verify_assets.py exits non-zero and any caller using
# `build_and_verify.sh && <switch symlink>` stops right there.
#
# WHY NOT `pilot build --apps ... --force`: that command also runs each app's
# vite/yarn build (`--run-build-command`), which fails in this container
# (erpnext/banking rolldown errors) and can leave a half-written index. We call
# frappe's esbuild directly instead; it regenerates the hashed bundles and
# rewrites assets.json without ever invoking vite. Suite's frontend SPA is a
# vite artefact and is intentionally NOT rebuilt here (the container has no
# suite node_modules) — only suite's ESM bundles (ff_integration) are rebuilt.
#
# Usage:
#   scripts/build_and_verify.sh [--bench /path/to/bench] [--site carl] \
#       [--url http://127.0.0.1:8000] [--prune] [--strict] [--json] \
#       [other verify_assets.py args]
#
# --prune drops orphan index keys (bundles removed by an app upgrade, whose
# hashed files are gone). Frappe's write_assets_json only merges keys, so these
# 404 entries otherwise stay forever. A timestamped backup is written first.
#
# Environment overrides:
#   FRAPPE_BENCH   bench path (default: current directory)
#   BUILD_APPS     comma-separated apps for esbuild (default: frappe,erpnext,reli_lims)
#   SUITE_APPS     comma-separated suite-side apps (default: suite)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH="${FRAPPE_BENCH:-$(pwd)}"
BUILD_APPS="${BUILD_APPS:-frappe,erpnext,reli_lims}"
SUITE_APPS="${SUITE_APPS:-suite}"
EXTRA=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) BENCH="$2"; shift 2 ;;
    *) EXTRA+=("$1"); shift ;;
  esac
done

cd "$BENCH"

echo "==> [1/3] framework + installed app bundles  (esbuild --apps ${BUILD_APPS}, no vite)"
(cd apps/frappe && node esbuild --production --apps "$BUILD_APPS")

echo "==> [2/3] suite bundles  (esbuild --apps ${SUITE_APPS}, no vite)"
(cd apps/frappe && node esbuild --production --apps "$SUITE_APPS")

echo "==> [3/3] verifying the asset index against the files on disk"
# Any extra args (--prune, --url, --strict, --json, --site ...) go straight to
# the verifier. Its non-zero exit stops this script and blocks the deploy.
python3 "$SCRIPT_DIR/verify_assets.py" --bench "$BENCH" ${EXTRA[@]+"${EXTRA[@]}"}

echo "==> assets OK — safe to switch the candidate symlink / clear cache"
