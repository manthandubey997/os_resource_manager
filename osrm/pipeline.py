"""Integrated pipeline: ONE workload flows through scheduler -> memory -> deadlock -> disk -> report.

   processes.csv --> scheduler --(CPU order / Gantt)--> memory (page references)
                          |                                   |
                          +--(execution order)--> deadlock (is the order safe?)
                          +--(completion order)-> disk (I/O requests = process cylinders)
"""
import json
import os

from . import bashbridge, deadlock, disk, memory, reporting, scheduler
from .logger import ROOT, log
from .validators import ValidationError, load_banker, load_disk, load_memory_config, load_processes

DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "outputs")
DEFAULT_PROCS = os.path.join(DATA, "processes.csv")


def _h(emit, title):
    emit("\n" + "=" * 78)
    emit(f" {title}")
    emit("=" * 78)


def run_pipeline(proc_path=DEFAULT_PROCS, quantum=3, emit=print, save=True):
    summary = {}
    log.info("pipeline started: %s", proc_path)

    # ---------------------------------------------------------------- 0. host (Bash)
    _h(emit, "STAGE 0  Host snapshot (Bash: scripts/sysinfo.sh)")
    try:
        host = bashbridge.host_stats()
        emit(f"Host {host.get('host')} | {host.get('cpus')} CPU cores | "
             f"{host.get('mem_total_mb')} MB RAM | disk {host.get('disk_used_pct')}% used")
        summary["host"] = host
    except bashbridge.BashError as e:
        emit(f"[warning] Bash snapshot skipped: {e}")
        log.warning("host snapshot skipped: %s", e)

    procs = load_processes(proc_path)
    mem_cfg = load_memory_config(os.path.join(DATA, "memory.json"))
    emit(f"\nWorkload: {os.path.basename(proc_path)} ({len(procs)} processes)")
    emit(reporting.table(["PID", "Arrival", "Burst", "Priority", "Mem KB", "Disk cyl"],
                         [[p.pid, p.arrival, p.burst, p.priority, p.mem_kb, p.cylinder] for p in procs]))

    # ---------------------------------------------------------------- 1. scheduling
    _h(emit, "STAGE 1  Process scheduling")
    results = {a: scheduler.run_algorithm(a, procs, quantum) for a in scheduler.ALGORITHMS}
    emit(reporting.table(
        ["Algorithm", "Avg wait", "Avg TAT", "Avg resp", "CPU %", "Ctx sw"],
        [[a, r.metrics["avg_waiting"], r.metrics["avg_turnaround"], r.metrics["avg_response"],
          r.metrics["cpu_util"], r.metrics["context_switches"]] for a, r in results.items()]))
    best = min(results.values(), key=lambda r: (r.metrics["avg_waiting"], r.metrics["avg_turnaround"]))
    emit(f"\nSelected for the rest of the pipeline: {best.name} (lowest average waiting time)")
    emit(reporting.render_gantt(best.gantt))
    summary["scheduler"] = {"selected": best.name, **best.metrics}
    order = scheduler.execution_order(best)

    # ---------------------------------------------------------------- 2. memory
    _h(emit, "STAGE 2  Memory management")
    reqs = [(p.pid, p.mem_kb) for p in procs]
    allocs = {s: memory.allocate_partitions(s, mem_cfg["partitions"], reqs) for s in memory.STRATEGIES}
    emit(f"Partitions (KB): {mem_cfg['partitions']}")
    emit(reporting.table(
        ["Strategy", "Placed", "Failed", "Internal frag KB", "Util %"],
        [[f"{s}-fit", f"{a.allocated}/{len(reqs)}", ",".join(a.failed) or "-", a.internal_frag, a.utilization]
         for s, a in allocs.items()]))
    refs = memory.build_reference_string(best.gantt, procs, mem_cfg["page_kb"])
    emit(f"\nPage-reference string built from the {best.name} schedule "
         f"({len(refs)} references, {mem_cfg['page_kb']} KB pages), {mem_cfg['frames']} frames:")
    pg = {a: memory.simulate_paging(a, refs, mem_cfg["frames"]) for a in memory.PAGING_ALGOS}
    emit(reporting.table(["Algorithm", "Page faults", "Hits", "Fault rate %"],
                         [[a, r["faults"], r["hits"], r["fault_rate"]] for a, r in pg.items()]))
    summary["memory"] = {"partition": {s: {"placed": a.allocated, "internal_frag_kb": a.internal_frag}
                                       for s, a in allocs.items()},
                         "paging": {a: r["faults"] for a, r in pg.items()}}

    # ---------------------------------------------------------------- 3. deadlock
    _h(emit, "STAGE 3  Deadlock handling (Banker's algorithm)")
    try:
        pids, available, mx, alloc = load_banker(os.path.join(DATA, "banker.json"))
        if pids != [p.pid for p in procs]:
            emit("[skipped] banker.json process ids differ from the workload")
        else:
            safe, seq, _ = deadlock.is_safe(available, mx, alloc)
            emit(f"System state: {'SAFE' if safe else 'UNSAFE'}"
                 + (f"   safe sequence: {' -> '.join(pids[i] for i in seq)}" if safe else ""))
            idx = [pids.index(p) for p in order]
            ok = deadlock.check_sequence(available, mx, alloc, idx)
            emit(f"CPU order {' -> '.join(order)} is "
                 f"{'also a valid safe sequence' if ok else 'NOT a safe resource sequence'}")
            summary["deadlock"] = {"safe": safe, "safe_sequence": [pids[i] for i in seq],
                                   "cpu_order_is_safe": ok}
    except ValidationError as e:
        emit(f"[skipped] {e}")

    # ---------------------------------------------------------------- 4. disk
    _h(emit, "STAGE 4  Storage / disk scheduling")
    head, size, _, direction = load_disk(os.path.join(DATA, "disk.json"))
    by_finish = sorted(best.procs, key=lambda p: (p.finish, p.pid))
    io_requests = [p.cylinder for p in by_finish]
    emit(f"I/O requests (cylinders, in process completion order): {io_requests}")
    emit(f"Head starts at {head}, disk has {size} cylinders, direction: {direction}")
    dres = disk.compare_all(head, size, io_requests, direction)
    emit(reporting.table(["Algorithm", "Total head movement", "Avg seek"],
                         [[d["algo"], d["movement"], d["avg_seek"]] for d in dres]))
    best_disk = min(dres, key=lambda d: d["movement"])
    emit(f"Least head movement: {best_disk['algo']} ({best_disk['movement']} cylinders)")
    summary["disk"] = {d["algo"]: d["movement"] for d in dres}

    # ---------------------------------------------------------------- 5. report
    _h(emit, "STAGE 5  Final report")
    emit(f"CPU      : {best.name}, avg wait {best.metrics['avg_waiting']}, "
         f"avg turnaround {best.metrics['avg_turnaround']}")
    emit(f"Memory   : best partition strategy places "
         f"{max(a.allocated for a in allocs.values())}/{len(reqs)} processes; "
         f"fewest page faults = {min(r['faults'] for r in pg.values())} ({min(pg, key=lambda a: pg[a]['faults'])})")
    emit(f"Deadlock : {'safe state' if summary.get('deadlock', {}).get('safe') else 'see stage 3'}")
    emit(f"Disk     : {best_disk['algo']} with {best_disk['movement']} cylinders of head movement")
    if save:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "pipeline_summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        reporting.gantt_chart(best.gantt, f"Pipeline schedule ({best.name})",
                              os.path.join(OUT, "charts", "pipeline_gantt.png"))
        emit("\nSaved: outputs/pipeline_summary.json, outputs/charts/pipeline_gantt.png")
    log.info("pipeline finished")
    return summary
