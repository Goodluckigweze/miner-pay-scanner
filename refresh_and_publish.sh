#!/usr/bin/env bash
# Miner Pay Scanner: refresh the live data and publish it.
#
# One deterministic command for the scheduled refresh job, so a run
# is a single script execution instead of a chain of ad-hoc shell
# commands. It does exactly what the job has always done:
#
#   1. Note the current snapshot block and counts.
#   2. Run refresh.py (read-only chain pull, then export).
#   3. If the block did not advance, stop quietly.
#   4. Verify: CSV data rows must equal the subnets pulled, and the
#      full test suite must pass. Any failure stops before publish.
#   5. Stage only the six data files, one commit, push to main.
#      Never force push. Code and docs are never touched here.
#
# Final line of output is a machine-readable summary:
#   RESULT published block <old>-><new> burn_traps <old>-><new> zero_pay <old>-><new>
#   RESULT unchanged block <n>
# Exit code is non-zero on any failure.
set -euo pipefail
cd "$(dirname "$0")"

read_meta() {
  python3 <<'PY'
import json, sys
meta = json.load(open("data/pull_meta.json"))
counts = json.load(open("app/data.json"))["meta"]["counts"]
print(meta["block_number"], counts["burn_traps"],
      counts["zero_pay_subnets"], meta["subnets_pulled"])
PY
}

read -r OLD_BLOCK OLD_TRAPS OLD_ZERO _ <<< "$(read_meta)"

venv/bin/python refresh.py

read -r NEW_BLOCK NEW_TRAPS NEW_ZERO SUBNETS <<< "$(read_meta)"

if [ "$NEW_BLOCK" = "$OLD_BLOCK" ]; then
  echo "RESULT unchanged block $NEW_BLOCK"
  exit 0
fi

ROWS=$(( $(wc -l < data/subnet_miner_pay.csv) - 1 ))
if [ "$ROWS" != "$SUBNETS" ]; then
  echo "FAIL csv rows $ROWS != subnets pulled $SUBNETS" >&2
  exit 1
fi

venv/bin/python -m unittest discover -s tests

git add app/data.js app/data.json \
        data/pull_head.json data/pull_meta.json \
        data/rows.jsonl data/subnet_miner_pay.csv
git commit -m "Data refresh to block $NEW_BLOCK"
git push origin main

echo "RESULT published block $OLD_BLOCK->$NEW_BLOCK burn_traps $OLD_TRAPS->$NEW_TRAPS zero_pay $OLD_ZERO->$NEW_ZERO"
