#!/bin/bash
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
out=/tmp/sigx86
rm -rf "$out"; mkdir -p "$out"
cd "$root"
for n in sigstop-thread-group sigstop-blocking sigstop-repeat sigstop-thread-edge; do
  gcc -O2 -Wall -Wextra -pthread "guest/$n-check.c" -o "$out/$n"
done
gcc -O2 -Wall -Wextra guest/sigsegv-probe.c -o "$out/sigsegv-probe"
cp tests/linux_signal_compare.sh "$out/"
bash "$out/linux_signal_compare.sh" "$out/linux-signal.txt"
