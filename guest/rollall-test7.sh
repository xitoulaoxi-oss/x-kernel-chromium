#!/bin/sh
# R55/R56 mapcount probe driver. Run inside the guest after HTTP staging.
set -u
T=/tmp/xk-xkroll6_test
GO=/tmp/xk-go-rb6
echo "ALL7_BEGIN"
chmod +x "$T" 2>/dev/null
rm -f "$GO-iso" "$GO-post" /tmp/xk-rb6.log
"$T" rollback "$GO" > /tmp/xk-rb6.log 2>&1 &
RP=$!
i=0
while [ "$i" -lt 50 ]; do grep -q '^RB6 ' /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^RB6 pid=\([0-9]*\).*/\1/p' /tmp/xk-rb6.log)
BAS=$(sed -n 's/^RB6 .*base=\([0-9]*\).*/\1/p' /tmp/xk-rb6.log)
echo "RB6_IDENT pid=$PID base=$BAS"
i=0
while [ "$i" -lt 50 ]; do grep -q RB6_ARMED /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
sh -c 'echo ISOLATED_FORK_OK'
echo "ISOLATED_FORK_RC=$?"
touch "$GO-iso"
i=0
while [ "$i" -lt 50 ]; do grep -q RB6_POST_WAIT /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
off=0
while [ "$off" -lt 4 ]; do h=$(printf '%x' $((BAS + off*4096))); echo "RB6_PAGE stage=post off=$off $(cat /proc/$PID/xk-pfn-$h 2>/dev/null)"; off=$((off+1)); done
touch "$GO-post"
wait "$RP"
echo "RB6_EXIT=$?"
cat /tmp/xk-rb6.log
echo "EVENTS_BEGIN"
cat /proc/self/xk-rollback-events 2>/dev/null
echo "EVENTS_END"
echo "--- sparse ---"
"$T" sparse
echo "SPARSE_EXIT=$?"
echo "--- shared ---"
"$T" shared
echo "SHARED_EXIT=$?"
echo "ALL7_END"
