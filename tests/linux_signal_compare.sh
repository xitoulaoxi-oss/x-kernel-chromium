#!/bin/bash
set -u
out=${1:-/tmp/sig-linux.txt}
: > "$out"
cd "$(dirname "$0")"
for n in sigstop-thread-group sigstop-blocking sigstop-repeat sigstop-thread-edge; do
  echo "=== $n ===" >> "$out"
  ./"$n" >> "$out" 2>&1
  echo "rc=$?" >> "$out"
done
echo "=== sigsegv default ===" >> "$out"
./sigsegv-probe default >> "$out" 2>&1
echo "rc=$?" >> "$out"
echo "=== sigsegv handler ===" >> "$out"
./sigsegv-probe handler >> "$out" 2>&1
echo "rc=$?" >> "$out"
cat "$out"
