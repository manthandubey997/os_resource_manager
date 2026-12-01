#!/usr/bin/env bash
# run_demo.sh - reproduce every output trace in outputs/ with one command.
#   bash scripts/run_demo.sh
set -u
cd "$(dirname "$0")/.." || exit 1
mkdir -p outputs logs
: > logs/activity.log                      # start each demo with a fresh log

echo "[1/5] Menu session with valid inputs      -> outputs/output_trace_menu.txt"
grep -v '^#' data/sample_input.txt | python3 main.py > outputs/output_trace_menu.txt 2>&1

echo "[2/5] Menu session with invalid inputs    -> outputs/output_trace_errors.txt"
grep -v '^#' data/sample_input_errors.txt | python3 main.py > outputs/output_trace_errors.txt 2>&1

echo "[3/5] Integrated pipeline                 -> outputs/output_trace_pipeline.txt"
python3 main.py --pipeline > outputs/output_trace_pipeline.txt 2>&1

echo "[4/5] Analysis + charts                   -> outputs/output_trace_analysis.txt"
python3 main.py --analysis > outputs/output_trace_analysis.txt 2>&1

echo "[5/5] Unit tests                          -> outputs/test_report.txt"
bash scripts/run_tests.sh > /dev/null 2>&1
tail -n 3 outputs/test_report.txt

echo
echo "Activity log summary (Bash):"
bash scripts/log_summary.sh
