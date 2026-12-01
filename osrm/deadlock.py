"""Deadlock module: Banker's algorithm (avoidance) + deadlock detection."""
from .logger import log
from .validators import ValidationError


def need_matrix(mx, alloc):
    return [[m - a for m, a in zip(mr, ar)] for mr, ar in zip(mx, alloc)]


def is_safe(available, mx, alloc):
    """Safety algorithm. Returns (safe, sequence_of_indices, steps)."""
    need = need_matrix(mx, alloc)
    work, n = list(available), len(mx)
    finish, seq, steps = [False] * n, [], []
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not finish[i] and all(need[i][j] <= work[j] for j in range(len(work))):
                work = [w + a for w, a in zip(work, alloc[i])]
                finish[i] = True
                seq.append(i)
                steps.append((i, list(need[i]), list(work)))
                progress = True
    return all(finish), seq, steps


def check_sequence(available, mx, alloc, order):
    """Is this specific execution order a valid safe sequence?"""
    need, work = need_matrix(mx, alloc), list(available)
    for i in order:
        if any(need[i][j] > work[j] for j in range(len(work))):
            return False
        work = [w + a for w, a in zip(work, alloc[i])]
    return len(order) == len(mx)


def request_resources(pid_index, request, available, mx, alloc):
    """Resource-request algorithm. Returns (granted, message). Does not modify its inputs."""
    m = len(available)
    if len(request) != m:
        raise ValidationError(f"request needs {m} values, got {len(request)}")
    if any(r < 0 for r in request):
        raise ValidationError("request values cannot be negative")
    need = need_matrix(mx, alloc)[pid_index]
    if any(request[j] > need[j] for j in range(m)):
        msg = "DENIED: request exceeds the process's declared maximum claim"
    elif any(request[j] > available[j] for j in range(m)):
        msg = "WAIT: resources not currently available"
    else:
        new_av = [a - r for a, r in zip(available, request)]
        new_alloc = [row[:] for row in alloc]
        new_alloc[pid_index] = [a + r for a, r in zip(new_alloc[pid_index], request)]
        safe, seq, _ = is_safe(new_av, mx, new_alloc)
        if safe:
            log.info("request granted pid_index=%d %s", pid_index, request)
            return True, "GRANTED: system stays in a safe state", seq
        msg = "DENIED: granting would leave the system in an UNSAFE state"
    log.warning("request not granted pid_index=%d %s -> %s", pid_index, request, msg)
    return False, msg, []


def detect_deadlock(available, alloc, request):
    """Deadlock detection. Returns list of deadlocked process indices (empty = no deadlock)."""
    n, m = len(alloc), len(available)
    work = list(available)
    finish = [all(v == 0 for v in alloc[i]) for i in range(n)]
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not finish[i] and all(request[i][j] <= work[j] for j in range(m)):
                work = [w + a for w, a in zip(work, alloc[i])]
                finish[i] = True
                progress = True
    dead = [i for i in range(n) if not finish[i]]
    if dead:
        log.warning("deadlock detected among indices %s", dead)
    return dead
