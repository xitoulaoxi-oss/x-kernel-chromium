#!/bin/sh
# One-shot read-only observation while the first navigation is stuck.
# Reports per-process and per-thread states from the existing procfs only.
set -u
echo STALLDUMP-BEGIN
echo "loadavg=$(cat /proc/loadavg 2>/dev/null || echo unavailable)"
for p in /proc/[0-9]*; do
  cmd=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  case "$cmd" in
    *chromium*|*chrome*) ;;
    *) continue;;
  esac
  pid=$(basename "$p")
  st=$(awk '/^State:/{print $2}' "$p/status" 2>/dev/null)
  th=$(awk '/^Threads:/{print $2}' "$p/status" 2>/dev/null)
  type=browser
  case "$cmd" in
    *--type=renderer*) type=renderer;;
    *--type=zygote*) type=zygote;;
    *--type=utility*) type=utility;;
    *--type=*) type=child;;
  esac
  echo "P pid=$pid type=$type state=$st status_threads=$th"
  n=0; r=0; s=0; o=0
  for t in "$p"/task/[0-9]*; do
    [ -r "$t/stat" ] || continue
    ts=$(awk '{print $3}' "$t/stat" 2>/dev/null)
    n=$((n+1))
    case "$ts" in
      R) r=$((r+1));;
      S) s=$((s+1));;
      *) o=$((o+1));;
    esac
  done
  echo "T pid=$pid task_threads=$n run_r=$r sleep_s=$s other=$o"
done
echo "--- ensureconnected ---"
grep -h 'EnsureConnected' /tmp/w.log /tmp/int.log 2>/dev/null | tail -4
echo "--- windows ---"
DISPLAY=:0 XAUTHORITY=/run/x11/auth xprop -root _NET_CLIENT_LIST 2>&1 | head -2
echo STALLDUMP-END
