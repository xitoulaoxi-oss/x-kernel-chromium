#!/bin/sh
# Negative control for the preload arm: spend the same ~5 s without reading any
# Chromium or font file, so the only difference from the preload arm is the
# page-cache warmth.
set -u
T0=$(date +%s)
sleep 5
T1=$(date +%s)
echo "PRELOAD_CHROMIUM seconds=$((T1 - T0)) control=delay"
