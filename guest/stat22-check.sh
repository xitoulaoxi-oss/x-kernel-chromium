#!/bin/sh
# Verify /proc/[pid]/stat field 22 (starttime) against known creation order.
set -u
echo "STAT22-BEGIN"
a=$(awk '{print $22}' /proc/1/stat)
echo "init22=$a"
sleep 60 & p1=$!
sleep 3
b=$(awk '{print $22}' /proc/$p1/stat)
echo "child1_pid=$p1 child1_22=$b"
c=$(awk '{print $22}' /proc/$p1/stat)
sleep 2
d=$(awk '{print $22}' /proc/$p1/stat)
echo "same_task_delta=$((d-c))"
sleep 3
sleep 60 & p2=$!
sleep 1
e=$(awk '{print $22}' /proc/$p2/stat)
echo "child2_pid=$p2 child2_22=$e delta_child1_to_child2=$((e-b))"
echo "delta_init_to_child1=$((b-a))"
echo "uptime=$(cat /proc/uptime 2>/dev/null || echo missing)"
echo "STAT22-END"
