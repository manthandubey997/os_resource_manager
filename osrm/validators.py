"""Input validation + file loaders. Every bad input raises ValidationError with a clear message."""
import csv
import json
import os

from .models import Process


class ValidationError(ValueError):
    """Raised for any invalid user or file input."""


def parse_int(value, name, lo=None, hi=None):
    try:
        v = int(str(value).strip())
    except (ValueError, TypeError):
        raise ValidationError(f"{name} must be a whole number, got {value!r}") from None
    if lo is not None and v < lo:
        raise ValidationError(f"{name} must be >= {lo}, got {v}")
    if hi is not None and v > hi:
        raise ValidationError(f"{name} must be <= {hi}, got {v}")
    return v


def parse_int_list(text, name, lo=None, hi=None, allow_empty=False):
    tokens = str(text).replace(",", " ").split()
    if not tokens and not allow_empty:
        raise ValidationError(f"{name} cannot be empty")
    return [parse_int(t, f"{name}[{i}]", lo, hi) for i, t in enumerate(tokens)]


def _require_file(path):
    if not path or not os.path.isfile(path):
        raise ValidationError(f"File not found: {path!r}")


# --------------------------------------------------------------------------- processes
PROCESS_COLUMNS = ["pid", "arrival", "burst", "priority", "mem_kb", "cylinder"]


def make_process(pid, arrival, burst, priority=0, mem_kb=1, cylinder=0):
    pid = (pid or "").strip()
    if not pid:
        raise ValidationError("pid cannot be empty")
    return Process(
        pid=pid,
        arrival=parse_int(arrival, "arrival", 0, 10_000),
        burst=parse_int(burst, "burst", 1, 1_000),
        priority=parse_int(priority, "priority", 0, 100),
        mem_kb=parse_int(mem_kb, "mem_kb", 1, 1_000_000),
        cylinder=parse_int(cylinder, "cylinder", 0, 1_000_000),
    )


def check_unique(procs):
    seen = set()
    for p in procs:
        if p.pid in seen:
            raise ValidationError(f"Duplicate process id {p.pid!r}")
        seen.add(p.pid)


def load_processes(path):
    _require_file(path)
    name = os.path.basename(path)
    procs = []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            missing = [c for c in PROCESS_COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise ValidationError(f"{name}: missing column(s): {', '.join(missing)}")
            for line_no, row in enumerate(reader, start=2):
                try:
                    procs.append(make_process(*(row[c] for c in PROCESS_COLUMNS)))
                except ValidationError as e:
                    raise ValidationError(f"{name} line {line_no}: {e}") from None
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ValidationError(f"Cannot read {name}: {e}") from None
    if not procs:
        raise ValidationError(f"{name} contains no processes")
    check_unique(procs)
    return procs


# --------------------------------------------------------------------------- memory
def load_page_refs(path):
    _require_file(path)
    with open(path, encoding="utf-8") as f:
        return parse_int_list(f.read(), "page reference", lo=0)


def load_json(path):
    _require_file(path)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ValidationError(f"{os.path.basename(path)} is not valid JSON: {e}") from None


def load_memory_config(path):
    data = load_json(path)
    try:
        partitions = parse_int_list(" ".join(map(str, data["partitions"])), "partition", lo=1)
        page_kb = parse_int(data.get("page_kb", 64), "page_kb", 1)
        frames = parse_int(data.get("frames", 4), "frames", 1, 1000)
    except KeyError as e:
        raise ValidationError(f"memory config missing key {e}") from None
    return {"partitions": partitions, "page_kb": page_kb, "frames": frames}


# --------------------------------------------------------------------------- deadlock
def validate_matrix(m, name, rows=None, cols=None):
    if not isinstance(m, list) or not m:
        raise ValidationError(f"{name} must be a non-empty list of rows")
    if rows is not None and len(m) != rows:
        raise ValidationError(f"{name} must have {rows} rows, has {len(m)}")
    width = cols if cols is not None else len(m[0]) if isinstance(m[0], list) else 0
    out = []
    for i, row in enumerate(m):
        if not isinstance(row, list) or len(row) != width or width == 0:
            raise ValidationError(f"{name} row {i} must have {width} values")
        out.append([parse_int(v, f"{name}[{i}]", lo=0) for v in row])
    return out


def validate_banker(data):
    """Return (pids, available, max_claim, allocation) after full consistency checks."""
    try:
        available = parse_int_list(" ".join(map(str, data["available"])), "available", lo=0)
        mx = validate_matrix(data["max"], "max", cols=len(available))
        alloc = validate_matrix(data["allocation"], "allocation", rows=len(mx), cols=len(available))
    except KeyError as e:
        raise ValidationError(f"banker data missing key {e}") from None
    pids = data.get("processes") or [f"P{i}" for i in range(len(mx))]
    if len(pids) != len(mx):
        raise ValidationError("'processes' length must match matrix rows")
    for i in range(len(mx)):
        for j in range(len(available)):
            if alloc[i][j] > mx[i][j]:
                raise ValidationError(f"allocation exceeds max for {pids[i]} resource {j}")
    return list(pids), available, mx, alloc


def load_banker(path):
    return validate_banker(load_json(path))


# --------------------------------------------------------------------------- disk
def validate_disk(head, size, requests, direction="left"):
    size = parse_int(size, "disk size", 2, 1_000_000)
    head = parse_int(head, "head position", 0, size - 1)
    if not requests:
        raise ValidationError("request list cannot be empty")
    requests = [parse_int(r, f"request[{i}]", 0, size - 1) for i, r in enumerate(requests)]
    if direction not in ("left", "right"):
        raise ValidationError("direction must be 'left' or 'right'")
    return head, size, requests, direction


def load_disk(path):
    d = load_json(path)
    try:
        return validate_disk(d["head"], d["disk_size"], d["requests"], d.get("direction", "left"))
    except KeyError as e:
        raise ValidationError(f"disk config missing key {e}") from None
