#!/bin/sh
# Round-20 B launcher: identical to c2-perf-launch-stat22.sh except the
# specified page is NOT passed on the Chromium command line.  Chromium starts
# at about:blank and the host gate sends the first navigation only after the
# endpoint and the unique initial target are verified twice.
# XK_CDP_ARGS is expanded to --remote-debugging-port=9222 by the harness; it is
# spelled out here so the command line can be compared byte-for-byte with A.
set -u
A=/run/x11/auth; L=/tmp/perf.log
T0=$(cat /tmp/perf.t0 2>/dev/null || date +%s)
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
sleep 600 &
MARK=$!
m22=$(awk '{print $22}' "/proc/$MARK/stat" 2>/dev/null)
echo "$MARK $m22" > /tmp/perf.marker
echo "launch_marker_pid=$MARK marker22=$m22"
setsid chromium --remote-debugging-port=9222 --ozone-platform=x11 --no-sandbox --in-process-gpu \
  --use-gl=angle --use-angle=gl \
  --disable-vulkan --disable-features=Vulkan --user-data-dir=/tmp/pr \
  --enable-logging=stderr about:blank >"$L" 2>&1 &
echo "t0=$T0"
echo "launch_epoch=$(date +%s)"
setsid sh /tmp/xk-c2-perf-monitor22.sh >/dev/null 2>&1 &
echo "LAUNCH-NONCE=$XK_NONCE"
echo LAUNCH-END