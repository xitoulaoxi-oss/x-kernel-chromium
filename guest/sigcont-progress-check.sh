#!/bin/sh
# Controlled process-progress test; run only inside the disposable guest.
set -u
target=/tmp/xk-sigcont-target.log
control=/tmp/xk-sigcont-control.log
: > "$target"
: > "$control"
worker() { while :; do echo tick >> "$1"; sleep 1; done; }
worker "$target" & target_pid=$!
worker "$control" & control_pid=$!
sleep 4
before=$(wc -l < "$target")
kill -STOP "$target_pid"; stop_rc=$?
sleep 3
frozen1=$(wc -l < "$target")
control1=$(wc -l < "$control")
sleep 2
frozen2=$(wc -l < "$target")
kill -CONT "$target_pid"; cont_rc=$?
sleep 4
after=$(wc -l < "$target")
control2=$(wc -l < "$control")
alive=no; kill -0 "$target_pid" 2>/dev/null && alive=yes
echo "SIGCONT_PROGRESS before=$before frozen1=$frozen1 frozen2=$frozen2 after=$after control1=$control1 control2=$control2 stop_rc=$stop_rc cont_rc=$cont_rc alive=$alive"
kill -KILL "$target_pid" "$control_pid" 2>/dev/null || true
if [ "$stop_rc" -ne 0 ] || [ "$cont_rc" -ne 0 ] || [ "$control2" -le "$control1" ] || [ "$frozen1" -ne "$frozen2" ]; then
    echo SIGCONT_PROGRESS_INCONCLUSIVE
    exit 2
fi
if [ "$after" -gt "$frozen2" ]; then
    echo SIGCONT_PROGRESS_PASS
    exit 0
fi
echo SIGCONT_PROGRESS_FAIL
exit 1
