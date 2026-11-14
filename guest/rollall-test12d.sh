#!/bin/sh
# slice-7 mapcount probe driver (LF only).
set -u
T=/tmp/xk-xkroll11d_test
GO=/tmp/xk-go-rb11d
echo "ALL12_BEGIN"
chmod +x "$T" 2>/dev/null
rm -f "$GO-iso" "$GO-post" /tmp/xk-rb11d.log
"$T" rollback "$GO" > /tmp/xk-rb11d.log 2>&1 &
RP=$!
i=0
while [ "$i" -lt 50 ]; do grep -q '^RB7 ' /tmp/xk-rb11d.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^RB7 pid=\([0-9]*\).*/\1/p' /tmp/xk-rb11d.log)
BAS=$(sed -n 's/^RB7 .*base=\([0-9]*\).*/\1/p' /tmp/xk-rb11d.log)
echo "RB11_IDENT pid=$PID base=$BAS"
i=0
while [ "$i" -lt 50 ]; do grep -q RB11_ARMED /tmp/xk-rb11d.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
echo "PEER_BEGIN"
"$T" peer "$BAS" 4
echo "PEER_EXIT=$?"
echo "PEER_END"
touch "$GO-iso"
i=0
while [ "$i" -lt 50 ]; do grep -q RB11_POST_WAIT /tmp/xk-rb11d.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
touch "$GO-post"
wait "$RP"
echo "RB11_EXIT=$?"
cat /tmp/xk-rb11d.log
echo "EVENTS_BEGIN"
cat /proc/self/xk-rollback-events 2>/dev/null
echo "EVENTS_END"
echo 1 > /proc/self/xk-diag-reset 2>/dev/null
echo "1000 9000" > /proc/self/xk-trace-va 2>/dev/null
echo "--- sparse ---"
"$T" sparse
echo "SPARSE_EXIT=$?"
echo "SPARSE_STAGE_EVENTS_BEGIN"
echo "MAP_EVENTS_BEGIN"
cat /proc/self/xk-map-events 2>/dev/null | tail -50
echo "MAP_EVENTS_END"
echo "UNMAP_EVENTS_BEGIN"
cat /proc/self/xk-unmap-events 2>/dev/null | tail -50
echo "UNMAP_EVENTS_END"
echo "UNMAP_SKIPS_BEGIN"
cat /proc/self/xk-unmap-skips 2>/dev/null | tail -60
echo "UNMAP_SKIPS_END"
echo "SPARSE_STAGE_EVENTS_END"
echo 1 > /proc/self/xk-diag-reset 2>/dev/null
echo "--- shared ---"
"$T" shared
echo "SHARED_EXIT=$?"
echo 1 > /proc/self/xk-diag-reset 2>/dev/null
echo "1000 9000" > /proc/self/xk-trace-va 2>/dev/null
echo "--- reuse ---"
"$T" reuse
echo "REUSE_EXIT=$?"
echo "REUSE_STAGE_EVENTS_BEGIN"
echo "MAP_EVENTS_BEGIN"
cat /proc/self/xk-map-events 2>/dev/null | tail -50
echo "MAP_EVENTS_END"
echo "UNMAP_EVENTS_BEGIN"
cat /proc/self/xk-unmap-events 2>/dev/null | tail -50
echo "UNMAP_EVENTS_END"
echo "UNMAP_SKIPS_BEGIN"
cat /proc/self/xk-unmap-skips 2>/dev/null | tail -60
echo "UNMAP_SKIPS_END"
echo "REUSE_STAGE_EVENTS_END"
echo 1 > /proc/self/xk-diag-reset 2>/dev/null
echo "--- rss ---"
"$T" rss
echo "RSS_EXIT=$?"
echo "DIAG_BEGIN"
cat /proc/self/xk-diag 2>/dev/null
echo "DIAG_END"
echo "RAM_REGIONS_BEGIN"
cat /proc/self/xk-ram-regions 2>/dev/null
echo "RAM_REGIONS_END"
echo "DEVICE_PTE_BEGIN"
echo "71000000 120000000" > /proc/self/xk-device-pte 2>/dev/null
echo "DEVICE_PTE_WRITE_RC=$?"
cat /proc/self/xk-device-pte 2>/dev/null
echo "DEVICE_PTE_END"
echo "HIGH_FRAME_BEGIN"
echo "72000000 0" > /proc/self/xk-alloc-high 2>/dev/null
echo "HIGH_FRAME_WRITE_RC=$?"
cat /proc/self/xk-alloc-high 2>/dev/null
echo "HIGH_FRAME_END"
echo "MAPCOUNT_BEGIN"
cat /proc/self/xk-mapcount | head -1
echo "MAPCOUNT_END"
echo "TRACE_GLOBAL_BEGIN"
cat /proc/self/xk-trace-pfn 2>/dev/null
echo "TRACE_GLOBAL_END"
echo "ALL12_END"
