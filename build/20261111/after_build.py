#!/usr/bin/env python3
"""Record the slice-6 build result without rewriting the earlier blocked-round files."""
import datetime
import hashlib
import json
import pathlib
import shutil
import sys

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
NEW = T01 / "slice6-build"
MB = T01 / "manual-build"
NEW.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def jwrite(p, doc):
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


binp = REPO / "artifacts/xk-mapcount-slice-6.bin"
man = json.loads((MB / "build-manifest.json").read_text(encoding="utf-8"))

jwrite(NEW / "preflight-update.json", {
    "schema": "xk-20261111-t01-preflight-update/1",
    "generated_utc": NOW,
    "supersedes": "preflight.json",
    "wsl_build_channel": "AVAILABLE",
    "evidence": "wsl.exe -e bash -lc succeeded at 13:11 (session restarted after the blacklist entry was removed)",
    "toolchain": {"rustc": "1.95.0", "cargo": "1.95.0", "make": "GNU Make 4.3",
                  "aarch64-linux-gnu-gcc": "/usr/bin/aarch64-linux-gnu-gcc"},
    "verdict": "BUILD_CHANNEL_READY",
})

jwrite(NEW / "build-verification.json", {
    "schema": "xk-20261111-t01-build-verification/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-6",
    "source_tree": "/home/xitoulaoxi/xk56 (copied from xk54)",
    "build_command": "bash ~/wb-slice6.sh (agent-launched wsl.exe -e bash -lc)",
    "build_log": str(MB / "wsl-build.log"),
    "build_log_sha256": sha(MB / "wsl-build.log"),
    "build_rc": 0,
    "binary": {"path": str(binp), "bytes": binp.stat().st_size, "sha256": sha(binp)},
    "expected_change": "mapcount MAX_FRAMES 1<<20 -> 0x140000; report() uses the constant",
    "patch": {"path": str(MB / "slice6.patch"), "sha256": sha(MB / "slice6.patch"),
              "lines_changed": 2, "content": (MB / "slice6.patch").read_text(encoding="utf-8")},
    "config": {"path": str(MB / "kernel.config"), "sha256": sha(MB / "kernel.config")},
    "elf": {"path": str(MB / "kernel.elf"), "bytes": (MB / "kernel.elf").stat().st_size,
            "sha256": sha(MB / "kernel.elf")},
    "probe": {"path": str(MB / "xkroll6_test"), "bytes": (MB / "xkroll6_test").stat().st_size,
              "sha256": sha(MB / "xkroll6_test"),
              "elf_machine": 183, "arch": "aarch64", "compile_log_empty": True},
    "manifest_reported_sha256": man["binary"]["sha256"],
    "sha256_matches_manifest": man["binary"]["sha256"] == sha(binp),
    "verdict": "BUILT_AND_HASH_VERIFIED",
    "not_claimed": "MAPCOUNT_SLICE_PASS still requires guest measurements; this build only fixes the PFN table capacity and the report() literal.",
})

jwrite(NEW / "mapcount-slice-verdict-update.json", {
    "schema": "xk-20261111-t01-mapcount-slice-verdict-update/1",
    "generated_utc": NOW,
    "supersedes": "mapcount-slice-verdict.json",
    "verdict": "BUILD_READY_AWAITING_GUEST_TEST",
    "closed_by_build": ["PFN table capacity raised to 0x140000 frames", "report() no longer hardcodes 1048576"],
    "still_open": [
        "allocator RAM regions from a booted guest",
        "low / high / boundary frame 0->1->0 measured",
        "device attribute predicate and same-entry attribute flip",
        "injection bound to identity with atomic one-shot consumption",
        "rollback query on every installed child VA",
        "sparse by original PFN 1->0->0",
        "shared/COW, RSS and frame reuse on the same candidate",
    ],
    "decision": "MAPCOUNT_SLICE_PASS not claimed",
})

attempts = [
    {"seq": 6, "type": "WSL_CHANNEL_RESTORED", "status": "DONE", "note": "blacklist entry removed by user; session restarted"},
    {"seq": 7, "type": "BUILD_SLICE6", "status": "DONE", "note": "1m47s, BUILD_RC=0, sha256 0a2123f9..."},
    {"seq": 8, "type": "COMPILE_PROBE", "status": "DONE", "note": "aarch64 ELF machine 183, 706432 B, no warnings"},
    {"seq": 9, "type": "A_LINE_QEMU", "status": "PENDING", "note": "PFN coverage guest measurement is next"},
]
(NEW / "attempts.jsonl").write_text(
    "\n".join(json.dumps(x, ensure_ascii=False) for x in attempts) + "\n", encoding="utf-8"
)

