#!/bin/sh
# Guest perf part 2 (starttime variant): configuration C unchanged.  A marker
# process is created at the launch instant so the renderer's kernel creation
# timestamp (procfs stat field 22) has an anchor in the same clock domain.
set -u
A=/run/x11/auth; U=/usr/share/kiosk/official/index.html; L=/tmp/perf.log
T0=$(cat /tmp/perf.t0 2>/dev/null || date +%s)
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
sleep 600 &
MARK=$!
m22=$(awk '{print $22}' "/proc/$MARK/stat" 2>/dev/null)
echo "$MARK $m22" > /tmp/perf.marker
echo "launch_marker_pid=$MARK marker22=$m22"
setsid chromium ${XK_CDP_ARGS:-} --ozone-platform=x11 --no-sandbox --in-process-gpu \
  --use-gl=angle --use-angle=gl \
  --disable-vulkan --disable-features=Vulkan --user-data-dir=/tmp/pr \
  --enable-logging=stderr file://$U >"$L" 2>&1 &
echo "t0=$T0"
echo "launch_epoch=$(date +%s)"
setsid sh /tmp/xk-c2-perf-monitor22.sh >/dev/null 2>&1 &
echo "LAUNCH-NONCE=$XK_NONCE"
echo LAUNCH-END