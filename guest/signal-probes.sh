#!/bin/sh
# Run the signal probes; each wrapper prints a PROGRESS line and a verdict.
set -u
echo SIGNAL-PROBES-BEGIN
echo "--- shell progress ---"
sh /tmp/xk-sigcont-progress-check.sh; echo shell_rc=$?
echo "--- thread group ---"
sh /tmp/xk-sigstop-thread-group-check.sh; echo group_rc=$?
echo "--- blocking ---"
sh /tmp/xk-sigstop-blocking-check.sh; echo blocking_rc=$?
echo "--- repeat ---"
sh /tmp/xk-sigstop-repeat-check.sh; echo repeat_rc=$?
echo "--- thread edge ---"
sh /tmp/xk-sigstop-thread-edge-check.sh; echo edge_rc=$?
echo "--- segv default ---"
if wget -q -O /tmp/xk-sigsegv-probe "$XK_HTTP/sigsegv-probe"; then
  chmod +x /tmp/xk-sigsegv-probe
  /tmp/xk-sigsegv-probe default; echo segv_default_rc=$?
else
  echo SEGV_FETCH_FAILED
fi
echo "--- segv handler ---"
/tmp/xk-sigsegv-probe handler; echo segv_handler_rc=$?
echo SIGNAL-PROBES-END
