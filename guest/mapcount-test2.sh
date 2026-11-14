#!/bin/sh
set -u
F=/tmp/xk-map2.bin
A=/tmp/xk-a.log
B=/tmp/xk-b.log
GOA=/tmp/xk-go-A
GOB=/tmp/xk-go-B
rm -f "$F" "$A" "$B" "$GOA" "$GOB"
echo "MAP2_BEGIN"
free 2>/dev/null | grep -i MemFree
chmod +x /tmp/xk-xkmap_test2 2>/dev/null
/tmp/xk-xkmap_test2 "$F" 8 "$GOA" A > "$A" 2>&1 &
PA=$!
/tmp/xk-xkmap_test2 "$F" 8 "$GOB" B > "$B" 2>&1 &
PB=$!
i=0
while [ "$i" -lt 50 ]; do
  if grep -q TOUCHED "$A" 2>/dev/null && grep -q TOUCHED "$B" 2>/dev/null; then break; fi
  sleep 0.2
  i=$((i+1))
done
echo "TOUCH_LOOPS=$i"
cat "$A" "$B"
VA_A=$(sed -n 's/.* va=0x\([0-9a-f]*\).*/\1/p' "$A")
BASE_A=$(sed -n 's/.* base_dec=\([0-9]*\).*/\1/p' "$A")
BASE_B=$(sed -n 's/.* base_dec=\([0-9]*\).*/\1/p' "$B")
PID_A=$(sed -n 's/.* pid=\([0-9]*\).*/\1/p' "$A")
PID_B=$(sed -n 's/.* pid=\([0-9]*\).*/\1/p' "$B")
echo "IDENT A pid=$PID_A va=$VA_A base=$BASE_A ; B pid=$PID_B base=$BASE_B"
PFNS=""
off=0
while [ "$off" -lt 8 ]; do
  ha=$(printf '%x' $((BASE_A + off * 4096)))
  hb=$(printf '%x' $((BASE_B + off * 4096)))
  oa=$(cat "/proc/$PID_A/xk-pfn-$ha" 2>/dev/null)
  ob=$(cat "/proc/$PID_B/xk-pfn-$hb" 2>/dev/null)
  pa=$(echo "$oa" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  ca=$(echo "$oa" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  pb=$(echo "$ob" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  cb=$(echo "$ob" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  echo "PAGE stage=both off=$off pfn_a=$pa pfn_b=$pb count_a=$ca count_b=$cb"
  PFNS="$PFNS $pa"
  off=$((off+1))
done
cat /tmp/xk-mapcount 2>/dev/null
touch "$GOB"
wait "$PB"
echo "B_EXIT=$?"
off=0
while [ "$off" -lt 8 ]; do
  ha=$(printf '%x' $((BASE_A + off * 4096)))
  oa=$(cat "/proc/$PID_A/xk-pfn-$ha" 2>/dev/null)
  pa=$(echo "$oa" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  ca=$(echo "$oa" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  echo "PAGE stage=one off=$off pfn=$pa count=$ca"
  off=$((off+1))
done
cat /tmp/xk-mapcount 2>/dev/null
touch "$GOA"
wait "$PA"
echo "A_EXIT=$?"
for p in $PFNS; do
  echo "FRAME stage=zero $(cat /proc/self/xk-count-$p 2>/dev/null)"
done
free 2>/dev/null | grep -i MemFree
echo "MAP2_END"
