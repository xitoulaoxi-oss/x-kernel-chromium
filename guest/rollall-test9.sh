#!/bin/sh
# slice-7 mapcount probe driver (LF only).
set -u
T=/tmp/xk-xkroll8_test
GO=/tmp/xk-go-rb8
echo "ALL9_BEGIN"
chmod +x "$T" 2>/dev/null
rm -f "$GO-iso" "$GO-post" /tmp/xk-rb8.log
"$T" rollback "$GO" > /tmp/xk-rb8.log 2>&1 &
RP=$!
i=0
while [ "$i" -lt 50 ]; do grep -q '^RB7 ' /tmp/xk-rb8.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^RB7 pid=\([0-9]*\).*/\1/p' /tmp/xk-rb8.log)
BAS=$(sed -n 's/^RB7 .*base=\([0-9]*\).*/\1/p' /tmp/xk-rb8.log)
echo "RB8_IDENT pid=$PID base=$BAS"
i=0
while [ "$i" -lt 50 ]; do grep -q RB8_ARMED /tmp/xk-rb8.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
sh -c 'echo ISOLATED_FORK_OK'
echo "ISOLATED_FORK_RC=$?"
touch "$GO-iso"
i=0
while [ "$i" -lt 50 ]; do grep -q RB8_POST_WAIT /tmp/xk-rb8.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
touch "$GO-post"
wait "$RP"
echo "RB8_EXIT=$?"
cat /tmp/xk-rb8.log
echo "EVENTS_BEGIN"
cat /proc/self/xk-rollback-events 2>/dev/null
echo "EVENTS_END"
echo "--- sparse ---"
"$T" sparse
echo "SPARSE_EXIT=$?"
echo "--- shared ---"
"$T" shared
echo "SHARED_EXIT=$?"
echo "--- reuse ---"
"$T" reuse
echo "REUSE_EXIT=$?"
echo "--- rss ---"
"$T" rss
echo "RSS_EXIT=$?"
echo "UNMAP_EVENTS_BEGIN"
cat /proc/self/xk-unmap-events 2>/dev/null | tail -40
echo "UNMAP_EVENTS_END"
echo "DIAG_BEGIN"
cat /proc/self/xk-diag 2>/dev/null
echo "DIAG_END"
echo "MAPCOUNT_BEGIN"
cat /proc/self/xk-mapcount | head -1
echo "MAPCOUNT_END"
echo "ALL9_END"
