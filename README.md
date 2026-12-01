# MiniOS Resource Manager

An integrated operating-system resource-management simulator written in **Python** with **Bash** integration.
One workload (`data/processes.csv`) flows through **process scheduling → memory → deadlock handling → disk
storage → reporting**, so the five modules behave as one application, not five separate programs.

```
processes.csv ──► Scheduler ──(Gantt / CPU order)──► Memory   (page-reference string → FIFO / LRU / OPT)
                      │
                      ├──(execution order)─────────► Deadlock (is this order a safe sequence? Banker's)
                      └──(completion order)────────► Disk     (each process's I/O cylinder → FCFS … C-LOOK)
                                                      └──► Report (tables, CSV, JSON, charts)
```

## Requirements

- Python 3.8+ and `matplotlib` (`pip install -r requirements.txt`) – charts only; everything else is standard library
- Bash (Linux / macOS / WSL / Git-Bash on Windows) for the integration scripts

## How to run

```bash
cd os_resource_manager
pip install -r requirements.txt

python3 main.py               # interactive menu (start here)
python3 main.py --pipeline    # integrated run on the sample workload, no prompts
python3 main.py --analysis    # all datasets x all algorithms -> tables + charts in outputs/
bash scripts/run_tests.sh     # unit tests (valid / invalid / boundary)
bash scripts/run_demo.sh      # regenerates EVERY trace in outputs/ with one command
python3 make_screenshots.py   # (after run_demo.sh) terminal-style PNGs in outputs/screenshots/
```

Menu: `1` Scheduling · `2` Memory · `3` Deadlock · `4` Disk · `5` Pipeline · `6` Analysis · `7` System snapshot (Bash) · `8` Log summary (Bash) · `0` Exit.
Press **Enter** at any prompt marked `[Enter = …]` to accept the default sample data.

## Phase → where to find it

| Phase | Requirement | Implementation | Evidence |
|---|---|---|---|
| 1 – Design & planning (20) | Modules, I/O flow, data structures | `REPORT.md` §2–3, diagram above, `osrm/models.py` | `REPORT.md` |
| 2 – Core modules (20) | ≥3 OS modules, Python + Bash, menu | `osrm/scheduler.py`, `memory.py`, `deadlock.py`, `disk.py`; `main.py`; `scripts/*.sh`, `osrm/bashbridge.py` | `outputs/output_trace_menu.txt` |
| 3 – Analysis (20) | Common datasets, compare algorithms, tables/charts | `osrm/analysis.py` | `outputs/charts/`, `outputs/*.csv`, `output_trace_analysis.txt` |
| 4 – Testing & reliability (20) | Valid/invalid/boundary tests, exceptions, logging | `tests/` (65 tests), `osrm/validators.py`, `osrm/logger.py` | `outputs/test_report.txt`, `output_trace_errors.txt`, `logs/activity.log` |
| 5 – Documentation & demo (20) | README, evidence, report | this file, `REPORT.md` | `outputs/screenshots/` |

## Modules

| Module | Algorithms | Key metrics |
|---|---|---|
| Scheduler | FCFS, SJF, SRTF, Round Robin (any quantum), Priority | avg waiting / turnaround / response, CPU %, throughput, context switches, ASCII Gantt |
| Memory | First / Best / Worst-fit partitions; FIFO, LRU, Optimal page replacement; Belady's anomaly demo | placed processes, internal fragmentation, page faults, hits, fault rate |
| Deadlock | Banker's safety + resource-request algorithm; deadlock detection | safe sequence, grant / wait / deny |
| Storage | FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK (left or right start) | total head movement, average seek |
| Bash | `sysinfo.sh`, `log_summary.sh`, `preflight.sh`, `run_tests.sh`, `run_demo.sh` | host CPU/RAM/disk, log statistics, environment check |

## Input files (`data/`)

| File | Format |
|---|---|
| `processes*.csv` | `pid,arrival,burst,priority,mem_kb,cylinder` (lower priority number = higher priority) – three datasets: classic, all-arrive-at-0, staggered with idle gap |
| `memory.json` | `{"partitions":[KB…], "page_kb":64, "frames":4}` |
| `page_refs.txt` | space-separated page numbers (classic textbook string) |
| `banker.json` | `processes`, `available`, `max`, `allocation` (process ids must match the workload) |
| `deadlock_detection.json` | allocation + two request matrices (one deadlocks) |
| `disk.json` | `head`, `disk_size`, `direction`, `requests` |
| `sample_input.txt`, `sample_input_errors.txt` | scripted menu sessions (valid / invalid) fed by `run_demo.sh` |

To use your own workload: copy `data/processes.csv`, edit it, and choose it at the scheduling prompt (or type `manual`).

## Reliability features

- Every input goes through `osrm/validators.py`; bad input raises `ValidationError` with a specific message (field, value, allowed range, CSV line number) and the menu continues.
- A last-resort handler in `main.py` catches unexpected exceptions, logs the traceback and returns to the menu.
- Every action is logged to `logs/activity.log` (INFO for work done, WARNING for rejected input, ERROR for failures); `scripts/log_summary.sh` summarises it.
- Bash calls use argument lists (never `shell=True`), have timeouts, and degrade gracefully if Bash is missing.

## Conventions worth knowing (they affect the numbers)

- Round Robin: processes that arrive *during* a time slice join the queue before the pre-empted process.
- Ties are broken by arrival time, then process id.
- Priority scheduling is non-preemptive.
- C-SCAN / C-LOOK count the return jump as head movement (some textbooks exclude it).
- Memory partitions are fixed, one process per partition.
- The page-reference string for the pipeline is *generated* from the schedule with a fixed seed (70 % locality), so runs are reproducible.

## Folder structure

```
os_resource_manager/
├── main.py                  menu application + CLI flags
├── make_screenshots.py      traces -> PNG screenshots
├── osrm/                    models, validators, logger, scheduler, memory, deadlock, disk,
│                            pipeline, analysis, reporting, bashbridge
├── scripts/                 sysinfo.sh, log_summary.sh, preflight.sh, run_tests.sh, run_demo.sh
├── data/                    sample inputs
├── tests/                   unit + integration tests (unittest)
├── outputs/                 traces, CSVs, charts/, screenshots/, test_report.txt
├── logs/activity.log
├── README.md  REPORT.md  requirements.txt
```

## Demonstration outline (≈5 minutes)

1. `bash scripts/run_demo.sh` – show the one-command reproduction.
2. Menu `1` → compare all algorithms → explain why SRTF wins on waiting time and RR on response time.
3. Menu `2` → Belady's anomaly (FIFO 9 → 10 faults with more frames).
4. Menu `3` → a granted request, then an unsafe request being denied.
5. Menu `5` → pipeline: point out how the scheduler's output feeds memory, deadlock and disk stages.
6. Type a bad value (e.g. quantum `0`) to show validation, then `bash scripts/run_tests.sh`.
