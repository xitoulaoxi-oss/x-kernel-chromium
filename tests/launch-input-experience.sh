#!/bin/sh
set -eu
wget -q -O /tmp/input-experience.html "$XK_HTTP/input-experience.html"
echo "INPUT_PROBE_PAGE $(sha256sum /tmp/input-experience.html)"
if wget -q -O /tmp/input-wheel-evdev "$XK_HTTP/input-wheel-evdev" 2>/dev/null; then
  chmod +x /tmp/input-wheel-evdev
  for event in /sys/class/input/event*; do
    case "$(cat "$event/device/name" 2>/dev/null)" in
      *Mouse*)
        ( sleep 3; exec /tmp/input-wheel-evdev "/dev/input/${event##*/}" ) &
        break ;;
    esac
  done
fi
export DISPLAY=:0 XAUTHORITY=/run/x11/auth LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
if [ "${XK_WHEEL_COMPAT:-0}" = 1 ]; then
  set -- --disable-high-precision-scrolling
  echo "INPUT_PROBE_WHEEL_COMPAT $1"
else
  set --
fi
setsid chromium --ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl --disable-vulkan \
  --disable-gpu --disable-features=Vulkan --user-data-dir=/tmp/input-experience-profile \
  --remote-debugging-port=9222 --remote-debugging-address=0.0.0.0 --remote-allow-origins='*' \
  --window-position=20,24 --window-size=900,620 --enable-logging=stderr \
  "$@" file:///tmp/input-experience.html >/tmp/input-experience-browser.log 2>&1 </dev/null &
echo INPUT_PROBE_BROWSER_STARTED
