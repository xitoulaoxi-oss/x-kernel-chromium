#!/usr/bin/env bash
# Slice-10b: located R fix rebuild, invoked via wsl.exe -e bash -lc.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice10b-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk60"
DST="$HOME/xk60b"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice10b start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then
  BAK="${DST}.failed-$(date -u +%H%M%S)"
  echo "--- archiving previous slice-10b tree to $BAK ---"
  mv "$DST" "$BAK" || { echo "SLICE10B_STATUS=FAIL_ARCHIVE"; exit 3; }
fi
echo "--- copy xk60 -> xk60b ---"
cp -a "$SRC" "$DST" || { echo "SLICE10B_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply R fix ---"
python3 "$REPO/build/20261111/apply_slice10b.py" "$DST" || { echo "SLICE10B_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
diff -u "$SRC/kernel/mm/page_table/src/table64.rs" "$DST/kernel/mm/page_table/src/table64.rs" > "$OUT/slice10b.patch" || true
wc -l "$OUT/slice10b.patch"

echo "--- reuse slice-10 probe/driver (unchanged) ---"
cp -f "$REPO/guest/xkroll10_test" "$OUT/xkroll10_test"
cp -f "$REPO/guest/rollall-test11.sh" "$OUT/rollall-test11.sh"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-10b.bin" \
  BUILD_DIR=/tmp/xk-build-slice10b bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE10B_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-10b.bin"
ELF=$(find /tmp/xk-build-slice10b -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll10_test','rollall-test11.sh','slice10b.patch','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice10b-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-10b','source_tree':'/home/xitoulaoxi/xk60b (copied from xk60)',
 'taskbook':'docs/20261111/07_slice10_taskbook.md',
 'trigger':'guest-e1 located PageTableMut::protect(empty flags) clearing a present PTE without mapcount::sub',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['R: protect(empty) subtracts the frame reference before entry.clear()'],
 'scope_limits':['single-line semantic change in table64.rs; probe and driver unchanged',
                 'safe against double-subtract: a cleared PTE is unused/NotMapped for both later unmap paths'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE10B_STATUS=OK"
