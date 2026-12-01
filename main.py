#!/usr/bin/env python3
"""MiniOS Resource Manager - menu-driven OS resource-management simulator.

Run:  python3 main.py            (interactive menu)
      python3 main.py --pipeline (integrated run, no prompts)
      python3 main.py --analysis (all datasets, tables + charts)
"""
import argparse
import os
import sys

from osrm import analysis, bashbridge, deadlock, disk, memory, pipeline, reporting, scheduler
from osrm.logger import ROOT, log
from osrm.validators import (ValidationError, check_unique, load_banker, load_disk, load_json,
                             load_memory_config, load_page_refs, load_processes, make_process,
                             parse_int, parse_int_list, validate_disk)

DATA = os.path.join(ROOT, "data")
P_CSV = os.path.join(DATA, "processes.csv")


# --------------------------------------------------------------------------- helpers
def ask(prompt):
    try:
        s = input(prompt)
    except EOFError:
        print("\n[input closed - exiting]")
        raise SystemExit(0)
    if not sys.stdin.isatty():          # echo piped input so output traces are readable
        print(s)
    return s.strip()


def err(e):
    print(f"  [!] Invalid input: {e}")
    log.warning("validation: %s", e)


def banner(t):
    print("\n" + "-" * 70 + f"\n {t}\n" + "-" * 70)


def pick(options, title="Choice"):
    for k, v in options:
        print(f"  {k}) {v}")
    return ask(f"{title}: ")


# --------------------------------------------------------------------------- 1. scheduling
def manual_processes():
    n = parse_int(ask("How many processes (1-10)? "), "process count", 1, 10)
    print("Enter each as:  pid arrival burst [priority] [mem_kb] [cylinder]")
    procs = []
    for i in range(n):
        parts = ask(f"  process {i + 1}: ").split()
        if len(parts) < 3:
            raise ValidationError("need at least: pid arrival burst")
        parts += ["0", "1", "0"][len(parts) - 3:]
        procs.append(make_process(*parts[:6]))
    check_unique(procs)
    return procs


def menu_scheduling():
    banner("PROCESS SCHEDULING")
    src = ask(f"Dataset CSV [Enter = data/processes.csv, or type 'manual']: ")
    try:
        procs = manual_processes() if src.lower() == "manual" else load_processes(src or P_CSV)
    except ValidationError as e:
        return err(e)
    print(reporting.table(["PID", "Arrival", "Burst", "Priority"],
                          [[p.pid, p.arrival, p.burst, p.priority] for p in procs]))
    algos = list(scheduler.ALGORITHMS)
    while True:
        c = pick([(i + 1, a) for i, a in enumerate(algos)] + [(6, "Compare all"), (0, "Back")])
        if c == "0":
            return
        try:
            idx = parse_int(c, "choice", 1, 6)
            q = 3
            if idx in (4, 6):
                q = parse_int(ask("Time quantum [Enter = 3]: ") or "3", "time quantum", 1, 100)
            if idx == 6:
                rows = []
                for a in algos:
                    m = scheduler.run_algorithm(a, procs, q).metrics
                    rows.append([a, m["avg_waiting"], m["avg_turnaround"], m["avg_response"],
                                 m["cpu_util"], m["throughput"], m["context_switches"]])
                print(reporting.table(["Algorithm", "Avg wait", "Avg TAT", "Avg resp", "CPU %",
                                       "Throughput", "Ctx sw"], rows))
            else:
                r = scheduler.run_algorithm(algos[idx - 1], procs, q)
                print(f"\n{r.name} Gantt chart:\n{reporting.render_gantt(r.gantt)}\n")
                print(reporting.table(["PID", "Start", "Finish", "Waiting", "Turnaround", "Response"],
                                      [[p.pid, p.start, p.finish, p.finish - p.arrival - p.burst,
                                        p.finish - p.arrival, p.start - p.arrival] for p in r.procs]))
                m = r.metrics
                print(f"Avg waiting={m['avg_waiting']}  Avg turnaround={m['avg_turnaround']}  "
                      f"Avg response={m['avg_response']}  CPU util={m['cpu_util']}%  "
                      f"Context switches={m['context_switches']}")
        except ValidationError as e:
            err(e)


