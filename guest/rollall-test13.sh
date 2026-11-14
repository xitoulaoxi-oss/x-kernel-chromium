#!/bin/sh
# Task book 09 driver: PSS split on the trace-OFF performance candidate.
set -u
T=/tmp/xk-xkroll12_test
echo "ALL13_BEGIN"
chmod +x "$T" 2>/dev/null
echo "TRACE_STATE_BEGIN"
cat /proc/self/xk-trace-on
echo "TRACE_STATE_END"
echo "SMAPS_BEGIN"
cat /proc/self/smaps_rollup
echo "SMAPS_END"
"$T" pss
echo "PSS_EXIT=$?"
echo "SMAPS_AFTER_BEGIN"
cat /proc/self/smaps_rollup
echo "SMAPS_AFTER_END"
echo "ALL13_END"
