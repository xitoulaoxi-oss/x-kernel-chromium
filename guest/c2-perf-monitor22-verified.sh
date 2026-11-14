#!/bin/sh
# Record candidate process lifetimes only. On x-kernel a Chromium SystemInfo
# renderer can retain a --type=zygote cmdline after fork, so role must be
# joined with same-session Chromium role evidence; a zygote child alone is
# not proof that it is a renderer.
set -u
M=/tmp/perf.marks
seen=' '
k=0
count=0
while [ "$k" -lt 90 ]; do
  k=$((k+1)); sleep 1
  # Sampling is deliberately bounded. A short-lived child can still be missed.
  [ $((k % 5)) -eq 0 ] || continue
  z=' '
  for p in /proc/[0-9]*; do
    [ -r "$p/cmdline" ] || continue
    cmd=$(tr '\000' ' ' < "$p/cmdline" 2>/dev/null)
    case "$cmd" in *--type=zygote*) z="$z${p##*/} ";; esac
  done
  for p in /proc/[0-9]*; do
    [ -r "$p/status" ] && [ -r "$p/stat" ] || continue
    pp=$(awk '/^PPid:/{print $2}' "$p/status" 2>/dev/null)
    [ -n "$pp" ] || continue
    case "$z" in *" $pp "*) ;; *) continue;; esac
    pid=${p##*/}
    start=$(sed 's/^[^)]*) //' "$p/stat" 2>/dev/null | awk '{print $20}')
    parent=$(awk '/^PPid:/{print $2}' "/proc/$pp/status" 2>/dev/null)
    bstart=$(sed 's/^[^)]*) //' "/proc/$parent/stat" 2>/dev/null | awk '{print $20}')
    again=$(sed 's/^[^)]*) //' "$p/stat" 2>/dev/null | awk '{print $20}')
    case "$start:$bstart:$parent" in :*|*::*|*:|*[!0-9:]*) continue;; esac
    [ "$start" = "$again" ] && [ "$start" -gt 0 ] && [ "$bstart" -gt 0 ] || continue
    case "$seen" in *" $pid:$start "*) continue;; esac
    if [ "$count" -ge 64 ]; then echo 'candidate_truncated=1' >> "$M"; continue; fi
    seen="$seen$pid:$start "
    count=$((count+1))
    echo "candidate_pid=$pid start=$start parent=$pp browser_candidate=$parent browser_start=$bstart role=unknown" >> "$M"
  done
done
echo "candidate_count=$count" >> "$M"
echo 'role_source=unverified_requires_same_boot_cdp' >> "$M"
echo "marks_loops=$k" >> "$M"
echo 'done=1' >> "$M"
