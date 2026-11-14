#!/bin/sh
# Minimal SIGSTOP/SIGCONT test on a plain process.
#
# Why: stopping a Chromium child made the task unreachable and CONT returned
# ESRCH, which could be a Chromium-specific behaviour or a kernel property.
# A plain `sleep` child separates the two.
sleep 300 &
p=$!
sleep 1
st0=$(cut -d' ' -f3 "/proc/$p/stat" 2>/dev/null || echo unreadable)
kill -STOP "$p" 2>/dev/null; rc_stop=$?
sleep 1
st1=$(cut -d' ' -f3 "/proc/$p/stat" 2>/dev/null || echo unreadable)
alive1=no; kill -0 "$p" 2>/dev/null && alive1=yes
kill -CONT "$p" 2>/dev/null; rc_cont=$?
sleep 1
st2=$(cut -d' ' -f3 "/proc/$p/stat" 2>/dev/null || echo unreadable)
alive2=no; kill -0 "$p" 2>/dev/null && alive2=yes
echo "CT pid=$p st0=$st0 st1=$st1 st2=$st2 stop_rc=$rc_stop cont_rc=$rc_cont alive_after_stop=$alive1 alive_after_cont=$alive2"
kill -9 "$p" 2>/dev/null
echo CONT_TEST_END
