#!/bin/sh
# Guest perf part 6: publish the browser's own stderr lines that identify the
# renderer process, so a creation event can come from the browser instead of a
# 1 Hz poll.  Read-only: it never changes the log or the running browser.
set -u
L=/tmp/perf.log
M=/tmp/perf.marks
i=0
while [ "$i" -lt 100 ]; do
  [ -r "$M" ] && grep -q '^done=1' "$M" 2>/dev/null && break
  i=$((i+1)); sleep 1
done
echo "LOGDUMP-WAIT=$i"
echo "LOGDUMP-BEGIN bytes=$(wc -c < "$L" 2>/dev/null || echo 0)"
echo "--- head ---"
head -4 "$L" 2>/dev/null
echo "--- render ---"
grep -n -i -E 'render|zygote|child process|gpu process' "$L" 2>/dev/null | head -12
echo "--- err ---"
grep -n -E ':[A-Z]+:' "$L" 2>/dev/null | head -8
echo "LOGDUMP-END"
