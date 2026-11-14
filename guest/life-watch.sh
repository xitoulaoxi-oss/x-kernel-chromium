#!/bin/sh
# Browser/Xorg/JWM lifecycle observer: every 5 s records which of these PIDs are
# alive; each new PID is stat'ed once for field 22 (starttime) and its cmdline
# role, so continuity is PID+starttime, not a process count.
set -u
LOG=/tmp/xk-life.log
SEEN=/tmp/xk-life-seen
if [ "${1:-}" = "--loop" ]; then
  DUR=${2:-2400}
  : > "$LOG"; : > "$SEEN"
  echo "LIFESTART epoch=$(date +%s.%N)" >> "$LOG"
  END=$(( $(date +%s) + DUR ))
  while [ "$(date +%s)" -lt "$END" ]; do
    t=$(date +%s.%N)
    alive=""
    for p in /proc/[0-9]*; do
      pid=${p#/proc/}
      comm=$(cat "$p/comm" 2>/dev/null) || continue
      case "$comm" in chromium|Xorg|jwm) ;; *) continue;; esac
      alive="$alive $pid:$comm"
      if ! grep -qx "$pid" "$SEEN" 2>/dev/null; then
        echo "$pid" >> "$SEEN"
        st=$(awk '{print $22}' "$p/stat" 2>/dev/null)
        pp=$(awk '{print $4}' "$p/stat" 2>/dev/null)
        cmd=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
        typ=other
        case "$cmd" in *--type=renderer*) typ=renderer;; *--type=zygote*) typ=zygote;; *--type=utility*) typ=utility;; *--type=gpu-process*) typ=gpu;; esac
        echo "NEW t=$t pid=$pid comm=$comm ppid=$pp start=$st type=$typ" >> "$LOG"
      fi
    done
    echo "ALIVE t=$t pids=$alive" >> "$LOG"
    sleep 5
  done
  echo "LIFEEND epoch=$(date +%s.%N)" >> "$LOG"
  exit 0
fi
if [ "${1:-}" = "--report" ]; then
  awk '
    /^NEW/ {new++}
    /^ALIVE/ {n++; split($0,a,"pids="); if (a[2] != last) {changes++; last=a[2]}}
    END {printf "LIFEREPORT alive_samples=%d new_pids=%d pid_set_changes=%d\n", n, new, changes}
  ' "$LOG"
  exit 0
fi
setsid sh /tmp/xk-life-watch.sh --loop "${1:-2400}" >/dev/null 2>&1 &
echo "LIFE_WATCH_STARTED"
