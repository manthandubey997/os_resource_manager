"""Memory module: contiguous partition allocation + page replacement (FIFO / LRU / Optimal)."""
import math
import random
from collections import deque
from dataclasses import dataclass

from .logger import log
from .validators import ValidationError

BELADY_REFS = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
STRATEGIES = ("first", "best", "worst")
PAGING_ALGOS = ("FIFO", "LRU", "OPT")


# --------------------------------------------------------------------------- partitions
@dataclass
class AllocResult:
    strategy: str
    partitions: list
    assignment: dict          # pid -> partition index or None
    sizes: dict               # pid -> requested KB
    internal_frag: int        # KB wasted inside used partitions
    free_kb: int              # KB in partitions left completely unused
    failed: list              # pids that could not be placed

    @property
    def allocated(self):
        return len(self.assignment) - len(self.failed)

    @property
    def utilization(self):
        used = sum(self.sizes[p] for p, i in self.assignment.items() if i is not None)
        return round(100 * used / sum(self.partitions), 1)


def allocate_partitions(strategy, partitions, requests):
    """Fixed partitions, one process per partition. requests = [(pid, size_kb), ...]."""
    if strategy not in STRATEGIES:
        raise ValidationError(f"strategy must be one of {STRATEGIES}")
    if not partitions or any(p < 1 for p in partitions):
        raise ValidationError("partitions must be a non-empty list of positive sizes")
    if not requests or any(s < 1 for _, s in requests):
        raise ValidationError("requests must be a non-empty list of positive sizes")
    used = [None] * len(partitions)
    assignment, sizes = {}, dict(requests)
    for pid, size in requests:
        fits = [i for i, s in enumerate(partitions) if used[i] is None and s >= size]
        if not fits:
            assignment[pid] = None
            continue
        if strategy == "first":
            i = fits[0]
        elif strategy == "best":
            i = min(fits, key=lambda k: (partitions[k], k))
        else:
            i = max(fits, key=lambda k: (partitions[k], -k))
        used[i] = pid
        assignment[pid] = i
    internal = sum(partitions[i] - sizes[p] for p, i in assignment.items() if i is not None)
    free = sum(s for s, u in zip(partitions, used) if u is None)
    failed = [p for p, i in assignment.items() if i is None]
    log.info("%s-fit: %d/%d placed, internal_frag=%dKB, free=%dKB",
             strategy, len(assignment) - len(failed), len(assignment), internal, free)
    return AllocResult(strategy, list(partitions), assignment, sizes, internal, free, failed)


# --------------------------------------------------------------------------- paging
def simulate_paging(algo, refs, frames):
    """Return dict(faults, hits, fault_rate, trace). trace rows: (step, page, frames, hit, victim)."""
    if algo not in PAGING_ALGOS:
        raise ValidationError(f"algorithm must be one of {PAGING_ALGOS}")
    if not isinstance(frames, int) or frames < 1:
        raise ValidationError(f"frame count must be an integer >= 1, got {frames!r}")
    if not refs:
        raise ValidationError("reference string cannot be empty")
    memory, order, last_used, trace, faults = [], deque(), {}, [], 0
    for step, page in enumerate(refs):
        hit, victim = page in memory, None
        if not hit:
            faults += 1
            if len(memory) == frames:
                if algo == "FIFO":
                    victim = order.popleft()
                elif algo == "LRU":
                    victim = min(memory, key=lambda p: last_used[p])
                else:   # OPT: evict the page used farthest in the future (never used = infinity)
                    future = refs[step + 1:]
                    victim = max(memory, key=lambda p: future.index(p) if p in future else math.inf)
                memory[memory.index(victim)] = page
            else:
                memory.append(page)
            if algo == "FIFO":
                order.append(page)
        last_used[page] = step
        trace.append((step + 1, page, list(memory), hit, victim))
    n = len(refs)
    log.info("paging %s frames=%d refs=%d faults=%d", algo, frames, n, faults)
    return {"algo": algo, "frames": frames, "faults": faults, "hits": n - faults,
            "fault_rate": round(100 * faults / n, 1), "trace": trace}


def build_reference_string(gantt, procs, page_kb=64, seed=42):
    """Turn a CPU schedule into a page-reference string (links scheduler -> memory).

    Each CPU time unit of process P touches one of P's pages. 70% of the time it
    re-uses the previous page (locality of reference), otherwise a random page.
    """
    if page_kb < 1:
        raise ValidationError("page size must be >= 1 KB")
    rng = random.Random(seed)
    pages = {p.pid: max(1, math.ceil(p.mem_kb / page_kb)) for p in procs}
    last, refs = {}, []
    for pid, start, end in gantt:
        if pid == "IDLE":
            continue
        for _ in range(end - start):
            if pid in last and rng.random() < 0.7:
                idx = last[pid]
            else:
                idx = rng.randrange(pages[pid])
            last[pid] = idx
            refs.append(f"{pid}:{idx}")
    return refs
