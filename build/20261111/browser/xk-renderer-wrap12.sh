#!/bin/sh
# Creation-instant reference only. NOT a completion marker (task book 09 forbids it).
set -u
d=$(date +%s)
up=$(cat /proc/uptime 2>/dev/null | cut -d' ' -f1)
echo "XK_RENDERER_ARM pid=$$ epoch=$d uptime=$up role=renderer" >> /tmp/xk-renderer-arm.log 2>/dev/null
exec "$@"
