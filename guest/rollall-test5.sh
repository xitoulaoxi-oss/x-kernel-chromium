#!/bin/sh
set -u
T=/tmp/xk-xkroll5_test
echo "ALL5_BEGIN"
chmod +x "$T" 2>/dev/null
sh -c 'echo FORK_PROBE_OK'; echo "FORK_PROBE_RC=$?"
GO=/tmp/xk-go-rb2
rm -f "$GO-iso" /tmp/xk-rb2.log
"$T" rollback2 "$GO" > /tmp/xk-rb2.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^RB2 ' /tmp/xk-rb2.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^RB2 pid=\([0-9]*\).*/\1/p' /tmp/xk-rb2.log)
BAS=$(sed -n 's/^RB2 .*base=\([0-9]*\).*/\1/p' /tmp/xk-rb2.log)
echo "RB2_IDENT pid=$PID base=$BAS"
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "RB2_PAGE stage=pre off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
i=0; while [ "$i" -lt 50 ]; do grep -q RB2_ARMED /tmp/xk-rb2.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
echo "RB2_ARMED_SEEN rc=$?"
sh -c 'echo ISOLATED_FORK_OK'
echo "ISOLATED_FORK_RC=$?"
: > "$GO-iso"
echo "ISO_TOUCH_RC=$?"
wait "$RP"; echo "RB2_EXIT=$?"
cat /tmp/xk-rb2.log
off=0
while [ "$off" -lt 4 ]; do
  h=$(printf '%x' $((BAS + off*4096)))
  echo "RB2_PAGE stage=post off=$off $(cat "/proc/$PID/xk-pfn-$h" 2>/dev/null)"
  off=$((off+1))
done
echo "REUSE_BEGIN"; "$T" reuse /tmp/unused; echo "REUSE_EXIT=$?"
echo "SP2_BEGIN"; GO2=/tmp/xk-go-sp6; rm -f "$GO2"; "$T" sparse2 "$GO2" > /tmp/xk-sp6.log 2>&1 &
SP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q '^SP2 ' /tmp/xk-sp6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
: > "$GO2"
wait "$SP"; echo "SP2_EXIT=$?"; cat /tmp/xk-sp6.log
echo "PERM kernel=$(cat /proc/self/xk-pfn-ffffff8000000000 2>/dev/null)"
echo "OOB $(cat /proc/self/xk-count-100000 2>/dev/null)"
echo "BOUND $(cat /proc/self/xk-count-fffff 2>/dev/null)"
echo "MEMTOTAL $(grep MemTotal /proc/meminfo 2>/dev/null)"
if [ -x /tmp/xk-rss-probe ]; then /tmp/xk-rss-probe > /tmp/xk-rss4.log 2>&1; echo "RSS_EXIT=$?"; grep -E '^RSS ' /tmp/xk-rss4.log; fi
echo "ALL5_END"
