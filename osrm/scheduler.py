"""CPU scheduling module: FCFS, SJF, SRTF, Round Robin, Priority."""
from collections import deque
from dataclasses import dataclass, replace

from .logger import log
from .validators import ValidationError, check_unique


@dataclass
class SchedResult:
    name: str
    procs: list      # finished Process objects (with start/finish filled in)
    gantt: list      # [(pid_or_IDLE, start, end), ...]
    metrics: dict


def _clone(procs):
    return [replace(p, remaining=p.burst, start=-1, finish=0) for p in procs]


def _append(gantt, pid, start, end):
    """Add a Gantt slice, merging with the previous one if it is the same process."""
    if gantt and gantt[-1][0] == pid and gantt[-1][2] == start:
        gantt[-1] = (pid, gantt[-1][1], end)
    else:
        gantt.append((pid, start, end))


def _nonpreemptive(procs, key):
    pending = _clone(procs)
    done, gantt, time = [], [], 0
    while pending:
        ready = [p for p in pending if p.arrival <= time]
        if not ready:
            nxt = min(p.arrival for p in pending)
            _append(gantt, "IDLE", time, nxt)
            time = nxt
            continue
        p = min(ready, key=key)
        p.start = time
        time += p.burst
        p.finish = time
        _append(gantt, p.pid, p.start, time)
        pending.remove(p)
        done.append(p)
    return done, gantt


def fcfs(procs, quantum=None):
    return _nonpreemptive(procs, lambda p: (p.arrival, p.pid))


def sjf(procs, quantum=None):
    return _nonpreemptive(procs, lambda p: (p.burst, p.arrival, p.pid))


def priority(procs, quantum=None):
    return _nonpreemptive(procs, lambda p: (p.priority, p.arrival, p.pid))


def srtf(procs, quantum=None):
    ps, gantt, time, left = _clone(procs), [], 0, len(procs)
    while left:
        ready = [p for p in ps if p.arrival <= time and p.remaining > 0]
        if not ready:
            nxt = min(p.arrival for p in ps if p.remaining > 0)
            _append(gantt, "IDLE", time, nxt)
            time = nxt
            continue
        p = min(ready, key=lambda p: (p.remaining, p.arrival, p.pid))
        if p.start < 0:
            p.start = time
        _append(gantt, p.pid, time, time + 1)
        p.remaining -= 1
        time += 1
        if p.remaining == 0:
            p.finish = time
            left -= 1
    return ps, gantt


def round_robin(procs, quantum=3):
    if not isinstance(quantum, int) or quantum < 1:
        raise ValidationError(f"time quantum must be an integer >= 1, got {quantum!r}")
    ps = sorted(_clone(procs), key=lambda p: (p.arrival, p.pid))
    queue, gantt, time, i, done, n = deque(), [], 0, 0, 0, len(ps)
    while done < n:
        while i < n and ps[i].arrival <= time:
            queue.append(ps[i]); i += 1
        if not queue:
            nxt = ps[i].arrival
            _append(gantt, "IDLE", time, nxt)
            time = nxt
            continue
        p = queue.popleft()
        if p.start < 0:
            p.start = time
        run = min(quantum, p.remaining)
        _append(gantt, p.pid, time, time + run)
        time += run
        p.remaining -= run
        while i < n and ps[i].arrival <= time:      # arrivals during the slice enter first
            queue.append(ps[i]); i += 1
        if p.remaining > 0:
            queue.append(p)
        else:
            p.finish = time
            done += 1
    return ps, gantt


ALGORITHMS = {"FCFS": fcfs, "SJF": sjf, "SRTF": srtf, "RR": round_robin, "Priority": priority}


def compute_metrics(procs, gantt):
    n = len(procs)
    wt = [p.finish - p.arrival - p.burst for p in procs]
    tat = [p.finish - p.arrival for p in procs]
    rt = [p.start - p.arrival for p in procs]
    span = max(p.finish for p in procs) - min(p.arrival for p in procs)
    busy = sum(p.burst for p in procs)
    slices = [g for g in gantt if g[0] != "IDLE"]
    switches = sum(1 for a, b in zip(slices, slices[1:]) if a[0] != b[0])
    return {
        "avg_waiting": round(sum(wt) / n, 2),
        "avg_turnaround": round(sum(tat) / n, 2),
        "avg_response": round(sum(rt) / n, 2),
        "cpu_util": round(100 * busy / span, 1),
        "throughput": round(n / span, 3),
        "context_switches": switches,
        "makespan": span,
    }


def run_algorithm(name, procs, quantum=3):
    if name not in ALGORITHMS:
        raise ValidationError(f"Unknown algorithm {name!r}; choose from {', '.join(ALGORITHMS)}")
    if not procs:
        raise ValidationError("No processes to schedule")
    check_unique(procs)
    done, gantt = ALGORITHMS[name](procs, quantum)
    done.sort(key=lambda p: p.pid)
    res = SchedResult(name, done, gantt, compute_metrics(done, gantt))
    label = f"{name}(q={quantum})" if name == "RR" else name
    log.info("scheduled %d processes with %s: avg_wait=%s avg_tat=%s",
             len(procs), label, res.metrics["avg_waiting"], res.metrics["avg_turnaround"])
    return res


def execution_order(result):
    """Process ids in order of first CPU access."""
    seen = []
    for pid, _, _ in result.gantt:
        if pid != "IDLE" and pid not in seen:
            seen.append(pid)
    return seen
