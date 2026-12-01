"""Phase-3 analysis: run common datasets through every algorithm, build tables + charts."""
import glob
import os
import random

from . import deadlock, disk, memory, reporting, scheduler
from .logger import ROOT, log
from .pipeline import DATA, OUT
from .validators import (load_banker, load_disk, load_json, load_memory_config,
                         load_page_refs, load_processes)

CH = os.path.join(OUT, "charts")


def analyse_scheduling(emit):
    emit("\n## 1. CPU scheduling - all algorithms on all datasets (RR quantum = 3)\n")
    names, metrics, rows = [], {}, []
    for path in sorted(glob.glob(os.path.join(DATA, "processes*.csv"))):
        ds = os.path.splitext(os.path.basename(path))[0].replace("processes", "dataset")
        ds = "dataset_main" if ds == "dataset" else ds
        names.append(ds)
        procs = load_processes(path)
        for algo in scheduler.ALGORITHMS:
            m = scheduler.run_algorithm(algo, procs, 3).metrics
            metrics[(ds, algo)] = m
            rows.append([ds, algo, m["avg_waiting"], m["avg_turnaround"], m["avg_response"],
                         m["cpu_util"], m["throughput"], m["context_switches"]])
    headers = ["Dataset", "Algorithm", "Avg wait", "Avg TAT", "Avg resp", "CPU %", "Throughput", "Ctx sw"]
    emit(reporting.table(headers, rows))
    reporting.save_csv(os.path.join(OUT, "scheduling_results.csv"), headers, rows)
    for key, label, fname in (("avg_waiting", "Average waiting time", "sched_waiting.png"),
                              ("avg_turnaround", "Average turnaround time", "sched_turnaround.png"),
                              ("avg_response", "Average response time", "sched_response.png")):
        series = {a: [metrics[(d, a)][key] for d in names] for a in scheduler.ALGORITHMS}
        reporting.grouped_bar(names, series, f"{label} by algorithm", "Dataset", "Time units",
                              os.path.join(CH, fname))

    # round-robin quantum sweep on the main dataset
    procs = load_processes(os.path.join(DATA, "processes.csv"))
    qs = list(range(1, 9))
    sweep = [scheduler.run_algorithm("RR", procs, q).metrics for q in qs]
    emit("\nRound Robin quantum sweep (dataset_main):")
    emit(reporting.table(["Quantum", "Avg wait", "Avg TAT", "Avg resp", "Ctx sw"],
                         [[q, m["avg_waiting"], m["avg_turnaround"], m["avg_response"], m["context_switches"]]
                          for q, m in zip(qs, sweep)]))
    reporting.line_chart(qs, {"Avg waiting": [m["avg_waiting"] for m in sweep],
                              "Avg response": [m["avg_response"] for m in sweep],
                              "Context switches": [m["context_switches"] for m in sweep]},
                         "Round Robin: effect of time quantum", "Time quantum", "Value",
                         os.path.join(CH, "rr_quantum.png"))

    obs = []
    for d in names:
        by_wait = min(scheduler.ALGORITHMS, key=lambda a: metrics[(d, a)]["avg_waiting"])
        worst = max(scheduler.ALGORITHMS, key=lambda a: metrics[(d, a)]["avg_waiting"])
        by_resp = min(scheduler.ALGORITHMS, key=lambda a: metrics[(d, a)]["avg_response"])
        obs.append(f"{d}: lowest average waiting = {by_wait} ({metrics[(d, by_wait)]['avg_waiting']}), "
                   f"highest = {worst} ({metrics[(d, worst)]['avg_waiting']}); "
                   f"best response time = {by_resp} ({metrics[(d, by_resp)]['avg_response']}).")
    return obs


