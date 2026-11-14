#!/usr/bin/env bash
# Slice-9 build, invoked via wsl.exe -e bash -lc.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice9-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk58"
DST="$HOME/xk59"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice9 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then
  BAK="${DST}.failed-$(date -u +%H%M%S)"
  echo "--- archiving previous incomplete slice-9 tree to $BAK ---"
  mv "$DST" "$BAK" || { echo "SLICE9_STATUS=FAIL_ARCHIVE"; exit 3; }
fi
echo "--- copy xk58 -> xk59 ---"
cp -a "$SRC" "$DST" || { echo "SLICE9_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply K/L/M/N changes ---"
python3 "$REPO/build/20261111/apply_slice9.py" "$DST" || { echo "SLICE9_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice9.patch"
for f in mm/memspace/src/aspace.rs mm/memspace/src/inject.rs \
         fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice9.patch" || true
done
wc -l "$OUT/slice9.patch"

echo "--- compile probe ---"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static \
  -o "$OUT/xkroll9_test" "$REPO/build/20261111/xkroll9_test.c" > "$OUT/probe-build.log" 2>&1
PRC=$?
echo "PROBE_BUILD_RC=$PRC"
if [ "$PRC" -ne 0 ]; then cat "$OUT/probe-build.log"; echo "SLICE9_STATUS=FAIL_PROBE"; exit 6; fi
cp -f "$OUT/xkroll9_test" "$REPO/guest/xkroll9_test"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-9.bin" \
  BUILD_DIR=/tmp/xk-build-slice9 bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE9_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-9.bin"
ELF=$(find /tmp/xk-build-slice9 -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll9_test','slice9.patch','probe-build.log','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice9-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-9','source_tree':'/home/xitoulaoxi/xk59 (copied from xk58)',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['K: map_linear_populated installs a real present PTE; xk-device-pte measures DEVICE exclusion and same-VA attribute flip',
            'L: rollback report exposes target_aspace; probe peer mode maps the same VA and forks while armed',
            'M: xk-alloc-high maps a real >=4GiB RAM frame into user space and classifies hole/table-external/legal-zero PFNs',
            'N: xk-ram-regions exports the allocator RAM regions'],
 'scope_limits':['diagnostic mappings use RAM-backed frames only, never MMIO',
                 'this manifest records a build, not a runtime verdict'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE9_STATUS=OK"
