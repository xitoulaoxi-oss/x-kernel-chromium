#!/bin/sh
# Start only the whole-guest memory sampler (the lifecycle sampler is not needed
# in the memory-combo windows and its /proc scan adds overhead during startup).
setsid sh /tmp/xk-mem-watch.sh --loop 2400 >/dev/null 2>&1 &
echo MEM_ONLY_STARTED
