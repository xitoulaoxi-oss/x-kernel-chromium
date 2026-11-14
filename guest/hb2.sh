#!/bin/sh
# Heartbeat printed on the guest console (not to a log file).
#
# The 30-minute hold has no planned activity, so "console silent" and "session
# dead" look identical from the host.  One line every 30 s makes the hold
# observable and lets the load driver tell a quiet session from a stalled one.
while :; do
  c=$(ps w 2>/dev/null | grep -c "[c]hromium")
  m=$(free -m 2>/dev/null | awk '/Mem:/{print $3}')
  echo "HB2 t=$(date +%s) chrome=$c mem_mb=$m"
  sleep 30
done
