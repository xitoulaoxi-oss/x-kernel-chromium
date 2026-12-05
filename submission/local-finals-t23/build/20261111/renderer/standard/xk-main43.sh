#!/bin/sh
# Task book 10 engineering smoke driver (guest side).
set -u
H=http://10.0.2.2:PORT_TOKEN
NONCE=NONCE_TOKEN
ARM=ARM_TOKEN
echo "RENDERER_RUN_BEGIN nonce=$NONCE arm=$ARM epoch=$(date +%s)"
mkdir -p /usr/share/kiosk/official
for n in index.html cdp-policy.sh x1-input.sh x2-xorg.sh y3-jwm-stock.sh \
         xk-x4-cdp33.sh xk-net-t0.sh xk-mem13.sh xk-pss-sample12.sh; do
  wget -q -O "/tmp/xk-$n" "$H/$n" || echo "FETCH_FAIL $n"
done
wget -q -O /tmp/xkcdp36 "$H/xkcdp36" || echo "FETCH_FAIL xkcdp36"
chmod +x /tmp/xkcdp36
echo "PAGE_PRE_BEGIN"
ls -l /usr/share/kiosk/official/ 2>/dev/null || echo NO_DIR
sha256sum /usr/share/kiosk/official/index.html 2>/dev/null || echo NO_PAGE
dd if=/usr/share/kiosk/official/index.html of=/dev/null bs=4096 2>&1 | tail -1 || echo DD_FAIL
echo "PAGE_PRE_END"
wget -q -O /usr/share/kiosk/official/index.html "$H/index.html" && echo "PAGE_OK index=$(wc -c < /usr/share/kiosk/official/index.html)" || echo PAGE_FAIL
sh /tmp/xk-cdp-policy.sh 2>&1 | head -8
sh /tmp/xk-xk-mem13.sh DUR_TOKEN > /tmp/xk-mem13.out 2>&1 &
MP=$!
echo "MEM_SAMPLER_PID=$MP"
# Wait only for the sampler's first line, bounded by the old 2 s budget.
i=0
while [ "$i" -lt 40 ]; do
  grep -q '^[0-9][0-9]*\.' /tmp/xk-guest-mem13.log 2>/dev/null && break
  sleep 0.05
  i=$((i+1))
done
echo "MEM_READY_WAIT_LOOPS=$i"
sh /tmp/xk-x1-input.sh
sh /tmp/xk-xk-net-t0.sh "$ARM" &
NP=$!
echo "NET_PRELOAD_BG_PID=$NP"
sh /tmp/xk-x2-xorg.sh || exit 1
sh /tmp/xk-y3-jwm-stock.sh || exit 1
wait "$NP"
echo "NET_PRELOAD_JOINED rc=$?"
case "$ARM" in
  before)
    echo "ARM_MODE=before no added work"
    ;;
  control)
    echo "ARM_MODE=control sleep_before_launch=5s"
    sleep 5
    ;;
  preload)
    PT0=$(date +%s)
    echo "PRELOAD_BEGIN"
    dd if=/usr/share/kiosk/official/index.html of=/dev/null bs=4096 2>/dev/null
    dd if=/usr/lib/chromium/chromium of=/dev/null bs=1M 2>/dev/null
    PT1=$(date +%s)
    echo "PRELOAD_END elapsed_s=$((PT1-PT0))"
    ;;
  *)
    echo "ARM_MODE=unknown arm=$ARM"
    ;;
esac
# Wheel first-notch: Chromium X11 high-precision scrolling records the first
# axis value as a baseline and emits zero displacement. Disable it so the
# first wheel notch reaches the page (single userland variable).
export XK_CDP_ARGS="--disable-high-precision-scrolling"
echo "XK_WHEEL_FIX $XK_CDP_ARGS"
sh /tmp/xk-xk-x4-cdp33.sh || exit 1
echo "CHROME_LOG_BEGIN"
tail -12 /tmp/w.log 2>/dev/null
echo "CHROME_LOG_END"
BP=$(for d in /proc/[0-9]*; do
  tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q -- '--remote-debugging-port=9222' && { echo "${d##*/}"; break; }
done)
echo "BROWSER_PID=${BP:-NA}"
(
  sleep 45
  echo PROGRESS_BEGIN
  a=$(awk '{print $14, $15}' /proc/${BP:-0}/stat 2>/dev/null)
  v1=$(awk '/^voluntary_ctxt_switches/{print $2}' /proc/${BP:-0}/status 2>/dev/null)
  n1=$(awk '/^nonvoluntary_ctxt_switches/{print $2}' /proc/${BP:-0}/status 2>/dev/null)
  sleep 10
  b=$(awk '{print $14, $15}' /proc/${BP:-0}/stat 2>/dev/null)
  v2=$(awk '/^voluntary_ctxt_switches/{print $2}' /proc/${BP:-0}/status 2>/dev/null)
  n2=$(awk '/^nonvoluntary_ctxt_switches/{print $2}' /proc/${BP:-0}/status 2>/dev/null)
  echo "BROWSER_PROGRESS before=$a after=$b voluntary=$v1->$v2 nonvoluntary=$n1->$n2"
  echo "LIST_NOW $(wget -qO- http://127.0.0.1:9222/json/list 2>/dev/null | tr -d '\n' | head -c 400)"
  echo PROGRESS_END
) &
PG=$!
(
  sleep 40
  echo BROWSER_THREADS_BEGIN
  for t in /proc/${BP:-0}/task/*; do
    st=$(awk '/^State:/{print $2}' "$t/status" 2>/dev/null)
    cm=$(cat "$t/comm" 2>/dev/null)
    wc=$(cat "$t/wchan" 2>/dev/null)
    echo "THREAD ${t##*/} comm=${cm:-NA} state=${st:-NA} wchan=${wc:-NA}"
  done
  echo BROWSER_THREADS_END
) &
TH=$!
timeout 260 /tmp/xkcdp36 "$NONCE" "$ARM" "file:///usr/share/kiosk/official/index.html" 0

echo "CDP_CLIENT_RC=$?"
# Sample the process population at the verified readiness event as well as
# in all original five late rounds. Carry the actual early peak forward.
sh /tmp/xk-xk-pss-sample12.sh 1 1 0 > /tmp/xk-early-pss.out
cat /tmp/xk-early-pss.out
startup_peak=$(sed -n 's/^PSS_PEAK peak_pss_kb=//p' /tmp/xk-early-pss.out)
case "$startup_peak" in ''|*[!0-9]*) exit 1;; esac
wait "$TH" 2>/dev/null
wait "$PG" 2>/dev/null

sh /tmp/xk-xk-pss-sample12.sh 2 5 "$startup_peak"
wait "$MP"
echo "GUEST_MEM_BEGIN"
cat /tmp/xk-guest-mem13.log
echo "GUEST_MEM_END"
cat /tmp/xk-mem13.out
echo "RENDERER_RUN_END"
