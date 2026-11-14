#!/usr/bin/env bash
# Slice-8 build, invoked via wsl.exe -e bash -lc.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice8-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk57"
DST="$HOME/xk58"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice8 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then echo "FATAL: $DST exists"; echo "SLICE8_STATUS=FAIL_DEST_EXISTS"; exit 3; fi
echo "--- copy xk57 -> xk58 ---"
cp -a "$SRC" "$DST" || { echo "SLICE8_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply H/I/J changes ---"
python3 "$REPO/build/20261111/apply_slice8.py" "$DST" || { echo "SLICE8_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice8.patch"
for f in mm/page_table/src/mapcount.rs mm/memspace/src/inject.rs \
         mm/memspace/src/backend/private.rs fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice8.patch" || true
done
wc -l "$OUT/slice8.patch"

echo "--- compile probe ---"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static \
  -o "$OUT/xkroll8_test" "$REPO/build/20261111/xkroll8_test.c" > "$OUT/probe-build.log" 2>&1
PRC=$?
echo "PROBE_BUILD_RC=$PRC"
if [ "$PRC" -ne 0 ]; then cat "$OUT/probe-build.log"; echo "SLICE8_STATUS=FAIL_PROBE"; exit 6; fi
cp -f "$OUT/xkroll8_test" "$REPO/guest/xkroll8_test"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-8.bin" \
  BUILD_DIR=/tmp/xk-build-slice8 bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE8_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-8.bin"
ELF=$(find /tmp/xk-build-slice8 -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll8_test','slice8.patch','probe-build.log','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice8-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-8','source_tree':'/home/xitoulaoxi/xk58 (copied from xk57)',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['injection bound to child page-table root (aspace_id), atomic one-shot',
            'mapcount::diagnostics exercises DEVICE attribute and a >=4GiB PFN through add/sub',
            'procfs exposes xk-diag',
            'probe reuse assertion changed to before/after delta'],
 'scope_limits':['diagnostics is accounting-layer, not a real device PTE walk',
                 'no allocator-region export, no diagnostic high-frame allocation'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE8_STATUS=OK"
