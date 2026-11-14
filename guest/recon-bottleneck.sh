#!/bin/sh
# Read-only reconnaissance for the cross-layer bottleneck (v4 S4).
set -u
echo RECON-BEGIN
echo "--- fontconfig ---"
ls -la /var/cache/fontconfig 2>/dev/null | head -5
which fc-cache fc-list 2>/dev/null
fc-list 2>/dev/null | wc -l
echo "--- fonts ---"
ls /usr/share/fonts 2>/dev/null
du -sh /usr/share/fonts 2>/dev/null
echo "--- chromium ---"
du -sh /usr/lib/chromium 2>/dev/null
ls -la /usr/lib/chromium/chromium 2>/dev/null
echo "--- x11 extensions ---"
DISPLAY=:0 XAUTHORITY=/run/x11/auth xdpyinfo 2>/dev/null | sed -n '/number of extensions/,/default screen/p' | head -20
echo "--- tmpfs ---"
mount 2>/dev/null | grep -E 'tmpfs|shm' | head -5
df -h /tmp /dev/shm 2>/dev/null
echo "--- mem ---"
head -2 /proc/meminfo
echo RECON-END
