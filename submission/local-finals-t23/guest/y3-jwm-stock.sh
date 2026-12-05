#!/bin/sh
# Step 3 (vendor-config variant): start the image's OWN window manager with the
# image's OWN /etc/system.jwmrc -- no private config file at all.
#
# Why this variant exists: the stock config already binds Alt+Tab:
#     <Key mask="A" key="Tab">nextstacked</Key>
# so window switching is a capability of the DELIVERED session, not something
# this project added.  The grep below prints that line from the running image so
# the claim is checked against the file, not against memory.
set -u
A=/run/x11/auth
echo Y1
grep -n 'mask="A"' /etc/system.jwmrc | head -12
su kiosk -s /bin/sh -c "DISPLAY=:0 XAUTHORITY=$A exec jwm" >/tmp/jw.log 2>&1 &
export DISPLAY=:0 XAUTHORITY="$A"
wm_check() {
  wm=$(xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | sed -n 's/.*# \(0x[0-9a-f]*\).*/\1/p')
  [ -n "$wm" ] && [ "$wm" != 0x0 ] &&
    xprop -id "$wm" _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q "$wm$"
}
i=0
until wm_check; do
  [ "$i" -lt 100 ] || { echo "JWM_READINESS_TIMEOUT"; exit 1; }
  sleep 0.1
  i=$((i+1))
done
echo "JWM_READY polls=$i"
echo "Y2 jwm=$(ps w | grep -c '[j]wm') jwlog=$(wc -c < /tmp/jw.log)"
echo "Y3 wm=$(su kiosk -s /bin/sh -c "DISPLAY=:0 XAUTHORITY=$A xprop -root _NET_SUPPORTING_WM_CHECK" 2>&1 | head -1)"
head -5 /tmp/jw.log 2>/dev/null
echo Y4
