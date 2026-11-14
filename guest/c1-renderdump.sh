#!/bin/sh
# Guest perf part 6b: publish the wrapper's renderer-creation lines and the
# first stderr timestamp seen per pid, so the wrapper pid can be tied to the
# renderer pid the 1 Hz monitor found.
set -u
L=/tmp/perf.log
M=/tmp/perf.marks
i=0
while [ "$i" -lt 100 ]; do
  [ -r "$M" ] && grep -q '^done=1' "$M" 2>/dev/null && break
  i=$((i+1)); sleep 1
done
echo "RENDERDUMP-WAIT=$i"
echo "RENDERDUMP-BEGIN bytes=$(wc -c < "$L" 2>/dev/null || echo 0)"
grep -n 'RENDER-WRAP' "$L" 2>/dev/null | head -8
echo "--- first-per-pid ---"
sed -n 's/^\[\([0-9]*\):[0-9]*:\([0-9]*\/[0-9.]*\):.*/\1 \2/p' "$L" 2>/dev/null | awk '!seen[$1]++' | head -12
echo "RENDERDUMP-END"
