#!/usr/bin/env bash
# Slice-7 build, invoked by the agent via wsl.exe -e bash -lc.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice7-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk56"
DST="$HOME/xk57"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice7 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then echo "FATAL: $DST exists"; echo "SLICE7_STATUS=FAIL_DEST_EXISTS"; exit 3; fi
echo "--- copy xk56 -> xk57 ---"
cp -a "$SRC" "$DST" || { echo "SLICE7_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply A/B/C/D/E changes ---"
python3 "$REPO/build/20261111/apply_slice7.py" "$DST" || { echo "SLICE7_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice7.patch"
for f in mm/page_table/src/mapcount.rs mm/page_table/src/table64.rs mm/memspace/src/inject.rs \
         mm/memspace/src/backend/private.rs fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice7.patch" || true
done
wc -l "$OUT/slice7.patch"

echo "--- compile probe ---"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static \
  -o "$OUT/xkroll7_test" "$REPO/build/20261111/xkroll7_test.c" > "$OUT/probe-build.log" 2>&1
PRC=$?
echo "PROBE_BUILD_RC=$PRC"
if [ "$PRC" -ne 0 ]; then cat "$OUT/probe-build.log"; echo "SLICE7_STATUS=FAIL_PROBE"; exit 6; fi
cp -f "$OUT/xkroll7_test" "$REPO/guest/xkroll7_test"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-7.bin" \
  BUILD_DIR=/tmp/xk-build-slice7 bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE7_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-7.bin"
ELF=$(find /tmp/xk-build-slice7 -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll7_test','slice7.patch','probe-build.log','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice7-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-7','source_tree':'/home/xitoulaoxi/xk57 (copied from xk56)',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['mapcount add/sub carry PagingFlags, DEVICE/UNCACHED excluded',
            'mapcount records per-frame unmap diagnostics and max_seen_pfn',
            'rollback event carries new_pgtbl.query() for every installed child VA',
            'injection uses atomic one-shot compare_exchange',
            'procfs exposes xk-unmap-events'],
 'identity_binding':'NOT_IMPLEMENTED (VA scope only)',
 'high_frame_allocator':'NOT_IMPLEMENTED (max_seen_pfn only)',
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE7_STATUS=OK"
