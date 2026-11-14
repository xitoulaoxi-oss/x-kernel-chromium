#!/usr/bin/env bash
# Task book 09: build the trace-OFF PSS candidate (slice-12).
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/pss-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk61"
DST="$HOME/xk62"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice12 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then
  BAK="${DST}.failed-$(date -u +%H%M%S)"
  echo "--- archiving previous slice-12 tree to $BAK ---"
  mv "$DST" "$BAK" || { echo "SLICE12_STATUS=FAIL_ARCHIVE"; exit 3; }
fi
echo "--- copy xk61 -> xk62 ---"
cp -a "$SRC" "$DST" || { echo "SLICE12_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply W/X changes ---"
python3 "$REPO/build/20261111/apply_slice12.py" "$DST" || { echo "SLICE12_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice12.patch"
for f in mm/page_table/src/mapcount.rs mm/page_table/src/table64.rs \
         mm/memspace/src/aspace.rs fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice12.patch" || true
done
wc -l "$OUT/slice12.patch"

echo "--- compile probe ---"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static \
  -o "$OUT/xkroll12_test" "$REPO/build/20261111/xkroll12_test.c" > "$OUT/probe-build.log" 2>&1
PRC=$?
echo "PROBE_BUILD_RC=$PRC"
if [ "$PRC" -ne 0 ]; then cat "$OUT/probe-build.log"; echo "SLICE12_STATUS=FAIL_PROBE"; exit 6; fi
cp -f "$OUT/xkroll12_test" "$REPO/guest/xkroll12_test"
cp -f "$REPO/guest/rollall-test13.sh" "$OUT/rollall-test13.sh"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-pss-slice-12.bin" \
  BUILD_DIR=/tmp/xk-build-slice12 bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE12_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-pss-slice-12.bin"
ELF=$(find /tmp/xk-build-slice12 -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll12_test','rollall-test13.sh','slice12.patch','probe-build.log','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice12-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-pss-slice-12','source_tree':'/home/xitoulaoxi/xk62 (copied from xk61)',
 'taskbook':'docs/20261111/09_pss_and_renderer_taskbook.md',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['W: all four diagnostic event rings gated by TRACE_ENABLED, default OFF; xk-trace-on node and VA-window opt-in',
            'X1: read-only present-leaf page-table walker (no allocation, no TLB flush)',
            'X2: MmSpace::pss_region + Linux-compatible smaps_rollup with Pss and XkCountMissing',
            'X3: /proc/<pid>/smaps_rollup, xk-pss-region-<start>-<end>, xk-trace-on procfs nodes'],
 'scope_limits':['ENGINEERING CANDIDATE - not a formal three-arm sample',
                 'Z renderer marker and the engineering smoke are separate steps'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE12_STATUS=OK"
