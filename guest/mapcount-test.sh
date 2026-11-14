#!/bin/sh
set -u
F=/tmp/xk-map-shared.bin
BIN=/tmp/xk-xkmap_test
COUNT=/proc/self/xk-mapcount
rm -f "$F"
echo "MAPTEST_BEGIN"
free 2>/dev/null | grep -i MemFree
chmod +x "$BIN" 2>/dev/null
"$BIN" "$F" 8 30 A > /tmp/xkmap-A.log 2>&1 &
PA=$!
"$BIN" "$F" 8 12 B > /tmp/xkmap-B.log 2>&1 &
PB=$!
i=0
while [ "$i" -lt 20 ]; do
  if grep -q TOUCHED /tmp/xkmap-A.log 2>/dev/null && grep -q TOUCHED /tmp/xkmap-B.log 2>/dev/null; then break; fi
  sleep 1
  i=$((i+1))
done
echo "BOTH_TOUCHED loops=$i"
cat /tmp/xkmap-A.log /tmp/xkmap-B.log
cat "$COUNT" > /tmp/xkmap-both.txt
head -n 14 /tmp/xkmap-both.txt
wait $PB
echo "B_EXITED rc=$?"
cat "$COUNT" > /tmp/xkmap-one.txt
head -n 14 /tmp/xkmap-one.txt
wait $PA
echo "A_EXITED rc=$?"
cat "$COUNT" > /tmp/xkmap-zero.txt
head -n 14 /tmp/xkmap-zero.txt
free 2>/dev/null | grep -i MemFree
echo "MAPTEST_END"
