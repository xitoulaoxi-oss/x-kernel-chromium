#!/bin/sh
# Cross-layer optimization arm: warm the page cache with the Chromium install and
# the font files BEFORE the measured launch.  The first launch otherwise reads
# ~247 MB of browser binary/libraries from the (cold) image through virtio-blk,
# which is part of renderer initialisation under TCG.
set -u
T0=$(date +%s)
find /usr/lib/chromium -type f -exec cat {} + > /dev/null 2>&1
find /usr/share/fonts -type f -exec cat {} + > /dev/null 2>&1
T1=$(date +%s)
echo "PRELOAD_CHROMIUM seconds=$((T1 - T0))"
