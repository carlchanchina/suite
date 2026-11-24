#!/usr/bin/env bash
# Rebuild every hashed bundle in a Frappe bench, then REFUSE to pass if the
# asset index and the SPA shell do not match what is actually on disk.
#
# This is the deploy gate that closes the recurring "/studio is blank" /
# "Desk has no CSS" incident: a partial or interrupted build can no longer be
# declared done, because verify_assets.py exits non-zero and any caller using
# `build_and_verify.sh && <switch symlink>` stops right there.
#
# Usage:
#   scripts/build_and_verify.sh [--bench /path/to/bench] [--site carl] \
#       [--url http://carl:8000] [--strict] [--json] [other verify_assets.py args]
#
# Environment overrides:
#   FRAPPE_BENCH   bench path (default: current directory)
#   PILOT_BIN      pilot executable (default: /home/frappe/pilot/bin/pilot)
#   PILOT_BENCH    pilot bench name (default: dev-bench)
#   BUILD_APPS     apps for `pilot build` (default: "frappe erpnext reli_lims")
#                  NEVER put suite here: pilot would trigger vite, which fails
#                  in the container (no suite node_modules) and would clobber
#                  the deployed frontend build. Suite bundles are built by
#                  esbuild in step 2 instead.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH="${FRAPPE_BENCH:-$(pwd)}"
PILOT_BIN="${PILOT_BIN:-/home/frappe/pilot/bin/pilot}"
PILOT_BENCH="${PILOT_BENCH:-dev-bench}"
BUILD_APPS="${BUILD_APPS:-frappe erpnext reli_lims}"
EXTRA=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) BENCH="$2"; shift 2 ;;
    *) EXTRA+=("$1"); shift ;;
  esac
done

cd "$BENCH"

echo "==> [1/3] framework + installed app bundles  (pilot build --apps ${BUILD_APPS} --force)"
# shellcheck disable=SC2086
"$PILOT_BIN" --bench "$PILOT_BENCH" build --apps $BUILD_APPS --force

echo "==> [2/3] suite bundles  (esbuild only; never vite in the container)"
(cd apps/frappe && node esbuild --production --apps suite)

echo "==> [3/3] verifying the asset index against the files on disk"
# Any extra args (--url, --strict, --json, --site ...) go straight to the verifier.
python3 "$SCRIPT_DIR/verify_assets.py" --bench "$BENCH" ${EXTRA[@]+"${EXTRA[@]}"}

echo "==> assets OK — safe to switch the candidate symlink / clear cache"
