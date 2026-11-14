#!/bin/sh
set -u
B=/tmp/xk-xkbnd_test
echo "BND_BEGIN"
chmod +x "$B" /tmp/xk-xkmap_test2 /tmp/xk-rss-probe 2>/dev/null
# --- sparse ---
rm -f /tmp/xk-go-sparse
"$B" sparse /tmp/xk-go-sparse > /tmp/xk-sparse.log 2>&1 &
SP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q SPARSE "$B" 2>/dev/null && break; grep -q SPARSE /tmp/xk-sparse.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-sparse.log
SPBASE=$(sed -n 's/^SPARSE .*base=\([0-9]*\).*/\1/p' /tmp/xk-sparse.log)
SPPID=$(sed -n 's/^SPARSE pid=\([0-9]*\).*/\1/p' /tmp/xk-sparse.log)
echo "BND_SPARSE ident pid=$SPPID base=$SPBASE"
off=0; while [ "$off" -lt 8 ]; do
  h=$(printf '%x' $((SPBASE + off*4096)))
  o=$(cat "/proc/$SPPID/xk-pfn-$h" 2>/dev/null)
  echo "BND_PAGE stage=sparse_pre off=$off $o"
  off=$((off+1))
done
touch /tmp/xk-go-sparse
i=0; while [ "$i" -lt 50 ]; do grep -q SPARSE_HOLE_DONE /tmp/xk-sparse.log 2>/dev/null && break; sleep 0.1; i=$((i+1)); done
off=0; while [ "$off" -lt 8 ]; do
  h=$(printf '%x' $((SPBASE + off*4096)))
  o=$(cat "/proc/$SPPID/xk-pfn-$h" 2>/dev/null)
  echo "BND_PAGE stage=sparse_post off=$off $o"
  off=$((off+1))
done
wait "$SP"; echo "BND_SPARSE_EXIT=$?"
off=0; while [ "$off" -lt 8 ]; do
  h=$(printf '%x' $((SPBASE + off*4096)))
  o=$(cat "/proc/$SPPID/xk-pfn-$h" 2>/dev/null)
  echo "BND_PAGE stage=sparse_gone off=$off $o"
  off=$((off+1))
done
# --- reuse ---
rm -f /tmp/xk-go-reuse
"$B" reuse /tmp/xk-go-reuse > /tmp/xk-reuse.log 2>&1 &
RP=$!
i=0; while [ "$i" -lt 50 ]; do grep -q REUSE1 /tmp/xk-reuse.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
cat /tmp/xk-reuse.log
R1=$(sed -n 's/^REUSE1 .*base=\([0-9]*\).*/\1/p' /tmp/xk-reuse.log)
RPID=$(sed -n 's/^REUSE1 pid=\([0-9]*\).*/\1/p' /tmp/xk-reuse.log)
OLD=""
off=0; while [ "$off" -lt 8 ]; do
  h=$(printf '%x' $((R1 + off*4096)))
  o=$(cat "/proc/$RPID/xk-pfn-$h" 2>/dev/null)
  pfn=$(echo "$o" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  OLD="$OLD $pfn"
  echo "BND_PAGE stage=reuse1 off=$off $o"
  off=$((off+1))
done
echo "BND_REUSE_OLD pids=$RPID pfns=$OLD"
touch /tmp/xk-go-reuse
i=0; while [ "$i" -lt 50 ]; do grep -q REUSE_FREED /tmp/xk-reuse.log 2>/dev/null && break; sleep 0.1; i=$((i+1)); done
for p in $OLD; do
  hp=$(printf '%x' "$p")
  o=$(cat "/proc/self/xk-count-$hp" 2>/dev/null)
  echo "BND_FRAME stage=freed in_pfn=$p $o"
done
i=0; while [ "$i" -lt 50 ]; do grep -q REUSE2 /tmp/xk-reuse.log 2>/dev/null && break; sleep 0.1; i=$((i+1)); done
R2=$(sed -n 's/^REUSE2 .*base=\([0-9]*\).*/\1/p' /tmp/xk-reuse.log)
NEW=""
off=0; while [ "$off" -lt 8 ]; do
  h=$(printf '%x' $((R2 + off*4096)))
  o=$(cat "/proc/$RPID/xk-pfn-$h" 2>/dev/null)
  pfn=$(echo "$o" | sed -n 's/.*pfn=\([0-9]*\).*/\1/p')
  NEW="$NEW $pfn"
  echo "BND_PAGE stage=reuse2 off=$off $o"
  off=$((off+1))
done
echo "BND_REUSE_NEW pfns=$NEW"
wait "$RP"; echo "BND_REUSE_EXIT=$?"
# --- permission / range ---
for va in ffffffffffff ffffff8000000000; do
  echo "BND_PERM va=$va $(cat /proc/self/xk-pfn-$va 2>/dev/null)"
done
echo "BND_OOB $(cat /proc/self/xk-count-100000 2>/dev/null)"
# --- rss probe ---
if [ -x /tmp/xk-rss-probe ]; then
  /tmp/xk-rss-probe > /tmp/xk-rss.log 2>&1
  echo "BND_RSS_EXIT=$?"
  grep -E 'RSS|VmRSS|stat24' /tmp/xk-rss.log | head -n 20
fi
cat /proc/meminfo 2>/dev/null | grep -i MemFree
echo "BND_END"
