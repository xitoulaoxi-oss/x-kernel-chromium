#!/bin/sh
# Publish the bounded RSS sampler peak for one launch.
set -u
L=/tmp/rss.log
if [ ! -r "$L" ]; then
  echo "RSDUMP missing=1"
  exit 0
fi
n=$(grep -c '^RSSMEM ' "$L" 2>/dev/null)
max=$(awk '/^RSSMEM /{for(i=1;i<=NF;i++) if($i ~ /^total_kb=/){split($i,a,"="); if(a[2]+0>m) m=a[2]+0}} END{print m+0}' "$L")
echo "RSDUMP n=${n:-0} max_kb=$max"
tail -1 "$L"
