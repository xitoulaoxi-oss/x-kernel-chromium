#!/bin/sh
# Round-21 bounded guest-side endpoint check.  Runs in parallel with the host
# gate and reports actual loopback results, independent of /proc/net/tcp.
set -u
i=0
while [ "$i" -lt 30 ]; do
  i=$((i+1))
  t=$(date +%s)
  h22=$(printf 'GET /json/version HTTP/1.0\r\n\r\n' | nc -w 2 127.0.0.1 9222 2>/dev/null | head -n 1)
  h23=$(printf 'GET /json/version HTTP/1.0\r\n\r\n' | nc -w 2 127.0.0.1 9223 2>/dev/null | head -n 1)
  [ -n "$h22" ] || h22=none
  [ -n "$h23" ] || h23=none
  echo "GUEST_EP t=$t i=$i port9222=$h22 port9223=$h23"
  case "$h22" in *200*) case "$h23" in *200*) break;; esac;; esac
  sleep 2
done
echo "GUEST_EP_END i=$i"
