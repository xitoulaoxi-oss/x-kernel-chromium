#!/bin/sh
# Controlled crash/freeze injection for a Chromium child.
# usage: fault-renderer.sh crash|kill|stop|cont
#
# Target selection.  This build does not rewrite the child argv (see
# c2-perf-monitor.sh), so `--type=renderer` is not reliable; the fallback is a
# chromium process whose parent is also chromium and that owns more than one
# thread.  A renderer is preferred when the argv does carry the type.
#
# Why the state is read here: a SIGSEGV can be swallowed by the process's own
# crash handler, and a stopped pid can disappear before the next console step.
# Reading /proc/<pid>/stat field 3 immediately after the signal is what makes
# "the target really changed state" a fact instead of an assumption.  The third
# field is the state letter (R/S/D/T/Z), not /proc/<pid>/status, which this
# kernel does not always expose for a stopped task.
set -u
action=${1:-crash}
pidfile=/tmp/xk-fault-pid

state_of() {
  [ -r "/proc/$1/stat" ] || { echo unavailable; return; }
  set -- $(cat "/proc/$1/stat" 2>/dev/null)
  echo "${3:-unknown}"
}

pick() {
  best=''; best_score=-1
  for d in /proc/[0-9]*; do
    [ -r "$d/status" ] || continue
    comm=$(cat "$d/comm" 2>/dev/null) || continue
    [ "$comm" = chromium ] || continue
    pid=${d##*/}
    ppid=$(awk '/^PPid:/{print $2}' "$d/status" 2>/dev/null)
    threads=$(awk '/^Threads:/{print $2}' "$d/status" 2>/dev/null)
    pcomm=$(cat "/proc/$ppid/comm" 2>/dev/null)
    [ "$pcomm" = chromium ] || continue
    [ "${threads:-0}" -gt 1 ] || continue
    cmd=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null) || cmd=''
    case "$cmd" in
      *--type=renderer*) echo "$pid"; return 0 ;;
    esac
    # Fallback ranking: the process that actually painted the page has burned the
    # most CPU.  A zygote or a preload helper is nearly idle, so picking "the
    # first chromium child" can stop the wrong process (and that process may exit
    # on its own, which then looks like "the stopped pid disappeared").
    cpu=$(awk '{print $14 + $15}' "$d/stat" 2>/dev/null) || cpu=0
    case "$cpu" in ''|*[!0-9]*) cpu=0 ;; esac
    if [ "$cpu" -gt "$best_score" ]; then
      best_score=$cpu
      best=$pid
    fi
  done
  [ -n "$best" ] || return 1
  echo "$best"
}

case "$action" in
  crash|kill|stop)
    p=''
    if [ "$action" = kill ]; then
      # Reuse the process the previous step already selected; picking again could
      # hit a different child and would not prove the injected target exited.
      p=$(cat "$pidfile" 2>/dev/null || true)
      [ -n "$p" ] && kill -0 "$p" 2>/dev/null || p=''
    fi
    [ -n "$p" ] || p=$(pick) || { echo "FAULT_NO_RENDERER"; exit 1; }
    echo "$p" > "$pidfile"
    case "$action" in
      crash) sig=SEGV ;;
      kill) sig=KILL ;;
      *) sig=STOP ;;
    esac
    kill -$sig "$p" 2>/dev/null
    rc=$?
    sleep 1
    st=$(state_of "$p")
    echo "FAULT_${action} pid=$p signal=$sig rc=$rc state_after=$st"
    ;;
  cont)
    p=$(cat "$pidfile" 2>/dev/null || true)
    if [ -n "$p" ] && kill -CONT "$p" 2>/dev/null; then
      sleep 1
      echo "FAULT_CONT pid=$p state_after=$(state_of "$p")"
    else
      echo "FAULT_CONT_NONE pid=${p:-none}"
    fi
    ;;
  stopall)
    # The child argv is not rewritten on this build, so a single renderer cannot
    # be named from the guest.  Stopping the whole chromium-child set is the
    # defensible version of "freeze the renderers": the page must stop answering.
    pids=''
    for d in /proc/[0-9]*; do
      [ -r "$d/status" ] || continue
      [ "$(cat "$d/comm" 2>/dev/null)" = chromium ] || continue
      th=$(awk '/^Threads:/{print $2}' "$d/status" 2>/dev/null)
      [ "${th:-0}" -gt 1 ] || continue
      pp=$(awk '/^PPid:/{print $2}' "$d/status" 2>/dev/null)
      # Only children of another chromium process: this excludes the browser
      # itself (ppid=1).  Stopping the browser would kill CDP and make the
      # "resume" half of the experiment impossible.
      [ "$(cat "/proc/$pp/comm" 2>/dev/null)" = chromium ] || continue
      pids="$pids ${d##*/}"
    done
    [ -n "$pids" ] || { echo "FAULT_STOPALL none"; exit 1; }
    echo "$pids" > /tmp/xk-fault-pids
    for q in $pids; do kill -STOP "$q" 2>/dev/null || true; done
    echo "FAULT_STOPALL pids=$pids"
    ;;
  contall)
    pids=$(cat /tmp/xk-fault-pids 2>/dev/null || true)
    done_list=''; fail_list=''
    for q in $pids; do
      if kill -CONT "$q" 2>/dev/null; then done_list="$done_list $q"; else fail_list="$fail_list $q"; fi
    done
    echo "FAULT_CONTALL resumed=$done_list failed=$fail_list"
    ;; 
  *) echo "usage: $0 crash|kill|stop|cont|stopall|contall"; exit 2 ;;
esac
