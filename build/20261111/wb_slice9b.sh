#!/usr/bin/env bash
# Slice-9b: located-fix rebuild after guest-d1, invoked via wsl.exe.
set -uo pipefail
REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
T01="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$T01/slice9b-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk59"
DST="$HOME/xk59b"
mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice9b start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version

if [ -e "$DST" ]; then
  BAK="${DST}.failed-$(date -u +%H%M%S)"
  echo "--- archiving previous incomplete slice-9b tree to $BAK ---"
  mv "$DST" "$BAK" || { echo "SLICE9B_STATUS=FAIL_ARCHIVE"; exit 3; }
fi
echo "--- copy xk59 -> xk59b ---"
cp -a "$SRC" "$DST" || { echo "SLICE9B_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply located fixes ---"
python3 "$REPO/build/20261111/apply_slice9b.py" "$DST" || { echo "SLICE9B_STATUS=FAIL_PATCH"; exit 5; }

echo "--- diff ---"
: > "$OUT/slice9b.patch"
for f in mm/memspace/src/backend/private.rs mm/memspace/src/inject.rs \
         fs/filesystems/procfs/src/task_nodes/root.rs; do
  diff -u "$SRC/kernel/$f" "$DST/kernel/$f" >> "$OUT/slice9b.patch" || true
done
wc -l "$OUT/slice9b.patch"

echo "--- reuse slice-9 probe (unchanged) ---"
cp -f "$REPO/guest/xkroll9_test" "$OUT/xkroll9_test"
cp -f "$REPO/guest/rollall-test10.sh" "$OUT/rollall-test10.sh"

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-9b.bin" \
  BUILD_DIR=/tmp/xk-build-slice9b bash "$REPO/build/build-kernel.sh"
BRC=$?
echo "BUILD_RC=$BRC"
if [ "$BRC" -ne 0 ]; then echo "SLICE9B_STATUS=FAIL_BUILD"; exit 7; fi

echo "--- collect ---"
BIN="$REPO/artifacts/xk-mapcount-slice-9b.bin"
ELF=$(find /tmp/xk-build-slice9b -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib,json,pathlib,sys,datetime
out=pathlib.Path(sys.argv[1]); binp=pathlib.Path(sys.argv[2])
def sha(p):
    p=pathlib.Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files={}
for n in ('kernel.config','kernel.elf','xkroll9_test','rollall-test10.sh','slice9b.patch','wsl-build.log'):
    p=out/n
    if p.is_file(): files[n]={'bytes':p.stat().st_size,'sha256':sha(p)}
doc={'schema':'xk-20261111-slice9b-build/1',
 'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'built_by':'agent-invoked wsl.exe -e bash -lc',
 'candidate':'xk-mapcount-slice-9b','source_tree':'/home/xitoulaoxi/xk59b (copied from xk59)',
 'trigger':'guest-d1 located failure: injection identity bound by first caller, peer process consumed it and leaked per-frame counts',
 'binary':{'path':str(binp),'bytes':binp.stat().st_size if binp.is_file() else None,'sha256':sha(binp)},
 'changes':['injection identity bound at arm time to the arming (parent) page-table root',
            'strict identity check replaces first-caller binding',
            'sticky target_aspace / last_hit_aspace in the rollback report',
            'xk-alloc-high classifies a real in-table RAM-region gap separately from table-external'],
 'scope_limits':['probe and driver unchanged from slice-9',
                 'runtime verdict belongs to guest-d2, not this manifest'],
 'files':files,
 'verdict':'BUILT_UNVERIFIED'}
(out/'build-manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('MANIFEST_OK')
PY
echo "SLICE9B_STATUS=OK"