# --------------------------------------------------------------------------- 2. memory
def menu_memory():
    banner("MEMORY MANAGEMENT")
    cfg = load_memory_config(os.path.join(DATA, "memory.json"))
    while True:
        c = pick([(1, "Contiguous allocation (first / best / worst fit)"),
                  (2, "Page replacement step-by-step trace"),
                  (3, "Page faults vs number of frames"),
                  (4, "Belady's anomaly demo"), (0, "Back")])
        try:
            if c == "0":
                return
            elif c == "1":
                txt = ask(f"Partition sizes in KB [Enter = {cfg['partitions']}]: ")
                parts = parse_int_list(txt, "partition", lo=1) if txt else cfg["partitions"]
                txt = ask("Process sizes in KB [Enter = from data/processes.csv]: ")
                if txt:
                    sizes = parse_int_list(txt, "process size", lo=1)
                    reqs = [(f"J{i + 1}", s) for i, s in enumerate(sizes)]
                else:
                    reqs = [(p.pid, p.mem_kb) for p in load_processes(P_CSV)]
                rows = []
                for s in memory.STRATEGIES:
                    a = memory.allocate_partitions(s, parts, reqs)
                    placed = ", ".join(f"{p}->{parts[i]}KB" for p, i in a.assignment.items() if i is not None)
                    rows.append([f"{s}-fit", placed or "-", ",".join(a.failed) or "-", a.internal_frag])
                print(reporting.table(["Strategy", "Placement", "Failed", "Internal frag KB"], rows))
            elif c == "2":
                txt = ask("Reference string [Enter = data/page_refs.txt]: ")
                refs = parse_int_list(txt, "page reference", lo=0) if txt else load_page_refs(os.path.join(DATA, "page_refs.txt"))
                frames = parse_int(ask("Number of frames [Enter = 3]: ") or "3", "frames", 1, 50)
                algo = ask("Algorithm FIFO / LRU / OPT [Enter = FIFO]: ").upper() or "FIFO"
                r = memory.simulate_paging(algo, refs, frames)
                print(reporting.table(["Step", "Page", "Frames", "Result", "Evicted"],
                                      [[s, p, " ".join(map(str, f)), "hit" if h else "FAULT", v if v is not None else "-"]
                                       for s, p, f, h, v in r["trace"]]))
                print(f"{algo}: {r['faults']} faults, {r['hits']} hits, fault rate {r['fault_rate']}%")
            elif c == "3":
                refs = load_page_refs(os.path.join(DATA, "page_refs.txt"))
                frames = range(1, 8)
                rows = [[f] + [memory.simulate_paging(a, refs, f)["faults"] for a in memory.PAGING_ALGOS] for f in frames]
                print(reporting.table(["Frames"] + list(memory.PAGING_ALGOS), rows))
            elif c == "4":
                for f in (3, 4):
                    print(f"FIFO with {f} frames: {memory.simulate_paging('FIFO', memory.BELADY_REFS, f)['faults']} faults")
                print("More frames gave MORE faults -> Belady's anomaly (FIFO only; LRU/OPT are stack algorithms).")
            else:
                raise ValidationError(f"unknown menu option {c!r}")
        except ValidationError as e:
            err(e)


# --------------------------------------------------------------------------- 3. deadlock
def menu_deadlock():
    banner("DEADLOCK HANDLING")
    try:
        pids, av, mx, al = load_banker(os.path.join(DATA, "banker.json"))
    except ValidationError as e:
        return err(e)
    while True:
        c = pick([(1, "Safety check (Banker's algorithm)"), (2, "Make a resource request"),
                  (3, "Deadlock detection demo"), (0, "Back")])
        try:
            if c == "0":
                return
            elif c == "1":
                need = deadlock.need_matrix(mx, al)
                print(reporting.table(["PID", "Allocation", "Max", "Need"],
                                      [[p, a, m, n] for p, a, m, n in zip(pids, al, mx, need)]))
                print(f"Available: {av}")
                safe, seq, steps = deadlock.is_safe(av, mx, al)
                for i, nd, work in steps:
                    print(f"  run {pids[i]} (need {nd} <= work) -> work becomes {work}")
                print("SAFE, sequence: " + " -> ".join(pids[i] for i in seq) if safe else "UNSAFE state - deadlock possible")
            elif c == "2":
                print("Process ids:", ", ".join(pids))
                pid = ask("Process id: ").upper()
                if pid not in pids:
                    raise ValidationError(f"unknown process {pid!r}")
                req = parse_int_list(ask(f"Request vector ({len(av)} values): "), "request", lo=0)
                granted, msg, seq = deadlock.request_resources(pids.index(pid), req, av, mx, al)
                print(msg + (f"  (safe sequence: {' -> '.join(pids[i] for i in seq)})" if granted else ""))
            elif c == "3":
                d = load_json(os.path.join(DATA, "deadlock_detection.json"))
                for key in ("request_no_deadlock", "request_deadlock"):
                    dead = deadlock.detect_deadlock(d["available"], d["allocation"], d[key])
                    print(f"{key:22s}: " + (f"DEADLOCK among {', '.join(d['processes'][i] for i in dead)}" if dead else "no deadlock"))
            else:
                raise ValidationError(f"unknown menu option {c!r}")
        except ValidationError as e:
            err(e)


