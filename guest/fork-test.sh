#!/bin/sh
set -u
LOG=/tmp/xk-fork.log
GOP=/tmp/xk-go49-parent
GOC=/tmp/xk-go49-child
rm -f "$LOG" "$GOP" "$GOC"
echo "FORK_BEGIN"
chmod +x /tmp/xk-xkfork_test 2>/dev/null
/tmp/xk-xkfork_test "$GOP" "$GOC" 4 > "$LOG" 2>&1 &
FP=$!
i=0
while [ "$i" -lt 50 ]; do
  if grep -q '^PARENT ' "$LOG" 2>/dev/null && grep -q '^CHILD ' "$LOG" 2>/dev/null; then break; fi
  sleep 0.2
  i=$((i+1))
done
echo "FORK_LOOPS=$i"
cat "$LOG"
PVA=$(sed -n 's/^PARENT .*base_dec=\([0-9]*\).*/\1/p' "$LOG")
PPID_=$(sed -n 's/^PARENT pid=\([0-9]*\).*/\1/p' "$LOG")
CVA=$(sed -n 's/^CHILD .*base_dec=\([0-9]*\).*/\1/p' "$LOG")
CPID=$(sed -n 's/^CHILD pid=\([0-9]*\).*/\1/p' "$LOG")
echo "FORK_IDENT parent=$PPID_ pva=$PVA child=$CPID cva=$CVA"
if [ -z "$PVA" ] || [ -z "$CVA" ] || [ -z "$PPID_" ] || [ -z "$CPID" ]; then echo "FIXTURE_ERROR fork identity"; fi
off=0
while [ "$off" -lt 4 ]; do
  hp=$(printf '%x' $((PVA + off * 4096)))
  hc=$(printf '%x' $((CVA + off * 4096)))
  op=$(cat "/proc/$PPID_/xk-pfn-$hp" 2>/dev/null)
  oc=$(cat "/proc/$CPID/xk-pfn-$hc" 2>/dev/null)
  pp=$(echo "$op" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  cp=$(echo "$op" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  pc=$(echo "$oc" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  cc=$(echo "$oc" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  echo "FORK_PAGE stage=both off=$off pfn_parent=$pp count_parent=$cp pfn_child=$pc count_child=$cc"
  off=$((off+1))
done
touch "$GOC"
sleep 1
off=0
while [ "$off" -lt 4 ]; do
  hp=$(printf '%x' $((PVA + off * 4096)))
  op=$(cat "/proc/$PPID_/xk-pfn-$hp" 2>/dev/null)
  pp=$(echo "$op" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  cp=$(echo "$op" | sed -n 's/.*count=\([0-9]*\).*/\1/p')
  echo "FORK_PAGE stage=parent off=$off pfn_parent=$pp count_parent=$cp"
  off=$((off+1))
done
touch "$GOP"
wait "$FP"
echo "FORK_EXIT=$?"
echo "FORK_END"
