#!/bin/sh
# Diagnostic leak session: a page that retains a bounded 64 MiB JS allocation and
# releases it; the phase:heap series is written into the h1/title for the probe.
set -u
A=/run/x11/auth; P=/tmp/pr; U=/tmp/xk-diag.html
wget -q -O "$U" "${XK_HTTP}/diag-leak.html" || { echo DIAG_FETCH_FAILED; exit 1; }
echo "DIAG page=$U bytes=$(wc -c < "$U")"
rm -rf $P; mkdir -p $P
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
setsid chromium ${XK_CDP_ARGS:-} --ozone-platform=x11 --no-sandbox --in-process-gpu   --use-gl=angle --use-angle=gl --disable-vulkan --disable-features=Vulkan   --user-data-dir=$P --enable-logging=stderr "file://$U" >/tmp/w.log 2>&1 &
echo DIAG_LAUNCHED
