"""Bash integration: the Python app calls shell scripts (no shell=True, args passed as a list)."""
import os
import shutil
import subprocess

from .logger import ROOT, log

SCRIPTS = os.path.join(ROOT, "scripts")


class BashError(RuntimeError):
    """Bash is missing, the script failed, or it timed out."""


def run_script(name, *args, timeout=20):
    bash = shutil.which("bash")
    if not bash:
        raise BashError("bash is not available on this system")
    path = os.path.join(SCRIPTS, name)
    if not os.path.isfile(path):
        raise BashError(f"script not found: {name}")
    try:
        cp = subprocess.run([bash, path, *map(str, args)], capture_output=True, text=True,
                            timeout=timeout, cwd=ROOT)
    except subprocess.TimeoutExpired:
        log.error("bash %s timed out", name)
        raise BashError(f"{name} timed out after {timeout}s") from None
    except OSError as e:
        raise BashError(f"could not run {name}: {e}") from None
    if cp.returncode != 0:
        log.error("bash %s exited %d: %s", name, cp.returncode, cp.stderr.strip())
        raise BashError(f"{name} failed (exit {cp.returncode}): {cp.stderr.strip() or 'no details'}")
    log.info("bash %s %s ok", name, " ".join(map(str, args)))
    return cp.stdout


def host_stats():
    """Run sysinfo.sh --kv and parse it into a dict of host facts."""
    stats = {}
    for line in run_script("sysinfo.sh", "--kv").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            stats[k.strip()] = v.strip()
    return stats


def preflight():
    """Run preflight.sh; returns (ok, text)."""
    try:
        return True, run_script("preflight.sh")
    except BashError as e:
        return False, str(e)
