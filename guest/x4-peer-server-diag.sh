#!/bin/sh
# Step 4: window 1, the committee's index page, launched the way the successful
# single-window session did.  --disable-dev-shm-usage is deliberately NOT added:
# it was absent from every run that painted a page.
set -u
A=/run/x11/auth; P=/tmp/pr
U=/usr/share/kiosk/official/index.html
rm -rf $P; mkdir -p $P
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
setsid chromium ${XK_CDP_ARGS:-} --ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl --disable-vulkan --disable-features=Vulkan --user-data-dir=$P --enable-logging=stderr file://$U >/tmp/w.log 2>&1 &
echo W1 started
t=0
while [ $t -lt 150 ]; do
  sleep 15; t=$((t+15))
  w=$(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*' | wc -l)
  echo "W2 t=$t procs=$(ps w | grep -c '[c]hromium') log=$(wc -c < /tmp/w.log) wins=$w"
  [ $t -ge 60 ] && [ "$w" -ge 1 ] && break
done
echo "W3 $(xprop -root _NET_CLIENT_LIST 2>&1 | head -1)"
echo "W4 active=$(xprop -root _NET_ACTIVE_WINDOW 2>&1 | head -1)"
echo W5

if [ "${w:-0}" -eq 0 ]; then
  echo DIAG_NO_WINDOW_BEGIN
  ps w
  for p in /proc/[0-9]*; do
    [ -r "$p/cmdline" ] || continue
    c=$(tr '\000' ' ' < "$p/cmdline" 2>/dev/null)
    case "$c" in *chromium*|*chrome_crashpad*) ;; *) continue ;; esac
    echo "DIAG_PROC $p $c"
    for f in status wchan syscall stack; do if [ -r "$p/$f" ]; then echo "DIAG_FILE $p/$f"; cat "$p/$f" 2>&1; fi; done
    for q in "$p"/task/[0-9]*; do [ -d "$q" ] || continue; echo "DIAG_THREAD $q"; for f in status wchan syscall; do if [ -r "$q/$f" ]; then echo "DIAG_FILE $q/$f"; cat "$q/$f" 2>&1; fi; done; done
  done
  echo DIAG_BROWSER_LOG; tail -n 120 /tmp/w.log
  echo DIAG_NO_WINDOW_END
fi

echo POLL_OWNER_BEGIN
for p in /proc/[0-9]*; do
  [ -r "$p/cmdline" ] || continue
  c=$(tr '\000' ' ' < "$p/cmdline" 2>/dev/null)
  case "$c" in *chromium*--user-data-dir=/tmp/pr*) ;; *) continue ;; esac
  case "$c" in *--type=*) continue ;; esac
  id=${p#/proc/}; echo "POLL_OWNER_PID=$id"; echo "POLL_OWNER_CMD=$c"
  echo POLL_OWNER_FD_BEGIN; ls -l "$p/fd" 2>&1; echo POLL_OWNER_FD_END
  echo PEER_DIAG_BEGIN
  if wget -q -O /tmp/xk-socket-peer "$XK_HTTP/socket-peer-diag" && [ "$(sha256sum /tmp/xk-socket-peer | cut -d' ' -f1)" = "ff095e5ae8df3d02852b8d5c92350d45064ebeb3c4d955a5fa41bb9236e3739a" ]; then
    chmod +x /tmp/xk-socket-peer
    if [ "${w:-0}" -eq 0 ]; then
      echo BROWSER_SOCKET_RANGE_BEGIN
      /tmp/xk-socket-peer "$id" 0 64
      echo BROWSER_SOCKET_RANGE_END
      xpid=$(ps w | awk '/[X]org :0/ {print $1; exit}')
      echo XORG_PID=$xpid
      if [ -n "$xpid" ]; then
        echo XORG_SOCKET_SAMPLE_1_BEGIN; /tmp/xk-socket-peer "$xpid" 0 128; echo XORG_SOCKET_SAMPLE_1_END
        sleep 2
        echo XORG_SOCKET_SAMPLE_2_BEGIN; /tmp/xk-socket-peer "$xpid" 0 128; echo XORG_SOCKET_SAMPLE_2_END
      fi
    else
      /tmp/xk-socket-peer "$id" 26
      /tmp/xk-socket-peer "$id" 28
    fi
  else echo PEER_DIAG_FETCH_OR_HASH_FAILED; fi
  echo PEER_DIAG_END
  for f in "$p"/fdinfo/*; do [ -r "$f" ] || continue; echo "POLL_OWNER_FDINFO=$f"; cat "$f" 2>&1; done
  break
done
echo POLL_OWNER_END
echo SNAPSHOT_TRIGGER_BEGIN
if [ -w /proc/sysrq-trigger ]; then printf t > /proc/sysrq-trigger; echo SNAPSHOT_TRIGGER_RC=$?; else echo SNAPSHOT_TRIGGER_UNAVAILABLE; fi
echo SNAPSHOT_TRIGGER_END
