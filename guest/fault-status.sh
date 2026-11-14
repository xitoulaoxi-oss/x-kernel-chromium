#!/bin/sh
# Read-only status for the process a previous fault-renderer.sh stop/crash
# selected.  Kept as a short uploaded script so a -Key step needs no quoted
# semicolons and can always return its own completion marker.
#
# Why /proc/<pid>/stat: this kernel does not always expose /proc/<pid>/status
# for a stopped task (the -r test can fail), but stat's third field is the state
# letter and it is the field that proves T (stopped) vs S (sleeping).
set -u
p=$(cat /tmp/xk-fault-pid 2>/dev/null || true)
echo "FAULT_PID=${p:-none}"
if [ -n "$p" ]; then
  for f in stat statm cmdline; do
    if [ -r "/proc/$p/$f" ]; then
      echo "FAULT_READABLE=$f"
    else
      echo "FAULT_UNREADABLE=$f"
    fi
  done
  if [ -r "/proc/$p/stat" ]; then
    set -- $(cat "/proc/$p/stat" 2>/dev/null)
    echo "FAULT_STATE=${3:-unknown}"
  fi
  if [ -r "/proc/$p/status" ]; then
    grep -E '^(Name|State|Threads|PPid):' "/proc/$p/status" 2>/dev/null || true
  fi
fi
if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo ALIVE; else echo GONE; fi
echo FAULT-STATUS-END
