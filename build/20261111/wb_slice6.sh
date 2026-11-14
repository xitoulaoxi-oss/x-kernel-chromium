#!/usr/bin/env bash
# Run INSIDE WSL Ubuntu, launched manually by the user:
#   bash ~/wb-slice6.sh
#
# This script does NOT invoke wsl.exe. It only works on files that are already
# inside the running WSL distribution, and writes its artefacts back to the
# Windows repo through /mnt/d. The host agent reads the results afterwards.
set -uo pipefail

REPO="/mnt/d/x-kernel-dsh-bridge/submission/for github"
ROOT="$REPO/experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01"
OUT="$ROOT/manual-build"
LOG="$OUT/wsl-build.log"
SRC="$HOME/xk54"
DST="$HOME/xk56"
BUILD_DIR="/tmp/xk-build-slice6"

mkdir -p "$OUT"
exec > >(tee -a "$LOG") 2>&1
echo "=== wb-slice6 start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

echo "--- environment ---"
source "$HOME/.cargo/env" 2>/dev/null || true
export RUSTUP_TOOLCHAIN=1.95.0
rustc --version || { echo "RUSTC_MISSING"; }
cargo --version || { echo "CARGO_MISSING"; }
make --version 2>/dev/null | head -1
command -v aarch64-linux-gnu-gcc || echo "AARCH64_GCC_MISSING"
ls -d /home/xitoulaoxi/xk* 2>/dev/null

if [ ! -f "$SRC/kernel/Cargo.toml" ]; then
  echo "FATAL: $SRC/kernel is missing; no source tree to copy"
  echo "MANUAL_BUILD_STATUS=FAIL_NO_SOURCE"
  exit 2
fi
if [ -e "$DST" ]; then
  echo "FATAL: $DST already exists; refusing to overwrite"
  echo "MANUAL_BUILD_STATUS=FAIL_DEST_EXISTS"
  exit 3
fi

echo "--- copy source tree ---"
cp -a "$SRC" "$DST" || { echo "MANUAL_BUILD_STATUS=FAIL_COPY"; exit 4; }

echo "--- apply slice-6 patch (PFN table coverage) ---"
python3 - "$DST/kernel/mm/page_table/src/mapcount.rs" "$OUT/slice6.patch" "$SRC/kernel/mm/page_table/src/mapcount.rs" <<'PY'
import pathlib, sys, difflib
dst = pathlib.Path(sys.argv[1])
patch = pathlib.Path(sys.argv[2])
src = pathlib.Path(sys.argv[3])
s = dst.read_text(encoding="utf-8")
old = "pub const MAX_FRAMES: usize = 1 << 20;"
new = "pub const MAX_FRAMES: usize = 0x140000;"
if old not in s:
    raise SystemExit("FATAL: MAX_FRAMES pattern not found")
s = s.replace(old, new, 1)
old2 = 'tracked_frames=1048576 count1='
new2 = 'tracked_frames={MAX_FRAMES} count1='
if old2 not in s:
    raise SystemExit("FATAL: report pattern not found")
s = s.replace(old2, new2, 1)
dst.write_text(s, encoding="utf-8")
patch.write_text("".join(difflib.unified_diff(
    src.read_text(encoding="utf-8").splitlines(True),
    s.splitlines(True),
    fromfile="xk54/kernel/mm/page_table/src/mapcount.rs",
    tofile="xk56/kernel/mm/page_table/src/mapcount.rs")), encoding="utf-8")
print("PATCH_OK", new, "frames=", 0x140000)
PY
if [ $? -ne 0 ]; then echo "MANUAL_BUILD_STATUS=FAIL_PATCH"; exit 5; fi

echo "--- build kernel ---"
KERNEL="$DST/kernel" OUT="$REPO/artifacts" OUT_NAME="xk-mapcount-slice-6.bin" \
  BUILD_DIR="$BUILD_DIR" bash "$REPO/build/build-kernel.sh"
BUILD_RC=$?
echo "BUILD_RC=$BUILD_RC"
if [ "$BUILD_RC" -ne 0 ]; then
  echo "MANUAL_BUILD_STATUS=FAIL_BUILD"
  echo "LOG=$LOG"
  exit 6
fi

echo "--- collect artefacts ---"
BIN="$REPO/artifacts/xk-mapcount-slice-6.bin"
ELF=$(find "$BUILD_DIR" -type f -name 'kernel.elf' -print -quit 2>/dev/null)
cp -f "$DST/kernel/.config" "$OUT/kernel.config" 2>/dev/null || true
[ -n "$ELF" ] && cp -f "$ELF" "$OUT/kernel.elf"

echo "--- compile guest probe (if a cross compiler exists) ---"
PROBE="$ROOT/src/xkroll6_test.c"
CC=$(command -v aarch64-linux-gnu-gcc || true)
if [ -n "$CC" ] && [ -f "$PROBE" ]; then
  "$CC" -O2 -Wall -Wextra -static -o "$OUT/xkroll6_test" "$PROBE" > "$OUT/probe-build.log" 2>&1
  echo "PROBE_BUILD_RC=$?"
else
  echo "PROBE_BUILD_SKIPPED no aarch64 cross compiler"
fi

echo "--- manifest ---"
python3 - "$OUT" "$BIN" <<'PY'
import hashlib, json, pathlib, sys, datetime
out = pathlib.Path(sys.argv[1]); binp = pathlib.Path(sys.argv[2])
def sha(p):
    p = pathlib.Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
files = {}
for name in ("kernel.config", "kernel.elf", "xkroll6_test", "slice6.patch", "probe-build.log", "wsl-build.log"):
    p = out / name
    if p.is_file():
        files[name] = {"bytes": p.stat().st_size, "sha256": sha(p)}
doc = {
    "schema": "xk-20261111-slice6-manual-build/1",
    "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "built_by": "user-launched WSL session (agent cannot execute linux binaries)",
    "candidate": "xk-mapcount-slice-6",
    "source_tree": "/home/xitoulaoxi/xk56 (copied from xk54)",
    "binary": {"path": str(binp), "bytes": binp.stat().st_size if binp.is_file() else None,
               "sha256": sha(binp)},
    "change": "mapcount MAX_FRAMES 1<<20 -> 0x140000; report() uses the constant",
    "files": files,
    "verdict": "BUILT_UNVERIFIED" if binp.is_file() else "MISSING_BIN",
}
(out / "build-manifest.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("MANIFEST_OK")
PY

echo "MANUAL_BUILD_STATUS=OK"
echo "LOG=$LOG"
echo "BIN=$BIN"