def analyse_memory(emit):
    cfg = load_memory_config(os.path.join(DATA, "memory.json"))
    procs = load_processes(os.path.join(DATA, "processes.csv"))
    reqs = [(p.pid, p.mem_kb) for p in procs]
    emit("\n## 2a. Partition allocation (partitions = %s KB)\n" % cfg["partitions"])
    allocs = {s: memory.allocate_partitions(s, cfg["partitions"], reqs) for s in memory.STRATEGIES}
    rows = [[f"{s}-fit", a.allocated, ",".join(a.failed) or "-", a.internal_frag, a.free_kb, a.utilization]
            for s, a in allocs.items()]
    headers = ["Strategy", "Placed", "Failed", "Internal frag KB", "Unused partitions KB", "Util %"]
    emit(reporting.table(headers, rows))
    reporting.save_csv(os.path.join(OUT, "memory_partitions.csv"), headers, rows)
    reporting.grouped_bar([f"{s}-fit" for s in allocs],
                          {"Processes placed": [a.allocated for a in allocs.values()],
                           "Internal fragmentation (KB/100)": [round(a.internal_frag / 100, 1) for a in allocs.values()]},
                          "Contiguous allocation strategies", "Strategy", "Value",
                          os.path.join(CH, "mem_partitions.png"))

    emit("\n## 2b. Page replacement vs number of frames\n")
    classic = load_page_refs(os.path.join(DATA, "page_refs.txt"))
    frames = list(range(1, 8))
    sweep = {a: [memory.simulate_paging(a, classic, f)["faults"] for f in frames] for a in memory.PAGING_ALGOS}
    emit(f"Reference string: {' '.join(map(str, classic))}")
    emit(reporting.table(["Frames"] + list(sweep), [[f] + [sweep[a][i] for a in sweep] for i, f in enumerate(frames)]))
    reporting.line_chart(frames, sweep, "Page faults vs frames (classic reference string)",
                         "Number of frames", "Page faults", os.path.join(CH, "paging_classic.png"))
    reporting.save_csv(os.path.join(OUT, "paging_classic.csv"), ["frames"] + list(sweep),
                       [[f] + [sweep[a][i] for a in sweep] for i, f in enumerate(frames)])

    best = scheduler.run_algorithm("RR", procs, 3)
    wl = memory.build_reference_string(best.gantt, procs, cfg["page_kb"])
    wframes = list(range(2, 11))
    wsweep = {a: [memory.simulate_paging(a, wl, f)["faults"] for f in wframes] for a in memory.PAGING_ALGOS}
    emit(f"\nWorkload-driven reference string (RR schedule of dataset_main, {len(wl)} references):")
    emit(reporting.table(["Frames"] + list(wsweep), [[f] + [wsweep[a][i] for a in wsweep] for i, f in enumerate(wframes)]))
    reporting.line_chart(wframes, wsweep, "Page faults vs frames (workload-driven references)",
                         "Number of frames", "Page faults", os.path.join(CH, "paging_workload.png"))

    emit("\nBelady's anomaly check (reference string 1 2 3 4 1 2 5 1 2 3 4 5):")
    b3 = memory.simulate_paging("FIFO", memory.BELADY_REFS, 3)["faults"]
    b4 = memory.simulate_paging("FIFO", memory.BELADY_REFS, 4)["faults"]
    emit(f"FIFO with 3 frames = {b3} faults, with 4 frames = {b4} faults")
    obs = [f"Classic string, 3 frames: FIFO={sweep['FIFO'][2]}, LRU={sweep['LRU'][2]}, OPT={sweep['OPT'][2]} faults (OPT is the lower bound).",
           f"Belady's anomaly: FIFO gives {b3} faults with 3 frames but {b4} with 4 frames - more memory, more faults."
           if b4 > b3 else "No Belady anomaly observed.",
           "Best partition strategy by processes placed: "
           + ", ".join(f"{s}-fit={a.allocated}" for s, a in allocs.items()) + "."]
    return obs


def analyse_deadlock(emit):
    emit("\n## 3. Deadlock handling\n")
    pids, av, mx, al = load_banker(os.path.join(DATA, "banker.json"))
    safe, seq, _ = deadlock.is_safe(av, mx, al)
    rows = [["Initial state", "SAFE" if safe else "UNSAFE", " -> ".join(pids[i] for i in seq)]]
    # one scenario per outcome (checked against a brute-force safety oracle)
    for pid, req in (("P2", [1, 0, 2]), ("P5", [4, 0, 0]), ("P1", [0, 3, 0]), ("P3", [7, 0, 0])):
        granted, msg, s = deadlock.request_resources(pids.index(pid), req, av, mx, al)
        rows.append([f"{pid} requests {req}", msg.split(':')[0], msg.split(': ', 1)[1]])
    det = load_json(os.path.join(DATA, "deadlock_detection.json"))
    for key in ("request_no_deadlock", "request_deadlock"):
        dead = deadlock.detect_deadlock(det["available"], det["allocation"], det[key])
        rows.append([f"Detection: {key}", "DEADLOCK" if dead else "NO DEADLOCK",
                     ", ".join(det["processes"][i] for i in dead) or "all processes can finish"])
    emit(reporting.table(["Scenario", "Result", "Detail"], rows))
    reporting.save_csv(os.path.join(OUT, "deadlock_results.csv"), ["scenario", "result", "detail"], rows)
    return ["Banker's algorithm grants only requests that keep the system safe; detection finds the "
            "circular wait among the processes listed above."]


def analyse_disk(emit):
    emit("\n## 4. Disk scheduling\n")
    head, size, reqs, direction = load_disk(os.path.join(DATA, "disk.json"))
    rng = random.Random(7)
    big = [rng.randrange(size) for _ in range(40)]
    sets = {"textbook (8 requests)": reqs, "random (40 requests)": big}
    rows, series = [], {a: [] for a in disk.ALGOS}
    for label, rq in sets.items():
        for r in disk.compare_all(head, size, rq, direction):
            rows.append([label, r["algo"], r["movement"], r["avg_seek"]])
            series[r["algo"]].append(r["movement"])
    emit(f"Head = {head}, cylinders = {size}, initial direction = {direction}")
    emit(reporting.table(["Request set", "Algorithm", "Head movement", "Avg seek"], rows))
    reporting.save_csv(os.path.join(OUT, "disk_results.csv"), ["set", "algorithm", "movement", "avg_seek"], rows)
    reporting.grouped_bar(list(sets), series, "Total head movement by algorithm", "Request set",
                          "Cylinders moved", os.path.join(CH, "disk_movement.png"))
    obs = []
    for i, label in enumerate(sets):
        best = min(series, key=lambda a: series[a][i])
        worst = max(series, key=lambda a: series[a][i])
        obs.append(f"{label}: least movement = {best} ({series[best][i]}), most = {worst} ({series[worst][i]}).")
    return obs


def run_full_analysis(emit=print):
    """Run every analysis; write outputs/analysis_summary.md. Returns list of observations."""
    os.makedirs(CH, exist_ok=True)
    log.info("full analysis started")
    obs = []
    for fn in (analyse_scheduling, analyse_memory, analyse_deadlock, analyse_disk):
        obs += fn(emit)
    emit("\n## Technical observations (generated from the results above)\n")
    for o in obs:
        emit(f"- {o}")
    emit(f"\nCharts saved in outputs/charts/ ({len(os.listdir(CH))} files); CSVs saved in outputs/.")
    log.info("full analysis finished, %d charts", len(os.listdir(CH)))
    return obs
