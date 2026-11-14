#!/bin/sh
# Dump every chromium process with its argv, procfs state and CPU, so a fault
# injector can pick a real renderer instead of guessing.
for d in /proc/[0-9]*; do
  [ -r "$d/cmdline" ] || continue
  c=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null) || continue
  case "$c" in *chromium*) ;; *) continue ;; esac
  pid=${d##*/}
  st=$(awk '{print "state=" $3 " utime=" $14 " stime=" $15}' "$d/stat" 2>/dev/null) || st='state=?'
  th=$(awk '/^Threads:/{print $2}' "$d/status" 2>/dev/null) || th=?
  pp=$(awk '/^PPid:/{print $2}' "$d/status" 2>/dev/null) || pp=?
  echo "CH pid=$pid ppid=$pp threads=$th $st :: $c"
done
echo CH_LIST_END
