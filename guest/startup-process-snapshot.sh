#!/bin/sh
# Bounded, read-only snapshot for comparison within one QEMU boot.
set -u
echo "STARTUP_SNAPSHOT_BEGIN epoch=$(date +%s)"
count=0
for p in /proc/[0-9]*; do
    [ -r "$p/cmdline" ] || continue
    cmd=$(tr '\000' ' ' < "$p/cmdline" 2>/dev/null)
    case "$cmd" in
        *chromium*|*Xorg*|*jwm*) ;;
        *)
            # Chromium utility children may exec /proc/self/exe, so their
            # command line no longer contains the executable name.
            name=$(awk '/^Name:/{print $2; exit}' "$p/status" 2>/dev/null)
            case "$name" in chromium|chrome|chrome_crashpad*) ;; *) continue;; esac
            ;;
    esac
    count=$((count + 1))
    if [ "$count" -gt 40 ]; then echo 'STARTUP_SNAPSHOT_TRUNCATED=1'; break; fi
    pid=${p##*/}
    echo "STARTUP_PID=$pid"
    echo "CMD=$cmd"
    if [ -r "$p/status" ]; then
        awk '/^(Name|Pid|PPid|Threads|State):/{print}' "$p/status"
    fi
    if [ -r "$p/stat" ]; then
        # The parenthesized comm may contain spaces; field 3 starts at token 1.
        tail=$(sed 's/^[^)]*) //' "$p/stat" 2>/dev/null)
        echo "$tail" | awk '{print "STAT state=" $1 " ppid=" $2 " utime=" $12 " stime=" $13 " start=" $20}'
    fi
done
echo "STARTUP_PROCESS_COUNT=$count"
if [ -r /tmp/int.log ]; then
    echo "CHROMIUM_LOG_BYTES=$(wc -c < /tmp/int.log)"
    echo CHROMIUM_LOG_TAIL_BEGIN
    tail -n 20 /tmp/int.log
    echo CHROMIUM_LOG_TAIL_END
fi
echo STARTUP_SNAPSHOT_END
