#!/bin/sh
set -u
T=/tmp/xk-xkroll_test
echo "ALL4_BEGIN"
sh -c 'echo FORK_PROBE_OK'
echo "FORK_PROBE_RC=$?"
chmod +x "$T" 2>/dev/null
"$T" inject /tmp/unused
echo "INJ_EXIT=$?"
GO=/tmp/xk-go-roll
rm -f "$GO-start" "$GO-end" /tmp/xk-roll4.log
"$T" rollback "$GO" > /tmp/xk-roll4.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^ROLL ' /tmp/xk-roll4.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^ROLL pid=\([0-9]*\).*/\1/p' /tmp/xk-roll4.log)
BAS=$(sed -n 's/^ROLL .*base=\([0-9]*\).*/\1/p' /tmp/xk-roll4.log)
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
: > "$GO-start"
echo "TOUCH1_RC=$?"
i=0; while [ "$i" -lt 50 ]; do grep -q ROLL_DONE /tmp/xk-roll4.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
: > "$GO-end"
echo "TOUCH2_RC=$?"
wait "$RP"; echo "ROLL_EXIT=$?"
echo "ROLL_LOG_BEGIN"; cat /tmp/xk-roll4.log; echo "ROLL_LOG_END"
echo "EVENTS_BEGIN"; cat /proc/self/xk-rollback-events 2>/dev/null; echo "EVENTS_END"
echo "REUSE_BEGIN"
"$T" reuse /tmp/unused2; echo "REUSE_EXIT=$?"
echo "SP2_BEGIN"
"$T" sparse2 /tmp/unused3 > /tmp/xk-sp5.log 2>&1; echo "SP2_EXIT=$?"; cat /tmp/xk-sp5.log
echo "PERM kernel=$(cat /proc/self/xk-pfn-ffffff8000000000 2>/dev/null)"
echo "PERM invalid=$(cat /proc/self/xk-pfn-deadbeef 2>/dev/null)"
echo "OOB $(cat /proc/self/xk-count-100000 2>/dev/null)"
echo "BOUND $(cat /proc/self/xk-count-fffff 2>/dev/null)"
if [ -x /tmp/xk-rss-probe ]; then /tmp/xk-rss-probe > /tmp/xk-rss3.log 2>&1; echo "RSS_EXIT=$?"; grep -E '^RSS ' /tmp/xk-rss3.log; fi
echo "ALL4_END"
