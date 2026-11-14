#!/bin/sh
# Fetch and run the bounded RSS probe (rss-probe.c) in the guest.
set -u
H=${XK_HTTP:-}
if [ -z "$H" ]; then
  echo RSS_CHECK_NO_HTTP
  exit 1
fi
if ! wget -q -O /tmp/xk-rss-probe "$H/rss-probe"; then
  echo RSS_CHECK_FETCH_FAIL
  exit 1
fi
chmod +x /tmp/xk-rss-probe
echo "RSS_CHECK_SHA=$(sha256sum /tmp/xk-rss-probe | cut -d' ' -f1)"
/tmp/xk-rss-probe
echo "RSS_CHECK_RC=$?"