(NEW / "round-addendum.md").write_text("""# slice-6 构建补记

13:11 用户移除程序黑名单并重启会话后，`wsl.exe` 调用成功。随后由本会话直接执行 `bash ~/wb-slice6.sh`，1 分 47 秒完成：

- Rust 1.95.0 / cargo 1.95.0 / GNU Make 4.3 / `aarch64-linux-gnu-gcc` 全部可用；
- 从 `/home/xitoulaoxi/xk54` 复制出 `xk56`，只改 `mapcount.rs` 两行（`MAX_FRAMES` 与 `report()` 里写死的 `tracked_frames`）；
- 构建 `xk-mapcount-slice-6.bin`，8,556,322 B，SHA-256 `0a2123f9…`，`BUILD_RC=0`；
- 归档 ELF（238 MB）、`.config`、累积 patch、完整构建日志；
- 编译 `xkroll6_test` 为 aarch64 静态 ELF（machine 183），编译日志为空、无警告；
- 生成 `build-manifest.json`，哈希已独立复算一致。

**这不是 `MAPCOUNT_SLICE_PASS`。** slice-6 只解决 PFN 表容量：设备属性谓词、注入身份绑定与原子消费、回滚按已装 VA 复查、稀疏按原 PFN，都还没改内核，也没有任何客机实测。裁决更新为 `BUILD_READY_AWAITING_GUEST_TEST`。

下一步：启动诊断 VM，先用 procfs 验证高 PFN 可查（闭合 PFN 覆盖），再按 `probe-design.md` 跑探针；之后构建 slice-7 补齐剩余内核改动。
""", encoding="utf-8")

report = T01 / "round-report.md"
with report.open("a", encoding="utf-8") as fh:
    fh.write("\n## 后续（13:13，构建通道恢复）\n\n"
             "用户移除程序黑名单并重启后，本会话已直接构建 `xk-mapcount-slice-6.bin`（SHA-256 `0a2123f9…`，`BUILD_RC=0`），"
             "并编译出 aarch64 探针 `xkroll6_test`。详见 `slice6-build/`。"
             "裁决更新为 `BUILD_READY_AWAITING_GUEST_TEST`；`MAPCOUNT_SLICE_PASS` 仍未闭合。\n")

# Stage the guest-side material for the next VM session.
probe_dst = REPO / "guest/xkroll6_test"
shutil.copy2(MB / "xkroll6_test", probe_dst)
driver = REPO / "guest/rollall-test7.sh"
driver.write_text("""#!/bin/sh
# R55/R56 mapcount probe driver. Run inside the guest after HTTP staging.
set -u
T=/tmp/xk-xkroll6_test
GO=/tmp/xk-go-rb6
echo "ALL7_BEGIN"
chmod +x "$T" 2>/dev/null
rm -f "$GO-iso" "$GO-post" /tmp/xk-rb6.log
"$T" rollback "$GO" > /tmp/xk-rb6.log 2>&1 &
RP=$!
i=0
while [ "$i" -lt 50 ]; do grep -q '^RB6 ' /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
PID=$(sed -n 's/^RB6 pid=\\([0-9]*\\).*/\\1/p' /tmp/xk-rb6.log)
BAS=$(sed -n 's/^RB6 .*base=\\([0-9]*\\).*/\\1/p' /tmp/xk-rb6.log)
echo "RB6_IDENT pid=$PID base=$BAS"
i=0
while [ "$i" -lt 50 ]; do grep -q RB6_ARMED /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
sh -c 'echo ISOLATED_FORK_OK'
echo "ISOLATED_FORK_RC=$?"
touch "$GO-iso"
i=0
while [ "$i" -lt 50 ]; do grep -q RB6_POST_WAIT /tmp/xk-rb6.log 2>/dev/null && break; sleep 0.2; i=$((i+1)); done
off=0
while [ "$off" -lt 4 ]; do h=$(printf '%x' $((BAS + off*4096))); echo "RB6_PAGE stage=post off=$off $(cat /proc/$PID/xk-pfn-$h 2>/dev/null)"; off=$((off+1)); done
touch "$GO-post"
wait "$RP"
echo "RB6_EXIT=$?"
cat /tmp/xk-rb6.log
echo "EVENTS_BEGIN"
cat /proc/self/xk-rollback-events 2>/dev/null
echo "EVENTS_END"
echo "--- sparse ---"
"$T" sparse
echo "SPARSE_EXIT=$?"
echo "--- shared ---"
"$T" shared
echo "SHARED_EXIT=$?"
echo "ALL7_END"
""", encoding="utf-8")
(REPO / "guest/serve-20261111-t01.txt").write_text(
    "# Staging manifest for task book 01 A-line VM session\n"
    "guest/xkroll6_test\n"
    "guest/rollall-test7.sh\n",
    encoding="utf-8",
)
print("after_build written", NEW)
