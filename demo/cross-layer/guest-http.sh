#!/bin/sh
# Each connection comes from the guest loopback listener.
app=/tmp/xk-cross-layer
cr=$(printf '\r')
reply() {
  printf 'HTTP/1.0 %s\r\nContent-Type: %s; charset=utf-8\r\n' "$1" "$2"
  printf 'Connection: close\r\nCache-Control: no-store\r\n\r\n'
}

IFS= read -r request || exit 0
request=${request%"$cr"}
length=
headers=0
while IFS= read -r line; do
  line=${line%"$cr"}
  [ -n "$line" ] || break
  headers=$((headers + 1))
  [ "$headers" -le 40 ] || exit 0
  case "$line" in
    [Cc]ontent-[Ll]ength:*) length=$(printf '%s' "${line#*:}" | tr -d ' \t');;
  esac
done

case "$request" in
  'GET / HTTP/1.'[01])
    reply '200 OK' text/html
    cat "$app/index.html"
    ;;
  'POST /cgi-bin/socket-probe HTTP/1.'[01])
    if [ "$length" != 33 ] || ! IFS= read -r token || [ "$token" != "$(cat "$app/probe.token")" ]; then
      reply '403 Forbidden' text/plain
      exit 0
    fi
    reply '200 OK' text/plain
    timeout 15 "$app/socket-epoll-check" 2>&1
    printf 'XK_SOCKET_EXIT=%s\n' "$?"
    ;;
  *)
    reply '404 Not Found' text/plain
    ;;
esac
