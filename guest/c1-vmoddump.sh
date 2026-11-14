#!/bin/sh
# Guest perf part 6c: publish browser-log lines that name a renderer or a child
# launch, plus the first stderr timestamp per pid.
set -u
L=/tmp/perf.log
M=/tmp/perf.marks
i=0
while [ "$i" -lt 100 ]; do
  [ -r "$M" ] && grep -q '^done=1' "$M" 2>/dev/null && break
  i=$((i+1)); sleep 1
done
echo "VMODDUMP-WAIT=$i"
echo "VMODDUMP-BEGIN bytes=$(wc -c < "$L" 2>/dev/null || echo 0)"
grep -n -i -E 'renderer|zygote|child process|child_process' "$L" 2>/dev/null | head -30
echo "--- first-per-pid ---"
sed -n 's/^\[\([0-9]*\):[0-9]*:\([0-9]*\/[0-9.]*\):.*/\1 \2/p' "$L" 2>/dev/null | awk '!seen[$1]++' | head -12
echo "VMODDUMP-END"
