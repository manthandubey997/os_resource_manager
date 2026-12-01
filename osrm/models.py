"""Shared data structures used by every module (one workload flows through all of them)."""
from dataclasses import dataclass


@dataclass
class Process:
    pid: str
    arrival: int
    burst: int
    priority: int = 0      # lower number = higher priority
    mem_kb: int = 1        # memory requested (used by the memory module)
    cylinder: int = 0      # disk cylinder of its I/O request (used by the disk module)
    # filled in by the scheduler
    remaining: int = 0
    start: int = -1
    finish: int = 0
