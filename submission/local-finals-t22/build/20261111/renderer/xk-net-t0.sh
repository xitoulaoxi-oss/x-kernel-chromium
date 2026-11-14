#!/bin/sh
# Common starting point for the net-optimization arms.  The arm step runs after
# this timestamp, so the net time from t0 to loadEventEnd includes every cost.
set -u
ARM=${1:-before}
c=0
f=0
T0=$(date +%s)
case "$T0" in *[!0-9]*) T0=$(date +%s);; esac
echo "NET_T0 $T0 ARM=$ARM"
case "$ARM" in
  control)
    sleep 5
    ;;
  preload)
    find /usr/lib/chromium -type f -exec cat {} + > /dev/null 2>/tmp/xk-preload-chromium.err
    c=$?
    echo "PRELOAD_STAGE chromium rc=$c"
    find /usr/share/fonts -type f -exec cat {} + > /dev/null 2>/tmp/xk-preload-fonts.err
    f=$?
    echo "PRELOAD_STAGE fonts rc=$f"
    echo "PRELOAD_RC chromium=$c fonts=$f"
    ;;
esac
echo "NET_STEP_DONE $(date +%s.%N) ARM=$ARM PRELOAD_RC=$c/$f"
