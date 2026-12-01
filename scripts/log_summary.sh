#!/usr/bin/env bash
# log_summary.sh - summarise logs/activity.log (levels, busiest modules, last entries).
set -u
LOG="$(dirname "$0")/../logs/activity.log"

if [ ! -s "$LOG" ]; then
  echo "No activity logged yet."
  exit 0
fi

echo "Total entries : $(wc -l < "$LOG")"
for level in INFO WARNING ERROR; do
  printf '%-14s: %s\n' "$level" "$(grep -c "| $level" "$LOG")"
done
echo "Entries per module:"
awk -F'|' '{gsub(/ /,"",$3); c[$3]++} END {for (m in c) printf "  %-12s %d\n", m, c[m]}' "$LOG" | sort
echo "Last 8 entries:"
tail -n 8 "$LOG"
