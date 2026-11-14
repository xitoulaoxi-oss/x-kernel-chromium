#!/bin/sh
# Build the signal probes (static aarch64) from the existing -check.c sources.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
for n in sigstop-thread-group sigstop-blocking sigstop-repeat sigstop-thread-edge; do
  aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -pthread "$root/guest/$n-check.c" -o "$root/guest/$n"
  sha256sum "$root/guest/$n"
done
