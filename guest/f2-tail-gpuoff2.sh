#!/bin/sh
# F2 single-session tail: open the second window on the static index, then dump
# the browser process identity from the guest /proc.
#
# The window uses the existing profile; the identity portion captures /proc.
# Window ownership and lifetime are checked separately before and after the
# browser role probe. Failure to hand off is reported without a second profile.
set -u
A=/run/x11/auth
# Must be the profile the running interaction window owns (/tmp/pri, see
# x7-interaction.sh).  A different directory starts a second browser instance
# that is invisible to this session's CDP endpoint, so the new window could not
# be probed at all.
P=/tmp/pri
U=/usr/share/kiosk/official/index.html
GL="--ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl --disable-vulkan --disable-gpu --disable-features=Vulkan"
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
cnt() { xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*' | wc -l; }
echo "N1 before=$(xprop -root _NET_CLIENT_LIST 2>&1 | head -1) wins=$(cnt)"
setsid chromium --user-data-dir=$P $GL --new-window file://$U >/tmp/w2.log 2>&1 &
t=0
while [ $t -lt 60 ]; do
  sleep 10; t=$((t+10))
  echo "N2 t=$t wins=$(cnt) log2=$(wc -c < /tmp/w2.log)"
  [ "$(cnt)" -ge 2 ] && break
done
if [ "$(cnt)" -lt 2 ]; then
  echo "N3 no window from hand-off; w2.log follows"
  tail -n 40 /tmp/w2.log
  echo "N4 SAME_BROWSER_WINDOW_UNAVAILABLE"
  exit 1
fi
echo "N6 $(xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo "N7 active=$(xprop -root _NET_ACTIVE_WINDOW 2>&1 | head -1) wins=$(cnt) log1=$(wc -c </tmp/int.log)"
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
