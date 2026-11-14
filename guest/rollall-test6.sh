#!/bin/sh
set -u
T=/tmp/xk-xkroll5_test
echo "ALL6_BEGIN"
chmod +x "$T" 2>/dev/null
GO=/tmp/xk-go-rb3
rm -f "$GO-iso" "$GO-post" /tmp/xk-rb3.log
"$T" rollback2 "$GO" > /tmp/xk-rb3.log 2>&1 &
RP=$!
i=0
while [ "$i" -lt 50 ]; do grep -q "^RB2 " /tmp/xk-rb3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n "s/^RB2 pid=\([0-9]*\).*/\1/p" /tmp/xk-rb3.log)
BAS=$(sed -n "s/^RB2 .*base=\([0-9]*\).*/\1/p" /tmp/xk-rb3.log)
echo "RB2_IDENT pid=$PID base=$BAS"
off=0
while [ "$off" -lt 4 ]; do h=$(printf "%x" $((BAS + off*4096))); echo "RB2_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"; off=$((off+1)); done
i=0
while [ "$i" -lt 50 ]; do grep -q RB2_ARMED /tmp/xk-rb3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
sh -c "echo ISOLATED_FORK_OK"
echo "ISOLATED_FORK_RC=$?"
touch "$GO-iso"
i=0
while [ "$i" -lt 50 ]; do grep -q RB2_POST_WAIT /tmp/xk-rb3.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
off=0
while [ "$off" -lt 4 ]; do h=$(printf "%x" $((BAS + off*4096))); echo "RB2_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"; off=$((off+1)); done
touch "$GO-post"
wait "$RP"
echo "RB2_EXIT=$?"
cat /tmp/xk-rb3.log
echo "EVENTS_BEGIN"
cat /proc/self/xk-rollback-events 2>/dev/null
echo "EVENTS_END"
echo "ALL6_END"
