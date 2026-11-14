#!/bin/sh
set -u
echo BID_BEGIN utc=$(date -u +%s)
echo INDEX_BYTES=$(wc -c < /usr/share/kiosk/official/index.html)
echo INDEX_SHA=$(sha256sum /usr/share/kiosk/official/index.html | cut -d' ' -f1)
echo CHROMIUM_PIDS
for p in /proc/[0-9]*; do
  pid=${p#/proc/}
  [ -r "$p/cmdline" ] || continue
  c=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  case "$c" in *chromium*)
    echo "PID=$pid PPID=$(awk '{print $4}' $p/stat 2>/dev/null) START=$(awk '{print $22}' $p/stat 2>/dev/null) STATE=$(awk '{print $3}' $p/stat 2>/dev/null) THREADS=$(awk '/^Threads:/{print $2}' $p/status 2>/dev/null) CMD=$c";;
  esac
done
echo BROWSER_MAIN
for p in /proc/[0-9]*; do
  c=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  case "$c" in *--remote-debugging-port=9222*)
    echo "MAIN=${p#/proc/} UDD_COUNT=$(echo "$c" | grep -o -- '--user-data-dir=[^ ]*' | wc -l) UDD_LAST=$(echo "$c" | grep -o -- '--user-data-dir=[^ ]*' | tail -1) CMD=$c";;
  esac
done
echo LISTEN_OWNER
(command -v netstat >/dev/null && netstat -ltnp 2>&1 | grep -E ':(9222|9223) ') || true
(command -v ss >/dev/null && ss -ltnp 2>&1 | grep -E ':(9222|9223) ') || true
for port in 9222 9223; do
  hex=$(printf '%04X' $port)
  inode=$(awk -v p=":$hex" '$2 ~ p {print $10}' /proc/net/tcp | head -1)
  echo "PORT=$port INODE=$inode"
  [ -n "$inode" ] || continue
  for p in /proc/[0-9]*; do
    for f in "$p"/fd/*; do
      [ "$(readlink "$f" 2>/dev/null)" = "socket:[$inode]" ] && echo "OWNER_PID=${p#/proc/} OWNER_COMM=$(cat $p/comm 2>/dev/null)"
    done
  done
done
echo PERF_LOG_BYTES=$(wc -c < /tmp/perf.log 2>/dev/null)
echo PERF_TAIL
tail -n 60 /tmp/perf.log 2>/dev/null
echo BID_END
