#!/bin/sh
# Controlled W2 progress test: non-W2 noise keeps the generic silence timer alive.
echo W1 started
sleep 15
echo "W2 t=15 procs=0 log=0 wins=0"
sleep 15
echo "W2 t=30 procs=0 log=0 wins=0"
while :; do
  sleep 10
  echo NOISE
done
