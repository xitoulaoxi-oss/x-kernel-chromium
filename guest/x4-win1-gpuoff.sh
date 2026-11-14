#!/bin/sh
# Candidate B fix: run GPU work inside the browser process, removing the
# cross-process GPU initialization handshake that can leave no window.
set -u
A=/run/x11/auth; P=/tmp/pr; U=/usr/share/kiosk/official/index.html
rm -rf $P; mkdir -p $P
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
setsid chromium ${XK_CDP_ARGS:-} --ozone-platform=x11 --no-sandbox --disable-gpu \
  --use-gl=angle --use-angle=gl --disable-vulkan --disable-features=Vulkan --remote-debugging-address=0.0.0.0 --remote-allow-origins=* \
  --user-data-dir=$P --enable-logging=stderr file://$U >/tmp/w.log 2>&1 &
echo W1IP started
t=0
while [ $t -lt 150 ]; do
  sleep 15; t=$((t+15))
  # A stuck X server must not hang the whole harness script: bound every X
  # query so the launcher always returns and the startup gate can act.
  w=$(timeout 5 xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*' | wc -l)
  echo "W2IP t=$t procs=$(ps w | grep -c '[c]hromium') log=$(wc -c < /tmp/w.log) wins=$w"
  [ $t -ge 45 ] && [ "$w" -ge 1 ] && break
done
echo "W3IP $(timeout 5 xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo W4IP
