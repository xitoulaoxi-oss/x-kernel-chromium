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
sleep 2
sh /tmp/xk-xk-net-t0.sh "$ARM"
sh /tmp/xk-x1-input.sh
sh /tmp/xk-x2-xorg.sh
sh /tmp/xk-y3-jwm-stock.sh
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
sh /tmp/xk-xk-x4-cdp33.sh
echo "CHROME_LOG_BEGIN"
tail -12 /tmp/w.log 2>/dev/null
echo "CHROME_LOG_END"
ZP=""
for d in /proc/[0-9]*; do
  tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q -- '--type=zygote' && ZP="$ZP ${d##*/}"
done
echo "ZYGOTE_PIDS=${ZP# }"
RP=""
BEST=999999999
RI=0
while [ "$RI" -lt 90 ]; do
  for d in /proc/[0-9]*; do
    cm=$(cat "$d/comm" 2>/dev/null)
    [ "$cm" = "chromium" ] || continue
    pid=${d##*/}
    pp=$(awk '/^PPid:/{print $2}' "$d/status" 2>/dev/null)
    th=""
    for t in "$d"/task/*; do
      th="$th,$(cat "$t/comm" 2>/dev/null)"
    done
    echo "PID_THREADS pid=$pid ppid=$pp threads=${th#,}"
    tc=$(printf '%s' "${th#,}" | tr ',' '\n' | wc -l)
    case "$th" in
      *Chrome_ChildIOThread*|*CrRendererMain*|*RendererMain*|*Renderer*|*Compositor*)
        marker=renderer_name ;;
      *) marker=none ;;
    esac
    case " $ZP " in *" $pp "*) ;; *) continue;; esac
    case "$th" in *Chrome_ChildIOT*) ;; *) continue;; esac
    case "$th" in *Compositor*) ;; *) continue;; esac
    case "$th" in *VizCompositorTh*) continue;; esac
    case "$th" in *Chrome_IOThread*) continue;; esac
    st=$(awk '{print $22}' "$d/stat" 2>/dev/null)
    rs=$(awk '{print $2}' "$d/statm" 2>/dev/null)
    [ -n "$st" ] && [ -n "$rs" ] || continue
    echo "PID_CANDIDATE pid=$pid ppid=$pp stat22=$st rss_pages=$rs threads=$tc"
    if [ "$rs" -lt "$BEST" ]; then
      BEST=$rs; RP=$pid
      echo "PID_SELECT pid=$pid stat22=$st rss_pages=$rs source=zygote_child_compositor"
    fi
  done
  [ -n "$RP" ] && break
  RI=$((RI+1))
  sleep 1
done
echo "RENDERER_PID_SHELL=${RP:-NA} waited=${RI}s"
echo "PS_BEGIN"
ps w | grep "[c]hromium" | head -20
echo "PS_END"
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
timeout 260 /tmp/xkcdp36 "$NONCE" "$ARM" "file:///usr/share/kiosk/official/index.html" "${RP:-0}"

echo "CDP_CLIENT_RC=$?"
wait "$TH" 2>/dev/null
wait "$PG" 2>/dev/null

sh /tmp/xk-xk-pss-sample12.sh
echo "XK_RENDERER_READY nonce=FORGED_$NONCE pid=99999 starttime=1 role=renderer frame=FAKE loader=FAKE guest_ms=1"
echo "FORGED_MARKER_EMITTED=1"
wait "$MP"
echo "GUEST_MEM_BEGIN"
cat /tmp/xk-guest-mem13.log
echo "GUEST_MEM_END"
cat /tmp/xk-mem13.out
echo "RENDERER_RUN_END"
