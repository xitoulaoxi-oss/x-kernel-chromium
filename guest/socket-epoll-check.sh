#!/bin/sh
set -eu
wget -q -O /tmp/socket-epoll-check "$XK_HTTP/socket-epoll-check"
got=$(sha256sum /tmp/socket-epoll-check | cut -d' ' -f1)
[ "$got" = "61d22a03888f0272be144b05f60b45c605f3dbb43427a88cbd55d90bef7bb768" ] || { echo SOCKET_CHECK_HASH_FAILED; exit 1; }
chmod +x /tmp/socket-epoll-check
/tmp/socket-epoll-check
