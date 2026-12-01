#!/usr/bin/env python3
"""Render terminal-style PNG screenshots from the REAL output traces in outputs/.

Run `bash scripts/run_demo.sh` first (it creates the traces), then:  python3 make_screenshots.py
The images are drawn from the captured program output; you can also take live screenshots of
your own terminal while running `python3 main.py` and replace these.
"""
import os
import re

from osrm import reporting
from osrm.logger import ROOT

OUT = os.path.join(ROOT, "outputs")
SHOT = os.path.join(OUT, "screenshots")
MAX_LINES = 62


def read(name):
    with open(os.path.join(OUT, name), encoding="utf-8") as f:
        return f.read().split("\n")


def menu_section(lines, title):
    """Lines of one menu screen: from its banner up to the next main-menu header."""
    start = next(i for i, l in enumerate(lines) if l.strip() == title)
    end = next((i for i in range(start, len(lines)) if "MiniOS RESOURCE MANAGER" in lines[i]), len(lines))
    return lines[start - 1:end - 1]


def save(name, lines, title):
    lines = [l.rstrip() for l in lines]
    while lines and not lines[-1]:
        lines.pop()
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES - 1] + [f"... (truncated - full trace in outputs/)"]
    path = os.path.join(SHOT, name)
    reporting.render_terminal_png("\n".join(lines), path, title)
    print("wrote", os.path.relpath(path, ROOT))


def main():
    menu = read("output_trace_menu.txt")
    save("01_main_menu.png", menu[:14], "python3 main.py")
    save("02_scheduling.png", menu_section(menu, "PROCESS SCHEDULING"), "1) Process scheduling")
    mem = menu_section(menu, "MEMORY MANAGEMENT")
    save("03_memory_partitions_paging.png", mem[:MAX_LINES], "2) Memory management")
    save("04_deadlock.png", menu_section(menu, "DEADLOCK HANDLING"), "3) Deadlock handling")
    save("05_disk.png", menu_section(menu, "STORAGE / DISK SCHEDULING"), "4) Storage / disk scheduling")
    pipe = read("output_trace_pipeline.txt")
    cut = next(i for i, l in enumerate(pipe) if "STAGE 3" in l) - 1
    save("06_pipeline_part1.png", pipe[:cut], "python3 main.py --pipeline (stages 0-2)")
    save("07_pipeline_part2.png", pipe[cut:], "python3 main.py --pipeline (stages 3-5)")
    bash = menu_section(menu, "SYSTEM SNAPSHOT (Bash)") + menu_section(menu, "ACTIVITY LOG SUMMARY (Bash)")
    save("08_bash_integration.png", bash, "Bash integration: sysinfo.sh + log_summary.sh")
    err = read("output_trace_errors.txt")
    keep = re.compile(r"^(Select|Choice|Dataset|Time quantum|Reference string|Number of frames|Partition sizes|"
                      r"Process id|Request vector|Disk size|Head position|Requests)|^\s+\[!\]")
    save("09_error_handling.png", [l for l in err if keep.search(l)], "Invalid / boundary inputs are caught")
    tests = read("test_report.txt")
    save("10_unit_tests.png", tests[-MAX_LINES:], "bash scripts/run_tests.sh")


if __name__ == "__main__":
    main()
