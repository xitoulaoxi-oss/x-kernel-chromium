#!/bin/sh
# Real open/read probe for PSS interfaces with errno, plus positive/negative controls.
set -u
echo "PSS_OPEN_BEGIN"
probe_path() {
  label=$1
  path=$2
  dd if="$path" bs=4096 count=1 of=/tmp/pss_out 2>/tmp/pss_err
  rc=$?
  bytes=$(wc -c < /tmp/pss_out 2>/dev/null || echo 0)
  err=$(head -n 1 /tmp/pss_err 2>/dev/null)
  echo "PSS_OPEN $label path=$path rc=$rc bytes=$bytes err=$err"
  if [ "$rc" -eq 0 ] && [ "$bytes" -gt 0 ]; then
    line=$(grep -m1 '^Pss:' /tmp/pss_out 2>/dev/null)
    if [ -z "$line" ]; then line=NO_PSS_FIELD; fi
    echo "PSS_LINE $label $line"
  fi
}
probe_path control_status /proc/self/status
probe_path control_missing /proc/self/xk-no-such-file
probe_path self_rollup /proc/self/smaps_rollup
probe_path self_smaps /proc/self/smaps
probe_path self_maps /proc/self/maps
for name in chromium Xorg jwm; do
  for d in /proc/[0-9]*; do
    if [ ! -r "$d/comm" ]; then continue; fi
    comm=$(cat "$d/comm" 2>/dev/null)
    if [ "$comm" != "$name" ]; then continue; fi
    pid=$(echo "$d" | sed 's#/proc/##')
    start=$(awk '{print $22}' "$d/stat" 2>/dev/null)
    echo "PSS_PROC role=$name pid=$pid start=$start"
    probe_path "$name-$pid-rollup" "$d/smaps_rollup"
    probe_path "$name-$pid-smaps" "$d/smaps"
  done
done
echo "PSS_OPEN_END"
