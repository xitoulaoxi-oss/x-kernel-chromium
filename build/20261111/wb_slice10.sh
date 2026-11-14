#!/usr/bin/env bash
# Slice-10 observation build, invoked via wsl.exe -e bash -lc.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice10-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk59b"
DST="$HOME/xk60"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice10 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then
  BAK="${DST}.failed-$(date -u +%H%M%S)"
  echo "--- archiving previous incomplete slice-10 tree to $BAK ---"
  mv "$DST" "$BAK" || { echo "SLICE10_STATUS=FAIL_ARCHIVE"; exit 3; }
fi
echo "--- copy xk59b -> xk60 ---"
cp -a "$SRC" "$DST" || { echo "SLICE10_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply O/P diagnostics ---"
python3 "$REPO/build/20261111/apply_slice10.py" "$DST" || { echo "SLICE10_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice10.patch"
for f in mm/page_table/src/mapcount.rs mm/page_table/src/table64.rs \
         fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice10.patch" || true
done
wc -l "$OUT/slice10.patch"

echo "--- compile probe ---"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static \
  -o "$OUT/xkroll10_test" "$REPO/build/20261111/xkroll10_test.c" > "$OUT/probe-build.log" 2>&1
PRC=$?
echo "PROBE_BUILD_RC=$PRC"
if [ "$PRC" -ne 0 ]; then cat "$OUT/probe-build.log"; echo "SLICE10_STATUS=FAIL_PROBE"; exit 6; fi
cp -f "$OUT/xkroll10_test" "$REPO/guest/xkroll10_test"
cp -f "$REPO/guest/rollall-test11.sh" "$OUT/rollall-test11.sh"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-10.bin" \
  BUILD_DIR=/tmp/xk-build-slice10 bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE10_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-10.bin"
ELF=$(find /tmp/xk-build-slice10 -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll10_test','rollall-test11.sh','slice10.patch','probe-build.log','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice10-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-10','source_tree':'/home/xitoulaoxi/xk60 (copied from xk59b)',
 'taskbook':'docs/20261111/07_slice10_taskbook.md',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['O: map-side event ring (note_map) and xk-map-events',
            'P: unmap_sparse_table skip reasons (stale/unused/non-table/walk-error), xk-unmap-skips',
            'Q: probe reads back the PTE and snapshots the histogram; xk-diag-reset isolates stage windows'],
 'scope_limits':['OBSERVATION ONLY - no accounting logic changed',
                 'R fix is applied separately only after the first VM locates the branch'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE10_STATUS=OK"
