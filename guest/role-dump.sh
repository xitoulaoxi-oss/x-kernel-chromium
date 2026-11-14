#!/bin/sh
# Guest-side identity snapshot taken right after the independent Chromium role
# query: marker plus every chromium process's PID, parent, creation tick and
# --type role.  The host joins this with browser-processes.json by PID.
set -u
echo ROLE-DUMP-BEGIN
if [ -r /tmp/perf.marker ]; then
  cat /tmp/perf.marker
else
  echo NO_MARKER
fi
for p in /proc/[0-9]*; do
  pid=${p#/proc/}
  comm=$(cat "$p/comm" 2>/dev/null) || continue
  [ "$comm" = "chromium" ] || continue
  st=$(awk '{print $22}' "$p/stat" 2>/dev/null)
  pp=$(awk '{print $4}' "$p/stat" 2>/dev/null)
  cmd=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  typ=other
  case "$cmd" in *--type=renderer*) typ=renderer;; *--type=zygote*) typ=zygote;; *--type=utility*) typ=utility;; *--type=gpu-process*) typ=gpu;; esac
  echo "PROC pid=$pid ppid=$pp start=$st type=$typ"
done
echo ROLE-DUMP-END
