#!/bin/sh
set -eu
R="/mnt/d/x-kernel-dsh-bridge/submission/for github"
B=/tmp/xk-build-1000/xkmake/kplat-aarch64/release
cp /tmp/xk-rebuild-r6/artifacts/kernel-r6-rebuild.bin "$R/artifacts/kernel-r6-rebuild.bin"
ls -la "$B/kernel.elf" "$B/kernel.debug.elf"
cp "$B/kernel.elf" "$R/artifacts/kernel-r6-rebuild.elf"
cfg=$(find /tmp/xk-rebuild-r6 -maxdepth 6 -name '.config' | head -1)
echo "cfg=$cfg"
cp "$cfg" "$R/artifacts/kernel-r6-rebuild.config"
sha256sum "$R/artifacts/kernel-r6-rebuild.bin" "$R/artifacts/kernel-r6-rebuild.elf" "$R/artifacts/kernel-r6-rebuild.config"
cmp -l "$R/artifacts/kernel-r6-rss.bin" "$R/artifacts/kernel-r6-rebuild.bin" > /tmp/r6b-diff.txt || true
wc -l < /tmp/r6b-diff.txt
head -2 /tmp/r6b-diff.txt
tail -2 /tmp/r6b-diff.txt
