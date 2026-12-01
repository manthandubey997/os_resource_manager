# MiniOS Resource Manager — Project Report

**Course:** Operating Systems — Capstone  **Student:** [Your Name]  **Enrollment No.:** [Your Number]  **Section:** [Section]

## 1. Problem statement

An operating system must share four scarce resources among competing processes: the **CPU**, **main memory**, **resources that can deadlock**, and the **disk**. Textbooks teach each policy in isolation. This project builds **one integrated application** in which a single workload of processes is scheduled, given memory, checked for deadlock safety and served by the disk, then analysed and reported. Python implements the simulation; Bash scripts supply host information, environment checks, log analysis and test/demo automation.

## 2. System design

```
processes.csv ─► Scheduler ─(Gantt, CPU order)─► Memory  (page-reference string → FIFO / LRU / OPT)
                    ├─(execution order)────────► Deadlock (is the order a safe sequence? Banker's)
                    └─(completion order)───────► Disk    (process cylinders → FCFS … C-LOOK)
                                                  └─► Report (tables, CSV, JSON, charts)
```

| Module | File | Responsibility |
|---|---|---|
| Models / validation | `models.py`, `validators.py` | `Process` record; every loader and parser; one `ValidationError` type |
| Scheduling | `scheduler.py` | FCFS, SJF, SRTF, RR, Priority; metrics; Gantt data |
| Memory | `memory.py` | First/Best/Worst-fit partitions; FIFO/LRU/OPT paging; reference-string builder |
| Deadlock | `deadlock.py` | Safety algorithm, resource-request algorithm, detection |
| Storage | `disk.py` | FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK |
| Integration | `pipeline.py`, `analysis.py`, `reporting.py` | End-to-end run, dataset comparison, tables/charts |
| Bash bridge | `bashbridge.py`, `scripts/*.sh` | `sysinfo.sh`, `log_summary.sh`, `preflight.sh`, `run_tests.sh`, `run_demo.sh` |
| Interface | `main.py` | Menu loop, prompts, last-resort error handler |

**Data structures.** `Process` dataclass (pid, arrival, burst, priority, mem_kb, cylinder + runtime fields); Gantt chart = list of `(pid, start, end)`; ready queue = `collections.deque`; page frames = list with FIFO order tracked in a deque and LRU in a last-used dictionary; Banker's state = `available` vector plus `max` / `allocation` / `need` matrices; disk request queue = list of cylinders.

