#!/bin/sh
# Build the bounded RSS probe for the guest (static aarch64, no runtime deps).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out=${1:-$root/guest/rss-probe}
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -pthread "$root/guest/rss-probe.c" -o "$out"
sha256sum "$out"
ls -l "$out"
