#!/bin/sh
set -u
T=/tmp/xk-xkroll_test
echo "ALL2_BEGIN"
chmod +x "$T" 2>/dev/null
"$T" inject /tmp/unused
echo "INJ_EXIT=$?"
# rollback
GO=/tmp/xk-go-roll
rm -f "$GO-start" "$GO-end" /tmp/xk-roll2.log
"$T" rollback "$GO" > /tmp/xk-roll2.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^ROLL ' /tmp/xk-roll2.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-roll2.log
PID=$(sed -n 's/^ROLL pid=\([0-9]*\).*/\1/p' /tmp/xk-roll2.log)
BAS=$(sed -n 's/^ROLL .*base=\([0-9]*\).*/\1/p' /tmp/xk-roll2.log)
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-start"
i=0; while [ "$i" -lt 50 ]; do grep -q ROLL_DONE /tmp/xk-roll2.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-roll2.log
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-end"
wait "$RP"; echo "ROLL_EXIT=$?"
# reuse
echo "REUSE_BEGIN"
"$T" reuse /tmp/unused2
echo "REUSE_EXIT=$?"
# sparse
GO2=/tmp/xk-go-sp2b
rm -f "$GO2"
"$T" sparse2 "$GO2" > /tmp/xk-sp3.log 2>&1 &
SP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^SP2 ' /tmp/xk-sp3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
touch "$GO2"
wait "$SP"; echo "SP2_EXIT=$?"
cat /tmp/xk-sp3.log
echo "ALL2_END"
