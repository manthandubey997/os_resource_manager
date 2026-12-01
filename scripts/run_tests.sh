#!/usr/bin/env bash
# run_tests.sh - run the unit tests and save the trace to outputs/test_report.txt
cd "$(dirname "$0")/.." || exit 1
mkdir -p outputs
python3 -m unittest discover -s tests -v 2>&1 | tee outputs/test_report.txt
exit "${PIPESTATUS[0]}"
