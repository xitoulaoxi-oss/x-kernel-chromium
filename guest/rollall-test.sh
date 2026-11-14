#!/bin/sh
set -u
T=/tmp/xk-xkroll_test
echo "ALL_BEGIN"
chmod +x "$T" 2>/dev/null
# ---- rollback ----
GO=/tmp/xk-go-roll
rm -f "$GO-start" "$GO-end" /tmp/xk-roll.log
"$T" rollback "$GO" > /tmp/xk-roll.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^ROLL ' /tmp/xk-roll.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-roll.log
PID=$(sed -n 's/^ROLL pid=\([0-9]*\).*/\1/p' /tmp/xk-roll.log)
BAS=$(sed -n 's/^ROLL .*base=\([0-9]*\).*/\1/p' /tmp/xk-roll.log)
echo "ROLL_IDENT pid=$PID base=$BAS"
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-start"
i=0; while [ "$i" -lt 50 ]; do grep -q ROLL_DONE /tmp/xk-roll.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
echo "ROLL_INJECT $(grep -E 'ROLL_FORK_ERR|ROLL_FORK_DONE' /tmp/xk-roll.log | head -n 1)"
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-end"
wait "$RP"; echo "ROLL_EXIT=$?"
echo "ROLL_CONTROL $(grep -E 'ROLL_FORK2_DONE|ROLL_FORK2_ERR' /tmp/xk-roll.log | head -n 1)"
# ---- reuse ----
echo "REUSE_BEGIN"
"$T" reuse /tmp/xk-go-unused > /tmp/xk-reuse2.log 2>&1
cat /tmp/xk-reuse2.log
echo "REUSE_EXIT=$?"
# ---- sparse repeat ----
GO2=/tmp/xk-go-sp2
rm -f "$GO2"
"$T" sparse2 "$GO2" > /tmp/xk-sp2.log 2>&1 &
SP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^SP2 ' /tmp/xk-sp2.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-sp2.log
SPID=$(sed -n 's/^SP2 pid=\([0-9]*\).*/\1/p' /tmp/xk-sp2.log)
SB=$(sed -n 's/^SP2 .*base=\([0-9]*\).*/\1/p' /tmp/xk-sp2.log)
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((SB + off*4096)))
  echo "SP2_PRE off=$off $(cat "/proc/$SPID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO2"
i=0; while [ "$i" -lt 50 ]; do grep -q SP2_PAGE /tmp/xk-sp2.log 2>/dev/null && break; sleep 0.1; i=$((i+1)); done
for l in $(grep -E 'SP2_MUNMAP|SP2_PAGE' /tmp/xk-sp2.log); do echo "SP2_OUT $l"; done
wait "$SP"; echo "SP2_EXIT=$?"
echo "ALL_END"
