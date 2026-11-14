#!/bin/sh
# Independent rebuild of the r6 candidate: HEAD kernel tree + the saved kernel
# patch + the known untracked diagnostic sources, built in a clean directory.
set -eu
# A non-login shell does not source ~/.cargo/env; put the toolchain on PATH.
export PATH="$HOME/.cargo/bin:$PATH"
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
TMP=/tmp/xk-rebuild-r6
rm -rf "$TMP"
mkdir -p "$TMP"
cd "$REPO"
git archive HEAD kernel | tar -x -C "$TMP"
git archive HEAD build | tar -x -C "$TMP"
cd "$TMP"
patch -p1 < "$REPO/artifacts/kernel-r6-rss.patch" > patch.log
for f in kernel/core/ksyscall/src/poll_diag.rs \
         kernel/platforms/kplat-aarch64/qemu_epoll_defconfig \
         kernel/platforms/kplat-aarch64/qemu_epoll_sysrq_defconfig \
         kernel/platforms/kplat-aarch64/qemu_trace_defconfig \
         kernel/process/kfd_objects/src/epoll_diag.rs \
         kernel/task/ktask/src/trace_ring.rs; do
  mkdir -p "$(dirname "$f")"
  cp "$REPO/$f" "$f"
done
OUT_NAME=kernel-r6-rebuild.bin bash build/build-kernel.sh 2>&1 | tail -8
