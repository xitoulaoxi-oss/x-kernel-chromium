#!/bin/sh
# Single window on the JavaScript interaction page, software compositing.
#
# Same as x7-interaction.sh except --disable-gpu: the ANGLE/GL path is the one
# that sometimes never completes the first document load (see
# submission/local-finals-qual1/startup-defect.md).  The F2 chain is re-run with
# this launcher so the reliability batch and the functional chain describe the
# same configuration.
set -u
A=/run/x11/auth; P=/tmp/pri
U=/usr/share/kiosk/official/interaction.html
rm -rf $P; mkdir -p $P
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
echo "I0 $(ls -l $U 2>&1)"
setsid chromium ${XK_CDP_ARGS:-} --ozone-platform=x11 --no-sandbox --disable-gpu \
  --disable-vulkan --disable-features=Vulkan --user-data-dir=$P \
  --enable-logging=stderr file://$U >/tmp/int.log 2>&1 &
echo I1 started
t=0
while [ $t -lt 150 ]; do
  sleep 15; t=$((t+15))
  w=$(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*' | wc -l)
  echo "I2 t=$t procs=$(ps w | grep -c '[c]hromium') log=$(wc -c < /tmp/int.log) wins=$w"
  [ $t -ge 45 ] && [ "$w" -ge 1 ] && break
done
echo "I3 $(xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo I4
