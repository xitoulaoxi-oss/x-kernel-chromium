#!/usr/bin/env bash
# Build the self-contained AArch64 package used in the first catalog.
set -euo pipefail
out=$(realpath -m "$1")
test "$(uname -m)" = aarch64
mkdir "$out"
scratch=$(mktemp -d)
trap 'rm -f "$scratch/app.S" "$scratch/app.o" "$scratch/app"; rmdir "$scratch"' EXIT
cat >"$scratch/app.S" <<'ASM'
.global _start
.text
_start:
    mov x0, #1
    adr x1, msg
    mov x2, #msg_len
    mov x8, #64
    svc #0
    mov x0, #0
    mov x8, #93
    svc #0
msg:
    .ascii "x-kernel ARM64 application started\n"
.set msg_len, . - msg
ASM
as -o "$scratch/app.o" "$scratch/app.S"
ld -s -o "$scratch/app" "$scratch/app.o"
python3 -B - "$scratch/app" "$out" <<'PY'
from pathlib import Path
import hashlib, json, sys, zipfile
app, out = map(Path, sys.argv[1:])
path = out / "app.zip"
with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
    package.write(app, "bin/app")
spec = {
    "id": "arm64-hello", "version": "1.0.0", "architecture": "aarch64",
    "title": "ARM64 启动测试",
    "description": "独立的 ARM64 命令行程序，用于检查软件包安装及 x-kernel 启动链。",
    "entry": "bin/app", "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "sources": [],
}
(out / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY
