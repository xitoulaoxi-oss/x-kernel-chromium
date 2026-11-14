#!/bin/sh
# Bounded Chromium process-group RSS sampler (new kernel /proc VmRSS).
# Usage: rss-sampler.sh [samples] [interval_s]
# One RSSMEM line per sample; totals are the sum over thread-group leaders at
# that instant, so threads sharing an mm are not counted twice.
set -u
# Always publish to the fixed log path: the launcher starts it in the background
# and the harvest step reads the same file, whether the sampler was started by
# the launcher or by a console command.
: > /tmp/rss.log
exec >> /tmp/rss.log 2>&1
N=${1:-60}
S=${2:-2}
i=0
while [ "$i" -lt "$N" ]; do
  i=$((i+1))
  ts=$(date +%s)
  total=0; n=0; detail=""
  for p in /proc/[0-9]*; do
    cmd=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null) || continue
    case "$cmd" in *chromium*) ;; *) continue;; esac
    tg=$(awk '/^Tgid:/{print $2}' "$p/status" 2>/dev/null)
    pid=$(basename "$p")
    [ "${tg:-}" = "$pid" ] || continue
    kb=$(awk '/^VmRSS:/{print $2}' "$p/status" 2>/dev/null)
    [ -n "${kb:-}" ] || kb=0
    total=$((total + kb)); n=$((n+1))
    detail="$detail $pid:$kb"
  done
  echo "RSSMEM t=$ts n=$n total_kb=$total detail=$detail"
  sleep "$S"
done
echo RSSMEM_END