# --------------------------------------------------------------------------- 4. storage
def menu_disk():
    banner("STORAGE / DISK SCHEDULING")
    try:
        head, size, reqs, direction = load_disk(os.path.join(DATA, "disk.json"))
    except ValidationError as e:
        return err(e)
    while True:
        c = pick([(1, "Compare all algorithms (sample data)"), (2, "Show head path for one algorithm"),
                  (3, "Enter custom request queue"), (0, "Back")])
        try:
            if c == "0":
                return
            elif c == "1":
                print(f"Head={head}  cylinders={size}  direction={direction}  requests={reqs}")
                print(reporting.table(["Algorithm", "Total movement", "Avg seek"],
                                      [[d["algo"], d["movement"], d["avg_seek"]] for d in disk.compare_all(head, size, reqs, direction)]))
            elif c == "2":
                a = ask(f"Algorithm {'/'.join(disk.ALGOS)}: ").upper()
                r = disk.schedule(a, head, size, reqs, direction)
                print(f"Path: {head} -> " + " -> ".join(map(str, r["path"])))
                print(f"Total head movement = {r['movement']} cylinders")
            elif c == "3":
                s = parse_int(ask("Disk size (cylinders): "), "disk size", 2, 100000)
                h = parse_int(ask("Head position: "), "head position", 0, s - 1)
                rq = parse_int_list(ask("Requests (space separated): "), "request", 0, s - 1)
                dr = ask("Direction left/right [left]: ").lower() or "left"
                h, s, rq, dr = validate_disk(h, s, rq, dr)
                print(reporting.table(["Algorithm", "Total movement", "Avg seek"],
                                      [[d["algo"], d["movement"], d["avg_seek"]] for d in disk.compare_all(h, s, rq, dr)]))
            else:
                raise ValidationError(f"unknown menu option {c!r}")
        except ValidationError as e:
            err(e)


# --------------------------------------------------------------------------- pipeline / analysis / bash
def do_pipeline():
    banner("INTEGRATED PIPELINE")
    try:
        q = parse_int(ask("Round Robin quantum [Enter = 3]: ") or "3", "time quantum", 1, 100)
        pipeline.run_pipeline(P_CSV, q)
    except ValidationError as e:
        err(e)


def do_analysis():
    banner("ANALYSIS & CHARTS")
    try:
        analysis.run_full_analysis()
    except ValidationError as e:
        err(e)


def do_bash(script, title):
    banner(title)
    try:
        print(bashbridge.run_script(script))
    except bashbridge.BashError as e:
        print(f"  [!] Bash integration unavailable: {e}")


def main_menu():
    ok, text = bashbridge.preflight()
    print("Preflight (scripts/preflight.sh):", "passed" if ok else "WARNING")
    if not ok:
        print(text)
    actions = {"1": menu_scheduling, "2": menu_memory, "3": menu_deadlock, "4": menu_disk,
              "5": do_pipeline, "6": do_analysis,
              "7": lambda: do_bash("sysinfo.sh", "SYSTEM SNAPSHOT (Bash)"),
              "8": lambda: do_bash("log_summary.sh", "ACTIVITY LOG SUMMARY (Bash)")}
    while True:
        print("\n" + "=" * 70 + "\n   MiniOS RESOURCE MANAGER\n" + "=" * 70)
        for k, v in [("1", "Process scheduling"), ("2", "Memory management"),
                     ("3", "Deadlock handling (Banker's)"), ("4", "Storage / disk scheduling"),
                     ("5", "Integrated pipeline (all modules, one workload)"),
                     ("6", "Analysis & charts (all datasets)"), ("7", "System snapshot (Bash)"),
                     ("8", "Activity log summary (Bash)"), ("0", "Exit")]:
            print(f"  {k}) {v}")
        c = ask("Select: ")
        if c == "0":
            log.info("session ended by user")
            print("Goodbye.")
            return
        action = actions.get(c)
        if not action:
            err(f"unknown option {c!r} - choose 0-8")
            continue
        try:
            action()
        except Exception as e:                       # last-resort guard: never crash the menu
            log.exception("unexpected error in option %s", c)
            print(f"  [!] Unexpected error ({type(e).__name__}): {e}  - see logs/activity.log")


def main():
    ap = argparse.ArgumentParser(description="MiniOS Resource Manager")
    ap.add_argument("--pipeline", action="store_true", help="run the integrated pipeline and exit")
    ap.add_argument("--analysis", action="store_true", help="run analysis + charts and exit")
    ap.add_argument("--quantum", type=int, default=3, help="Round Robin quantum for --pipeline")
    a = ap.parse_args()
    log.info("application started")
    try:
        if a.pipeline:
            pipeline.run_pipeline(P_CSV, a.quantum)
        elif a.analysis:
            analysis.run_full_analysis()
        else:
            main_menu()
    except ValidationError as e:
        print(f"Error: {e}")
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.")
        log.info("interrupted by user")
    return 0


if __name__ == "__main__":
    sys.exit(main())