**Workflow.** Load and validate inputs → choose the schedule with the lowest average waiting time → allocate memory and generate page references from that schedule (each CPU time unit touches one of the process's pages, 70 % locality, fixed seed) → test the CPU order against the Banker's safe-sequence condition → submit each process's I/O cylinder to the disk in completion order → write report, JSON summary and chart.

## 3. Implementation plan and status

| Step | Deliverable | Status |
|---|---|---|
| 1 | Data model, validators, logger | done |
| 2 | Four resource modules + unit tests against textbook answers | done |
| 3 | Menu application and Bash integration | done |
| 4 | Pipeline, dataset analysis, charts | done |
| 5 | Error/boundary testing, README, report, traces, screenshots | done |

## 4. Results and analysis

All numbers below are produced by `python3 main.py --analysis` (full tables in `outputs/*.csv` and `outputs/output_trace_analysis.txt`).

### 4.1 CPU scheduling (Round Robin quantum = 3)

| Dataset | Algorithm | Avg wait | Avg turnaround | Avg response | Ctx switches |
|---|---|---|---|---|---|
| main (5 proc.) | FCFS | 11.4 | 17.0 | 11.4 | 4 |
| | SJF | 8.2 | 13.8 | 8.2 | 4 |
| | **SRTF** | **6.6** | **12.2** | **4.4** | 5 |
| | RR | 14.6 | 20.2 | 4.6 | 10 |
| | Priority | 10.6 | 16.2 | 10.6 | 4 |
| burst (all at t=0) | FCFS / SJF / SRTF / RR / Priority | 9.6 / **3.2** / **3.2** / 6.4 / 8.2 | | | |
| staggered (8 proc.) | FCFS / SJF / SRTF / RR / Priority | 7.38 / 4.25 / **3.62** / 7.88 / 6.88 | | | |

Charts: `charts/sched_waiting.png`, `sched_turnaround.png`, `sched_response.png`, `rr_quantum.png`.

**Observations**
- SRTF gives the lowest average waiting time on two of three datasets. When every process arrives at time 0 (burst dataset) there is nothing to pre-empt, so SJF and SRTF tie (3.2).
- FCFS is worst or near worst for waiting: short jobs queue behind long ones (the convoy effect).
- RR has the highest waiting time on the main dataset (14.6) but the second-best response time (4.6), because every process gets the CPU within one round. It pays with the most context switches (10 vs 4–5).
- Quantum sweep (main dataset): response time grows steadily with the quantum (1.2 at q=1 to 11.0 at q=8) while context switches fall (25 to 5). Waiting time is *not* monotonic in the quantum (12.4–15.0); it depends on how job lengths line up with the slice.
- Priority scheduling does not minimise any metric here and can starve low-priority jobs.

### 4.2 Memory management

| Strategy | Placed (of 5) | Failed | Internal fragmentation | Utilisation |
|---|---|---|---|---|
| First-fit | 4 | P4 | 564 KB | 49.2 % |
| **Best-fit** | **5** | – | **438 KB** | **74.2 %** |
| Worst-fit | 4 | P4 | 764 KB | 49.2 % |

First-fit and worst-fit consume the 500 KB and 600 KB partitions with smaller processes, so P4 (426 KB) finds no partition even though a 300 KB partition sits idle. Best-fit keeps large partitions for large requests.

Page replacement on the classic 20-reference string (`charts/paging_classic.png`):

| Frames | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| FIFO | 20 | 15 | 15 | 10 | 9 | 6 |
| LRU | 20 | 17 | 12 | 8 | 7 | 6 |
| OPT | 20 | 13 | 9 | 8 | 7 | 6 |

- OPT is the lower bound at every frame count; at 3 frames FIFO = 15, LRU = 12, OPT = 9.
- LRU is not always better than FIFO (2 frames: 17 vs 15) — it depends on the reference pattern.
- From 6 frames upward all algorithms equal 6, the number of distinct pages (only compulsory faults remain).
- **Belady's anomaly:** on `1 2 3 4 1 2 5 1 2 3 4 5`, FIFO faults 9 times with 3 frames but **10** times with 4.

### 4.3 Deadlock handling

Initial state is **safe**, with safe sequence P2 → P4 → P5 → P1 → P3.

| Scenario | Outcome |
|---|---|
| P2 requests (1,0,2) | granted – state stays safe |
| P5 requests (4,0,0) | wait – only 3 units of A available |
| P1 requests (0,3,0) | denied – would leave an unsafe state |
| P3 requests (7,0,0) | denied – exceeds declared maximum (6,0,0 needed) |
| Detection, matrix 1 | no deadlock |
| Detection, matrix 2 (P3 asks one more C) | **deadlock among P2, P3, P4, P5** |

### 4.4 Disk scheduling (head 53, 200 cylinders, initial direction left)

| Algorithm | Textbook set (8 requests) | Random set (40 requests, seed 7) |
|---|---|---|
| FCFS | 640 | 2800 |
| SSTF | 236 | 270 |
| SCAN | 236 | 219 |
| C-SCAN | 386 | 397 |
| LOOK | **208** | **201** |
| C-LOOK | 326 | 313 |

LOOK moves least on both sets, and FCFS moves 3–14× more. With the heavy 40-request queue, the sweep algorithms (SCAN/LOOK) beat SSTF, which also risks starving distant requests. C-SCAN/C-LOOK cost more here because the return jump is counted; their advantage is more uniform waiting time, which total head movement does not measure.

### 4.5 Integrated pipeline

On the sample workload the pipeline selects **SRTF** (avg wait 6.6, turnaround 12.2). It generates 28 page references; with 4 frames FIFO = 9, LRU = 9 and OPT = 8 faults. The Banker's safe sequence is P2 → P4 → P5 → P1 → P3, whereas the CPU order is P1 → P2 → P5 → P4 → P3, which is **not** a safe resource sequence: the CPU scheduler ignores resource claims, which is why a real OS needs deadlock avoidance as a separate layer. Submitting the processes' cylinders in completion order (183, 14, 122, 98, 37) gives FCFS 492 versus 208 for SSTF/LOOK.

## 5. Testing and reliability

- **65 automated tests** (`outputs/test_report.txt`), all passing. They cover:
  - *valid* cases checked against textbook values: FCFS 8.75, SJF 7.75, SRTF 6.5 average waiting; page faults 15/12/9; Banker's safe sequence; disk movement 640/236/208;
  - *boundary* cases: a single process, quantum 1 and a huge quantum, burst 1, 1 frame, frames ≥ distinct pages, head at either disk edge, a request at the head position;
  - *invalid* cases: quantum 0/negative, unknown algorithm, empty or duplicate processes, zero burst, text in numeric fields, 0 frames, out-of-range disk requests, ragged or inconsistent Banker matrices, corrupt JSON, missing files and columns (with CSV line numbers).
- **Independent oracle.** Banker's decisions for every possible request (up to 7 units per resource, all five processes) are compared with a brute-force check that tries every process ordering; there are no mismatches.
- **Invariants** hold for all five schedulers: total CPU work is conserved and no process starts before it arrives.
- **Error-handling session** (`outputs/output_trace_errors.txt`): 13 invalid inputs are fed to the real menu; each gets a specific message and the program keeps running, with no tracebacks.
- **Activity logging:** every action is written to `logs/activity.log`; `scripts/log_summary.sh` reports counts per level and module.

## 6. Limitations and future work

- A simulation: it models policies, not a real kernel; all times are abstract units.
- Partitions are fixed; dynamic partitioning, segmentation and multi-level paging are not implemented.
- The pipeline's page references are synthetic (seeded, 70 % locality), not traced from real programs.
- Banker's data is static; a natural extension is for the scheduler to block a process until its resource request is granted.
- Priority scheduling is non-preemptive and has no ageing.

## 7. Conclusion

The project delivers a single, menu-driven application whose five modules share one workload. Results match the textbook expectations: SRTF/SJF minimise waiting time, RR trades waiting time for responsiveness, best-fit wastes least memory, OPT bounds page faults while FIFO exhibits Belady's anomaly, the Banker's algorithm keeps the system safe, and LOOK minimises disk-head movement. 65 tests, scripted valid and invalid sessions, an activity log and reproducible traces (`bash scripts/run_demo.sh`) support the correctness claims.
