#!/bin/sh
set -eu
: "${XK_HTTP:?local staging server required}"
wget -q -O /tmp/xk-sigstop-blocking "$XK_HTTP/sigstop-blocking"
chmod +x /tmp/xk-sigstop-blocking
sha256sum /tmp/xk-sigstop-blocking
/tmp/xk-sigstop-blocking
