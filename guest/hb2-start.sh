#!/bin/sh
# Start the console heartbeat in the background and return immediately.
# Output goes to /dev/console, which survives setsid, so the lines keep arriving
# after this script has exited.
pkill -f /tmp/xk-hb2.sh 2>/dev/null
setsid sh /tmp/xk-hb2.sh >/dev/console 2>&1 &
echo HB2_STARTED
