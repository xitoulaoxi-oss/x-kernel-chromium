#!/bin/sh
set -eu
: "${XK_HTTP:?local staging server required}"
wget -q -O /tmp/xk-sigstop-thread-edge "$XK_HTTP/sigstop-thread-edge"
chmod +x /tmp/xk-sigstop-thread-edge
sha256sum /tmp/xk-sigstop-thread-edge
/tmp/xk-sigstop-thread-edge
