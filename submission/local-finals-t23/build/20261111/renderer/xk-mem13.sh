#!/bin/sh
# Task book 10: guest memory sampler (R55 12-column format) + PSS rounds.
set -u
LOG=/tmp/xk-guest-mem13.log
PSS=/tmp/xk-pss13.log
DUR=${1:-150}
: > "$LOG"; : > "$PSS"
echo "MEMSTART epoch=$(date +%s.%N)" >> "$LOG"
END=$(( $(date +%s) + DUR ))
r=0
while [ "$(date +%s)" -lt "$END" ]; do
  t=$(date +%s.%N)
  awk -v t="$t" '
    /^MemTotal:/{mt=$2} /^MemFree:/{mf=$2} /^MemAvailable:/{ma=$2}
    /^Buffers:/{bu=$2} /^Cached:/{ca=$2} /^SReclaimable:/{sr=$2}
    /^Shmem:/{sh=$2} /^Slab:/{sl=$2} /^PageTables:/{pt=$2}
    /^KernelStack:/{ks=$2} /^AnonPages:/{an=$2}
    END{printf "%.3f %d %d %d %d %d %d %d %d %d %d %d\n", t, mt, mf, ma, bu, ca, sr, sh, sl, pt, ks, an}
  ' /proc/meminfo >> "$LOG"
  r=$((r+1)); sleep 1
done
echo "MEMEND epoch=$(date +%s.%N)" >> "$LOG"
echo "PSS_SAMPLE_BEGIN"
cat "$PSS"
echo "PSS_SAMPLE_END"
