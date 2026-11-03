#!/bin/sh
# Probe existing procfs/epoll interfaces on the running guest. Read-only.
set -u
xp=$(ps w | awk '/[X]org :0/ {print $1; exit}')
echo XPID=$xp
if [ -z "$xp" ]; then echo NO_XORG; exit 0; fi
echo FD_BEGIN
for f in /proc/$xp/fd/*; do [ -e "$f" ] || continue; echo "$f -> $(readlink "$f" 2>&1)"; done
echo FD_END
echo FDINFO_BEGIN
if [ -d /proc/$xp/fdinfo ]; then
  for f in /proc/$xp/fdinfo/*; do echo "== $f"; cat "$f" 2>&1; done
else
  echo FDINFO_DIR_MISSING
fi
echo FDINFO_END
