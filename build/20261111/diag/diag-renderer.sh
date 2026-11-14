#!/bin/sh
# Renderer-level fault localisation (task book 11, stage D).
# One injection per session; every observation is a printed DIAG_* line so the
# host can gate on text rather than on prose.
# usage: diag-renderer.sh crash|hang|leak|negative [page]
set -u
MODE=${1:-negative}
PAGE=${2:-/usr/share/kiosk/official/index.html}
A=/run/x11/auth
P=/tmp/pr-diag

pss() { awk '/^Pss:/{s+=$2} END{printf "%d", s+0}' "/proc/$1/smaps_rollup" 2>/dev/null; }
rss() { awk '/^VmRSS:/{print $2}' "/proc/$1/status" 2>/dev/null; }
state() { awk '/^State:/{print $2}' "/proc/$1/status" 2>/dev/null; }

pick_renderer() {
  for d in /proc/[0-9]*; do
    [ -r "$d/cmdline" ] || continue
    if tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q -- '--type=renderer'; then
      echo "${d##*/}"
      return 0
    fi
  done
  return 1
}

browser_pid() {
  for d in /proc/[0-9]*; do
    [ -r "$d/cmdline" ] || continue
    if tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q -- '--remote-debugging-port=9222'; then
      echo "${d##*/}"
      return 0
    fi
  done
  return 1
}

echo "DIAG_BEGIN mode=$MODE page=$PAGE"
rm -rf "$P"; mkdir -p "$P"
rm -f /home/kiosk/.config/chromium/Singleton* 2>/dev/null
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe DISPLAY=:0 XAUTHORITY=$A
setsid chromium --ozone-platform=x11 --no-sandbox --use-gl=angle --use-angle=gl \
  --disable-vulkan --disable-features=Vulkan --user-data-dir=$P \
  --remote-debugging-port=9222 --remote-allow-origins=* \
  --enable-logging=stderr "file://$PAGE" >/tmp/w-diag.log 2>&1 &
sleep 3

r=""
i=0
while [ $i -lt 60 ]; do
  r=$(pick_renderer) && break
  i=$((i+1)); sleep 1
done
if [ -z "$r" ]; then
  echo "DIAG_NO_RENDERER waited=${i}s"
  echo "DIAG_END"
  exit 1
fi
b=$(browser_pid)
st=$(awk '{print $22}' "/proc/$r/stat" 2>/dev/null)
echo "DIAG_RENDERER pid=$r starttime=${st:-NA} browser=${b:-NA} rss=$(rss "$r") pss=$(pss "$r")"

case "$MODE" in
  crash)
    echo "DIAG_BEFORE pss=$(pss "$r") state=$(state "$r")"
    kill -SEGV "$r" && echo "DIAG_INJECT crash=SIGSEGV pid=$r"
    sleep 4
    if [ -d "/proc/$r" ]; then echo "DIAG_AFTER alive=1 state=$(state "$r")"; else echo "DIAG_AFTER alive=0"; fi
    echo "DIAG_BROWSER alive=$([ -d "/proc/${b:-0}" ] && echo 1 || echo 0) procs=$(ps w | grep -c '[c]hromium')"
    ;;
  hang)
    echo "DIAG_BEFORE pss=$(pss "$r") state=$(state "$r")"
    kill -STOP "$r" && echo "DIAG_INJECT hang=SIGSTOP pid=$r"
    sleep 3
    echo "DIAG_DURING state=$(state "$r")"
    kill -CONT "$r" && echo "DIAG_INJECT resume=SIGCONT pid=$r"
    sleep 3
    echo "DIAG_AFTER state=$(state "$r") pss=$(pss "$r")"
    ;;
  leak)
    echo "DIAG_BEFORE pss=$(pss "$r") rss=$(rss "$r")"
    sleep 8
    echo "DIAG_DURING pss=$(pss "$r") rss=$(rss "$r")"
    sleep 16
    echo "DIAG_AFTER pss=$(pss "$r") rss=$(rss "$r")"
    ;;
  negative)
    echo "DIAG_BEFORE pss=$(pss "$r") state=$(state "$r")"
    sleep 8
    echo "DIAG_AFTER pss=$(pss "$r") state=$(state "$r") alive=$([ -d "/proc/$r" ] && echo 1 || echo 0)"
    ;;
  *) echo "DIAG_USAGE crash|hang|leak|negative"; exit 2 ;;
esac
echo "DIAG_END"
