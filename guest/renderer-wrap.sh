#!/bin/sh
# Renderer launch wrapper (measurement only).
# Chromium prepends this command to the renderer command line, so the first
# line is written at the real process-creation instant, before exec replaces
# this shell with the renderer (the pid is preserved across exec).
set -u
d=$(date +%s)
n=$(date +%N 2>/dev/null)
up=$(cat /proc/uptime 2>/dev/null | cut -d' ' -f1)
echo "RENDER-WRAP t=$d.$n up=$up pid=$$" >> /tmp/perf.log 2>/dev/null
exec "$@"
