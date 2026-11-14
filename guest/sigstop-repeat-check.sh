#!/bin/sh
set -eu
: "${XK_HTTP:?local staging server required}"
wget -q -O /tmp/xk-sigstop-repeat "$XK_HTTP/sigstop-repeat"
chmod +x /tmp/xk-sigstop-repeat
sha256sum /tmp/xk-sigstop-repeat
/tmp/xk-sigstop-repeat
