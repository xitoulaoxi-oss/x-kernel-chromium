#!/bin/sh
# Task book 09 engineering smoke driver (single VM, -snapshot).
set -u
H=http://10.0.2.2:PORT_TOKEN
echo "PSS_CAP_BEGIN"
mkdir -p /usr/share/kiosk/official
wget -q -O /usr/share/kiosk/official/index.html "$H/index.html" && echo "PAGE_OK index=$(wc -c < /usr/share/kiosk/official/index.html)" || echo "PAGE_FAIL index"
for n in x1-input.sh x2-xorg.sh y3-jwm-stock.sh xk-x4-renderer12.sh xk-renderer-wrap12.sh xk-pss-sample12.sh; do
  wget -q -O "/tmp/xk-$n" "$H/$n" || echo "FETCH_FAIL $n"
done
cp /tmp/xk-xk-renderer-wrap12.sh /tmp/xk-renderer-wrap12.sh
chmod +x /tmp/xk-renderer-wrap12.sh
sh /tmp/xk-x1-input.sh
sh /tmp/xk-x2-xorg.sh
sh /tmp/xk-y3-jwm-stock.sh
sh /tmp/xk-xk-x4-renderer12.sh
sh /tmp/xk-xk-pss-sample12.sh
echo "PSS_CAP_END"
