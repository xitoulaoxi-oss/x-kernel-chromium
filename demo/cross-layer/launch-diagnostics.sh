#!/bin/sh
set -eu
app=/tmp/xk-cross-layer
url=http://127.0.0.1:8092
mkdir -p "$app"
wget -q -O "$app/index.html" "$XK_HTTP/xk-diagnostics.html"
wget -q -O "$app/guest-http.sh" "$XK_HTTP/guest-http.sh"
wget -q -O "$app/socket-epoll-check" "$XK_HTTP/socket-epoll-check"
wget -q -O "$app/probe.token" "$XK_HTTP/socket-probe.token"
echo "61d22a03888f0272be144b05f60b45c605f3dbb43427a88cbd55d90bef7bb768  $app/socket-epoll-check" | sha256sum -c -
chmod +x "$app/socket-epoll-check" "$app/guest-http.sh"
setsid nc -lk -s 127.0.0.1 -p 8092 -e timeout 25 "$app/guest-http.sh" </dev/null >/tmp/xk-diagnostics-http.log 2>&1 &
sleep 1
wget -q -O /dev/null "$url/" || { cat /tmp/xk-diagnostics-http.log; echo XK_DIAGNOSTICS_HTTP_FAILED; exit 1; }
export DISPLAY=:0 XAUTHORITY=/run/x11/auth LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
setsid chromium --ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl --disable-vulkan \
  --disable-gpu --disable-features=Vulkan --user-data-dir=/tmp/xk-diagnostics-profile \
  --remote-debugging-port=9222 --remote-debugging-address=0.0.0.0 --remote-allow-origins='*' \
  --window-position=0,0 --window-size=1024,768 --no-first-run --enable-logging=stderr \
  "$url/" >/tmp/xk-diagnostics-browser.log 2>&1 </dev/null &
echo XK_DIAGNOSTICS_BROWSER_STARTED
