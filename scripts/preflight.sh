#!/usr/bin/env bash
# preflight.sh - verify the environment before the app starts.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fail=0

command -v python3 >/dev/null 2>&1 || { echo "[FAIL] python3 not found"; fail=1; }
python3 -c 'import matplotlib' >/dev/null 2>&1 && echo "[ OK ] matplotlib available" \
  || echo "[WARN] matplotlib missing - charts disabled (pip install matplotlib)"

for f in processes.csv memory.json page_refs.txt banker.json disk.json deadlock_detection.json; do
  if [ -f "$ROOT/data/$f" ]; then echo "[ OK ] data/$f"; else echo "[FAIL] data/$f missing"; fail=1; fi
done

mkdir -p "$ROOT/logs" "$ROOT/outputs/charts" && echo "[ OK ] logs/ and outputs/ writable"
exit $fail
