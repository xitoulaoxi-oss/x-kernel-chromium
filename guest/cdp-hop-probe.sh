#!/bin/sh
# Bounded three-hop probe: guest 9222, guest 9223 (host hop is probed host-side).
# Records exit code, byte count, first response line and first stderr line per hop.
set -u
T=$(date +%s.%N 2>/dev/null || date +%s)
echo "HOP_BEGIN epoch=$T"
for port in 9222 9223; do
  printf 'GET /json/version HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n' | nc -w 2 127.0.0.1 "$port" >/tmp/hop-$port.out 2>/tmp/hop-$port.err
  rc=$?
  bytes=$(wc -c < /tmp/hop-$port.out 2>/dev/null || echo 0)
  echo "GUEST_HOP port=$port rc=$rc bytes=$bytes"
  echo "GUEST_HOP_HEAD port=$port:$(sed -n '1p' /tmp/hop-$port.out 2>/dev/null)"
  echo "GUEST_HOP_ERR port=$port:$(sed -n '1p' /tmp/hop-$port.err 2>/dev/null)"
done
echo "HOP_END epoch=$(date +%s.%N 2>/dev/null || date +%s)"
