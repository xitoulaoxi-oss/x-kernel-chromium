#!/bin/sh
# Negative case: no Chromium in this boot; no completion marker may appear.
set -u
echo "NEG_BEGIN"
echo "NEG_NO_RENDERER_CHROMIUM_COUNT=$(ls -d /proc/[0-9]* 2>/dev/null | while read d; do cat "$d/comm" 2>/dev/null; done | grep -c chromium || true)"
echo "NEG_NO_RENDERER_MARKER_CHECK=see-host-supervisor"
echo "NEG_END"
