#!/bin/sh
# CDP channel probe (task book 10, stage A).
set -u
H=http://10.0.2.2:PORT_TOKEN
echo "CDP_PROBE_BEGIN"
mkdir -p /usr/share/kiosk/official
wget -q -O /usr/share/kiosk/official/index.html "$H/index.html" && echo "PAGE_OK index=$(wc -c < /usr/share/kiosk/official/index.html)" || echo PAGE_FAIL
for n in cdp-policy.sh x1-input.sh x2-xorg.sh y3-jwm-stock.sh xk-x4-cdp13.sh; do
  wget -q -O "/tmp/xk-$n" "$H/$n" || echo "FETCH_FAIL $n"
done
sh /tmp/xk-cdp-policy.sh 2>&1 | head -12
echo "TOOLS_BEGIN"
for t in python3 python perl apt apt-get dpkg nc wget curl timeout gcc; do
  if command -v "$t" >/dev/null 2>&1; then echo "TOOL $t=$(command -v "$t")"; else echo "TOOL $t=ABSENT"; fi
done
echo "TOOLS_END"
sh /tmp/xk-x1-input.sh
sh /tmp/xk-x2-xorg.sh
sh /tmp/xk-y3-jwm-stock.sh
sh /tmp/xk-xk-x4-cdp13.sh
echo "CDP_WGET_BEGIN"
wget -q -O - --timeout=4 http://127.0.0.1:9222/json/version 2>/dev/null | head -c 600
echo "CDP_WGET_RC=$?"
echo "CDP_WGET_END"
echo "DEVTOOLS_PORT_FILE_BEGIN"
cat /tmp/pr/DevToolsActivePort 2>/dev/null | head -3
echo "DEVTOOLS_PORT_FILE_END"
echo "CHROME_LOG_GREP_BEGIN"
grep -iE 'devtools|remote.debug|9222|error' /tmp/w.log 2>/dev/null | head -12
echo "CHROME_LOG_GREP_END"
echo "NC_BEGIN"
printf 'GET /json/version HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n' | nc -w 3 127.0.0.1 9222 2>&1 | head -12
echo "NC_END"
echo "CDP_PROBE_END"
