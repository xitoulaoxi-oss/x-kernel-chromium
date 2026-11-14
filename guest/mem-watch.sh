#!/bin/sh
# Whole-guest memory sampler (1 s) and report mode.
# The qualification object is the guest's actual used memory: RAM 4 GiB minus
# MemFree (the managed pool) plus the outside-pool reserve (RAM - MemTotal), i.e.
# simply RAM - MemFree.  MemAvailable is recorded but never used for the verdict.
set -u
LOG=/tmp/xk-guest-mem.log
RAM_KB=4194304
if [ "${1:-}" = "--loop" ]; then
  DUR=${2:-2400}
  : > "$LOG"
  echo "MEMSTART epoch=$(date +%s.%N)" >> "$LOG"
  END=$(( $(date +%s) + DUR ))
  while [ "$(date +%s)" -lt "$END" ]; do
    t=$(date +%s.%N)
    awk -v t="$t" '
      /^MemTotal:/{mt=$2} /^MemFree:/{mf=$2} /^MemAvailable:/{ma=$2}
      /^Buffers:/{bu=$2} /^Cached:/{ca=$2} /^SReclaimable:/{sr=$2}
      /^Shmem:/{sh=$2} /^Slab:/{sl=$2} /^PageTables:/{pt=$2}
      /^KernelStack:/{ks=$2} /^AnonPages:/{an=$2}
      END{printf "%.3f %d %d %d %d %d %d %d %d %d %d %d\n", t, mt, mf, ma, bu, ca, sr, sh, sl, pt, ks, an}
    ' /proc/meminfo >> "$LOG"
    sleep 1
  done
  echo "MEMEND epoch=$(date +%s.%N)" >> "$LOG"
  exit 0
fi
if [ "${1:-}" = "--report" ]; then
  # fields: t MemTotal MemFree MemAvailable Buffers Cached SReclaimable Shmem Slab PageTables KernelStack AnonPages
  awk -v ram="$RAM_KB" '
    /^MEMSTART/{start=$2}
    /^MEMEND/{stop=$2}
    /^[0-9]/{
      n++; if (n==1) first=$1; last=$1
      used=ram-$3
      if (used>peak) {peak=used; peak_t=$1}
      if (minused==0 || used<minused) minused=used
      if (n>1 && $1-prev>maxgap) maxgap=$1-prev
      prev=$1
      if ($4>0) avail_at_peak=avail_at_peak
    }
    END{
      printf "MEMREPORT n=%d start=%s end=%s first=%.3f last=%.3f max_gap=%.3f peak_used_kb=%d peak_used_bytes=%d peak_t=%.3f min_used_kb=%d\n", n, start, stop, first, last, maxgap, peak, peak*1024, peak_t, minused
    }
  ' "$LOG"
  exit 0
fi
setsid sh /tmp/xk-mem-watch.sh --loop "${1:-2400}" >/dev/null 2>&1 &
echo "MEM_WATCH_STARTED"
