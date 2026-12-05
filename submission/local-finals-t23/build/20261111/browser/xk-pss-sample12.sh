#!/bin/sh
# Engineering smoke: sum Pss over Chromium tree + window system, take the peak.
set -u
echo "PSS_SAMPLE_BEGIN"
i=0
while [ "$i" -lt 60 ]; do
  n=$(ls -d /proc/[0-9]* 2>/dev/null | while read d; do
        c=$(cat "$d/comm" 2>/dev/null) || continue
        case "$c" in *chrom*|*Chrom*|Xorg|jwm) echo x;; esac
      done | wc -l)
  [ "$n" -ge 2 ] && break
  i=$((i+1)); sleep 2
done
echo "PSS_WAIT loops=$i procs=$n"
r=${1:-1}
last=$((r + ${2:-5} - 1))
peak=${3:-0}
while [ "$r" -le "$last" ]; do
  total=0; psssum=0; members=""; incomplete=0
  for d in /proc/[0-9]*; do
    p=${d##*/}
    c=$(cat "$d/comm" 2>/dev/null) || continue
    case "$c" in *chrom*|*Chrom*|Xorg|jwm) ;; *) continue;; esac
    f="$d/smaps_rollup"
    if [ ! -r "$f" ]; then incomplete=$((incomplete+1)); continue; fi
    pk=$(sed -n 's/^Pss:[[:space:]]*\([0-9]*\) kB/\1/p' "$f" | head -1)
    rk=$(sed -n 's/^Rss:[[:space:]]*\([0-9]*\) kB/\1/p' "$f" | head -1)
    st=$(awk '{print $22}' "$d/stat" 2>/dev/null) || st="NA"
    case "$pk" in ''|*[!0-9]*) incomplete=$((incomplete+1)); continue;; esac
    case "$rk" in ''|*[!0-9]*) rk="NA";; esac
    total=$((total+1)); psssum=$((psssum+pk))
    members="$members $p:$c:st$st:rss${rk}:pss${pk}"
    echo "PSS_MEMBER round=$r pid=$p comm=$c starttime=$st rss_kb=$rk pss_kb=$pk"
  done
  [ "$psssum" -gt "$peak" ] && peak=$psssum
  echo "PSS_ROUND round=$r members=$total incomplete=$incomplete total_pss_kb=$psssum peak_kb=$peak list=$members"
  r=$((r+1)); [ "$r" -gt "$last" ] || sleep 2
done
echo "PSS_PEAK peak_pss_kb=$peak"
echo "RENDERER_ARM_BEGIN"
cat /tmp/xk-renderer-arm.log 2>/dev/null | head -10
echo "RENDERER_ARM_END"
echo "PSS_SAMPLE_END"
