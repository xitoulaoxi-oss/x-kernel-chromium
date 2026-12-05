#!/bin/sh
# Step 4: window 1, the committee's index page, launched the way the successful
# single-window session did.  --disable-dev-shm-usage is deliberately NOT added:
# it was absent from every run that painted a page.
set -u
A=/run/x11/auth; P=/tmp/pr
U=/usr/share/kiosk/official/index.html
rm -rf $P; mkdir -p $P
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
setsid chromium ${XK_CDP_ARGS:-} --no-first-run --no-default-browser-check --disable-background-networking --disable-sync --disable-default-apps --disable-component-update --ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl --disable-vulkan --disable-gpu --disable-features=Vulkan,SpareRendererForSitePerProcess --user-data-dir=$P --remote-debugging-address=0.0.0.0 --remote-debugging-port=9222 --remote-allow-origins=* --enable-logging=stderr file://$U >/tmp/w.log 2>&1 &
echo W1 started
# A window from this exact launcher must be mapped and published by JWM.
# The guest CDP client checks the actual renderer and official page separately.
browser_pid=$!
echo "BROWSER_PID=$browser_pid"
t=0
while :; do
  for wid in $(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*'); do
    owner=$(xprop -id "$wid" _NET_WM_PID 2>/dev/null | awk '{print $NF}')
    [ "$owner" = "$browser_pid" ] || continue
    echo "W2 mapped=$wid pid=$owner polls=$t"
    break 2
  done
  [ "$t" -lt 600 ] && kill -0 "$browser_pid" 2>/dev/null ||
    { echo "CHROMIUM_WINDOW_READINESS_FAILED pid=$browser_pid polls=$t"; exit 1; }
  sleep 0.25
  t=$((t+1))
done
echo "W3 $(xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo "W4 active=$(xprop -root _NET_ACTIVE_WINDOW 2>&1 | head -1)"
echo W5
