#!/bin/sh
# Bounded PSS capability probe: read-only, after the strict window.
set -u
echo "PSS_BEGIN"
if [ -r /proc/self/smaps_rollup ]; then
  echo "PSS_SELF_HEAD $(head -n 3 /proc/self/smaps_rollup | tr '\n' '|')"
else
  echo "PSS_SELF_UNAVAILABLE"
fi
for role in chromium Xorg jwm; do
  pids=$(ps w 2>/dev/null | awk -v r="$role" 'index($0,r) && !/awk/ {print $1}' | head -n 6)
  echo "PSS_ROLE $role pids=$(echo $pids | tr ' ' ',')"
  for p in $pids; do
    f="/proc/$p/smaps_rollup"
    if [ -r "$f" ]; then
      line=$(grep '^Pss:' "$f" 2>/dev/null | head -n 1)
      echo "PSS_PID $p role=$role rollup=ok $line"
    else
      err=$(cat "$f" 2>&1 | head -n 1)
      echo "PSS_PID $p role=$role rollup=unreadable err=$err"
    fi
  done
done
echo "PSS_END"
