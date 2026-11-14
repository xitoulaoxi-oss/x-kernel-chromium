#!/bin/sh
# PSS interface check: rollup first, then smaps fallback; self plus live roles.
set -u
echo "PSS2_BEGIN"
probe_one() {
  pid=$1; role=$2
  if [ -f "/proc/$pid/smaps_rollup" ]; then
    line=$(grep '^Pss:' "/proc/$pid/smaps_rollup" 2>/dev/null | head -n 1)
    echo "PSS2 pid=$pid role=$role iface=rollup $line"
  elif [ -f "/proc/$pid/smaps" ]; then
    awk -v pid="$pid" -v role="$role" '/^Pss:/{s+=$2;n++} END{printf "PSS2 pid=%s role=%s iface=smaps pss_kb=%d maps=%d\n", pid, role, s, n}' "/proc/$pid/smaps"
  else
    echo "PSS2 pid=$pid role=$role iface=none errno=ENOENT"
  fi
}
probe_one $$ self
for role in chromium Xorg jwm; do
  pids=$(ps w 2>/dev/null | awk -v r="$role" 'index($0,r) && !/awk/ {print $1}' | head -n 6)
  echo "PSS2_ROLE role=$role pids=$(echo $pids | tr ' ' ',')"
  for p in $pids; do probe_one "$p" "$role"; done
done
echo "PSS2_END"
