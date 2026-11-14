#!/bin/sh
set -u
T=/tmp/xk-xkroll_test
echo "ALL3_BEGIN"
chmod +x "$T" 2>/dev/null
"$T" inject /tmp/unused
echo "INJ_EXIT=$?"
GO=/tmp/xk-go-roll
rm -f "$GO-start" "$GO-end" /tmp/xk-roll3.log
"$T" rollback "$GO" > /tmp/xk-roll3.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^ROLL ' /tmp/xk-roll3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^ROLL pid=\([0-9]*\).*/\1/p' /tmp/xk-roll3.log)
BAS=$(sed -n 's/^ROLL .*base=\([0-9]*\).*/\1/p' /tmp/xk-roll3.log)
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-start"
i=0; while [ "$i" -lt 50 ]; do grep -q ROLL_DONE /tmp/xk-roll3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-end"
wait "$RP"; echo "ROLL_EXIT=$?"
echo "ROLL_LOG_BEGIN"
cat /tmp/xk-roll3.log
echo "ROLL_LOG_END"
echo "ROLL_EVENTS_BEGIN"
cat "/proc/$PID/xk-rollback-events" 2>/dev/null
cat /proc/self/xk-rollback-events 2>/dev/null
echo "ROLL_EVENTS_END"
# reuse
echo "REUSE_BEGIN"
"$T" reuse /tmp/unused2
echo "REUSE_EXIT=$?"
# sparse
GO2=/tmp/xk-go-sp3
rm -f "$GO2"
"$T" sparse2 "$GO2" > /tmp/xk-sp4.log 2>&1 &
SP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^SP2 ' /tmp/xk-sp4.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
touch "$GO2"
wait "$SP"; echo "SP2_EXIT=$?"
cat /tmp/xk-sp4.log
# permission / OOB
echo "PERM kernel=$(cat /proc/self/xk-pfn-ffffff8000000000 2>/dev/null)"
echo "PERM invalid=$(cat /proc/self/xk-pfn-deadbeef 2>/dev/null)"
echo "OOB $(cat /proc/self/xk-count-100000 2>/dev/null)"
echo "BOUND $(cat /proc/self/xk-count-fffff 2>/dev/null)"
if [ -x /tmp/xk-rss-probe ]; then /tmp/xk-rss-probe > /tmp/xk-rss2.log 2>&1; echo "RSS_EXIT=$?"; grep -E '^RSS ' /tmp/xk-rss2.log; fi
echo "ALL3_END"
