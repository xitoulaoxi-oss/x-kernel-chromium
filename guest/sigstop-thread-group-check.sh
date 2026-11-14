#!/bin/sh
# Fetch the run's statically linked probe from the local staging server.
set -eu
: "${XK_HTTP:?local staging server required}"
wget -q -O /tmp/xk-sigstop-thread-group "$XK_HTTP/sigstop-thread-group"
chmod +x /tmp/xk-sigstop-thread-group
sha256sum /tmp/xk-sigstop-thread-group
/tmp/xk-sigstop-thread-group
