#!/bin/sh
set -u
T=/tmp/xk-xkroll_test
GO=/tmp/xk-go-roll
rm -f "$GO-start" "$GO-end" /tmp/xk-roll.log
echo "ROLL_BEGIN"
chmod +x "$T" 2>/dev/null
"$T" rollback "$GO" > /tmp/xk-roll.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^ROLL ' /tmp/xk-roll.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-roll.log
PID=$(sed -n 's/^ROLL pid=\([0-9]*\).*/\1/p' /tmp/xk-roll.log)
BAS=$(sed -n 's/^ROLL .*base=\([0-9]*\).*/\1/p' /tmp/xk-roll.log)
echo "ROLL_IDENT pid=$PID base=$BAS"
if [ -z "$PID" ] || [ -z "$BAS" ]; then echo "FIXTURE_ERROR rollback ident"; fi
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-start"
i=0; while [ "$i" -lt 50 ]; do grep -q ROLL_DONE /tmp/xk-roll.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
echo "ROLL_INJECT_RESULT $(grep -E 'ROLL_FORK_ERR|ROLL_FORK_DONE' /tmp/xk-roll.log | head -n 1)"
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "ROLL_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
touch "$GO-end"
wait "$RP"; echo "ROLL_EXIT=$?"
echo "ROLL_CONTROL $(grep -E 'ROLL_FORK2_DONE|ROLL_FORK2_ERR' /tmp/xk-roll.log | head -n 1)"
echo "ROLL_END"
