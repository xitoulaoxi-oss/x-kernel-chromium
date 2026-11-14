#!/bin/sh
# Guest perf part 6d: publish the marker's and the renderer's creation
# timestamps (procfs stat field 22, USER_HZ ticks since boot).
set -u
M=/tmp/perf.marks
i=0
while [ "$i" -lt 100 ]; do
  [ -r "$M" ] && grep -q '^done=1' "$M" 2>/dev/null && break
  i=$((i+1)); sleep 1
done
mp=; m22=
if [ -r /tmp/perf.marker ]; then
  read -r mp m22 < /tmp/perf.marker
fi
rp=$(sed -n 's/^renderer_pid=//p' "$M" 2>/dev/null | head -1)
r22=$(sed -n 's/^renderer_start22=//p' "$M" 2>/dev/null | head -1)
echo "STAT22DUMP-WAIT=$i"
echo "marker_pid=$mp marker22=$m22"
echo "renderer_pid_dump=$rp renderer22=$r22"
case "$m22:$r22" in
  :*|*:|*[!0-9:]*) echo "STAT22DUMP_ERROR=missing_or_invalid_timestamp"; exit 2 ;;
esac
echo "delta_ticks=$((r22 - m22))"
echo "STAT22DUMP-END"
