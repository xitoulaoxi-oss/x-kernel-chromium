#!/bin/sh
# The same script runs before and after the host obtains Chromium process roles.
set -u
export DISPLAY=:0 XAUTHORITY=/run/x11/auth
echo F2_WINDOW_ID_BEGIN
active=$(xprop -root _NET_ACTIVE_WINDOW 2>/dev/null | grep -o '0x[0-9a-f]*' | head -1)
[ -n "$active" ] && echo "F2_ACTIVE id=$active"
for wid in $(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*'); do
    pid=$(xprop -id "$wid" _NET_WM_PID 2>/dev/null | sed -n 's/.*= *\([0-9][0-9]*\).*/\1/p')
    case "$pid" in ''|*[!0-9]*) continue ;; esac
    [ -r "/proc/$pid/stat" ] || continue
    # The command field may contain spaces; field 22 is field 20 after ') '.
    start=$(sed 's/^.*) //' "/proc/$pid/stat" | awk '{print $20}')
    case "$start" in ''|*[!0-9]*) continue ;; esac
    echo "F2_WINDOW id=$wid pid=$pid start=$start"
done
echo F2_WINDOW_ID_END
