"""Storage module: disk-head scheduling (FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK)."""
from .logger import log
from .validators import ValidationError, validate_disk

ALGOS = ("FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK")


def _movement(head, path):
    total, pos = 0, head
    for c in path:
        total += abs(c - pos)
        pos = c
    return total


def _sstf(head, reqs):
    pending, path, pos = list(reqs), [], head
    while pending:
        nxt = min(pending, key=lambda r: (abs(r - pos), r))
        pending.remove(nxt)
        path.append(nxt)
        pos = nxt
    return path


def schedule(algo, head, size, requests, direction="left"):
    """Return dict(algo, path, movement, avg_seek). The path includes end-stops for SCAN/C-SCAN."""
    head, size, requests, direction = validate_disk(head, size, requests, direction)
    if algo not in ALGOS:
        raise ValidationError(f"algorithm must be one of {ALGOS}")
    left = sorted(r for r in requests if r < head)
    right = sorted(r for r in requests if r >= head)
    last = size - 1
    if algo == "FCFS":
        path = list(requests)
    elif algo == "SSTF":
        path = _sstf(head, requests)
    elif algo == "SCAN":
        path = (left[::-1] + [0] + right) if direction == "left" else (right + [last] + left[::-1])
        if direction == "left" and not right:
            path = left[::-1] + [0]
        if direction == "right" and not left:
            path = right + [last]
    elif algo == "C-SCAN":
        path = (left[::-1] + [0, last] + right[::-1]) if direction == "left" \
            else (right + [last, 0] + left)
    elif algo == "LOOK":
        path = (left[::-1] + right) if direction == "left" else (right + left[::-1])
    else:  # C-LOOK
        path = (left[::-1] + right[::-1]) if direction == "left" else (right + left)
    moved = _movement(head, path)
    log.info("disk %s head=%d dir=%s requests=%d movement=%d", algo, head, direction, len(requests), moved)
    return {"algo": algo, "path": path, "movement": moved,
            "avg_seek": round(moved / len(requests), 2)}


def compare_all(head, size, requests, direction="left"):
    return [schedule(a, head, size, requests, direction) for a in ALGOS]
