#!/bin/sh
# Start both observers in one console command (fewer serial command lines under
# boot load, where the console can drop characters and split a sentinel).
set -u
setsid sh /tmp/xk-mem-watch.sh --loop 2400 >/dev/null 2>&1 &
setsid sh /tmp/xk-life-watch.sh --loop 2400 >/dev/null 2>&1 &
echo OBSERVERS_STARTED
