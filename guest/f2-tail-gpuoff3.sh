#!/bin/sh
# F2 T20 tail: create a second window through the live browser CDP session,
# then capture same-session process identity. Never starts a second browser.
set -u
A=/run/x11/auth
export DISPLAY=:0 XAUTHORITY=$A
cnt() { xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*' | wc -l; }
echo "N1 before=$(xprop -root _NET_CLIENT_LIST 2>&1 | head -1) wins=$(cnt)"
/tmp/xk-xknewwindow create >/tmp/newwindow.log 2>&1
echo "NEWWWINDOW_RC=$?"
cat /tmp/newwindow.log
t=0
while [ "$t" -lt 60 ]; do
  sleep 5; t=$((t+5))
  echo "N2 t=$t wins=$(cnt)"
  [ "$(cnt)" -ge 2 ] && break
done
if [ "$(cnt)" -lt 2 ]; then
  echo "N3 CDP window was not mapped"
  echo "N4 SAME_BROWSER_WINDOW_UNAVAILABLE"
  exit 1
fi
echo "N6 $(xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo "N7 active=$(xprop -root _NET_ACTIVE_WINDOW 2>&1 | head -1) wins=$(cnt)"
echo PROC_IDENTITY_BEGIN
for p in $(ps w | grep '[c]hromium' | awk '{print $1}' | sort -u); do
  [ -r /proc/$p/status ] || continue
  echo "PROC_IDENTITY_PID=$p"
  grep -E '^(Name|Pid|PPid|Threads|State|VmRSS|VmHWM):' /proc/$p/status || true
  if grep -q '^VmRSS:' /proc/$p/status; then echo "PROC_RSS_STATUS=$p:available"; else echo "PROC_RSS_STATUS=$p:unavailable"; fi
  if [ -r /proc/$p/statm ]; then echo "PROC_STATM_PID=$p"; cat /proc/$p/statm; else echo "PROC_STATM_PID=$p:unavailable"; fi
done
echo PROC_IDENTITY_END
echo F2TAIL_DONE
