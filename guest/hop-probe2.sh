#!/bin/sh
# Layered guest probe: guest 9222 (Chromium) and 9223 (relay) separately.
set -u
echo "HOP2_BEGIN epoch=$(date +%s.%N 2>/dev/null || date +%s)"
for port in 9222 9223; do
  if command -v wget >/dev/null 2>&1; then
    wget -T 3 -S -q -O /tmp/hop-$port.body "http://127.0.0.1:$port/json/version" 2>/tmp/hop-$port.err
    rc=$?
    size=$(wc -c < /tmp/hop-$port.body 2>/dev/null || echo 0)
    status=$(grep -o 'HTTP/[0-9.]* [0-9]*' /tmp/hop-$port.err 2>/dev/null | head -n 1)
    head=$(head -c 60 /tmp/hop-$port.body 2>/dev/null | tr '\n' ' ')
    echo "GUEST_HOP2 port=$port tool=wget rc=$rc size=$size status=$status head=$head"
  else
    printf 'GET /json/version HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n' | nc -w 3 127.0.0.1 "$port" >/tmp/hop-$port.body 2>/tmp/hop-$port.err
    rc=$?; size=$(wc -c < /tmp/hop-$port.body 2>/dev/null || echo 0)
    err=$(head -n 1 /tmp/hop-$port.err 2>/dev/null)
    echo "GUEST_HOP2 port=$port tool=nc rc=$rc size=$size err=$err"
  fi
done
echo "HOP2_END epoch=$(date +%s.%N 2>/dev/null || date +%s)"
