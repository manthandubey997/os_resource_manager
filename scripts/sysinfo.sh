#!/usr/bin/env bash
# sysinfo.sh - host snapshot used by the Python app.
#   ./sysinfo.sh         human readable
#   ./sysinfo.sh --kv    key=value lines (parsed by osrm/bashbridge.py)
set -u
mode="${1:-pretty}"

host=$(hostname 2>/dev/null || echo unknown)
cpus=$(nproc 2>/dev/null || echo 1)
load=$(cut -d' ' -f1 /proc/loadavg 2>/dev/null || echo 0)
if command -v free >/dev/null 2>&1; then
  read -r mem_total mem_used mem_free < <(free -m | awk '/^Mem:/ {print $2, $3, $4}')
else
  mem_total=0; mem_used=0; mem_free=0
fi
disk_pct=$(df -P / 2>/dev/null | awk 'NR==2 {gsub("%","",$5); print $5}')
disk_pct=${disk_pct:-0}

if [ "$mode" = "--kv" ]; then
  echo "host=$host"
  echo "cpus=$cpus"
  echo "load1=$load"
  echo "mem_total_mb=$mem_total"
  echo "mem_used_mb=$mem_used"
  echo "mem_free_mb=$mem_free"
  echo "disk_used_pct=$disk_pct"
  exit 0
fi

echo "Host            : $host"
echo "CPU cores       : $cpus   (load avg 1m: $load)"
echo "Memory (MB)     : total=$mem_total used=$mem_used free=$mem_free"
echo "Root disk used  : ${disk_pct}%"
echo "Top 5 processes by memory:"
ps -eo pid,comm,%cpu,%mem --sort=-%mem 2>/dev/null | head -6 || ps aux | head -6
