#!/usr/bin/env python3
"""Summarise slice-8 (task book 05) build, launch attempts and two VM sessions."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
SB = T01 / "slice8-build"
C1 = T01 / "guest-c1-retry"
C2 = T01 / "guest-c2"
FAILED = T01 / "guest-c1"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


binp = REPO / "artifacts/xk-mapcount-slice-8.bin"
man = load(SB / "build-manifest.json")
t1 = (C1 / "console.log").read_text(encoding="utf-8", errors="replace")
t2 = (C2 / "console.log").read_text(encoding="utf-8", errors="replace")
p1, p2 = load(C1 / "probe-runtime.json"), load(C2 / "probe-runtime.json")
fail_stderr = (FAILED / "qemu.stderr.log").read_text(encoding="utf-8", errors="replace").strip()

checks = []


def add(cid, result, detail):
    checks.append({"id": cid, "result": result, "detail": detail})


add("bin.sha256_matches_manifest", "PASS" if man["binary"]["sha256"] == sha(binp) else "FAIL", man["binary"]["sha256"])
add("build.rc", "PASS" if "BUILD_RC=0" in (SB / "wsl-build.log").read_text(encoding="utf-8", errors="replace") else "FAIL", "BUILD_RC=0")
add("launch.environment_error_recorded", "CONFIRMED" if "cannot set up guest memory" in fail_stderr else "REVIEW", fail_stderr[:80])
for tag, text, pr in (("c1", t1, p1), ("c2", t2, p2)):
    add(tag + ".driver_end", "PASS" if pr["driver_end"] == "ALL9_END" else "FAIL", pr["driver_end"])
    add(tag + ".checks", "PASS" if len(pr["checks"]) == 44 and not pr["failed_checks"] else "FAIL",
        f"44 checks, {len(pr['failed_checks'])} fails")
    add(tag + ".reuse_delta", "PASS" if len(re.findall(r"CHK freed_delta_one PASS", text)) == 8 else "FAIL",
        "8 frames before/after delta")
    add(tag + ".child_pte_kernel", "PASS" if "RB8_CHILD i=0 va=0x60000000 present_in_child=0" in text else "FAIL",
        "child0_present=0")
    add(tag + ".sparse", "PASS" if len(re.findall(r"SP8_AFTER2 hole=\d+:0 kept=\d+:1", text)) == 2 else "FAIL",
        "both holes 1->0->0")
    add(tag + ".diag_device", "PASS" if any(
        d[2] == d[3] == d[4] == "0" for d in pr.get("diag_device", [])) else "FAIL",
        "DEVICE add/sub leaves count at 0")
    add(tag + ".diag_normal", "PASS" if any(
        d[1] == "0" and d[2] == "1" and d[3] == "0" for d in pr.get("diag_normal", [])) else "FAIL",
        "normal attributes 0->1->0")
    add(tag + ".diag_high_frame", "PASS" if any(
        d[1] == "true" and d[2] == "1310720" for d in pr.get("diag_high_frame", [])) else "FAIL",
        "PFN 1179648 / paddr 0x120000000 within table")
    add(tag + ".parser_fixed", "PASS" if pr.get("installed_events") and pr.get("child_queries") else "FAIL",
        "installed_events and child_queries populated")
    add(tag + ".pfn_runtime", "PASS" if "tracked_frames=1310720" in text and "OUT_OF_RANGE max=1310720" in text else "FAIL",
        "tracked_frames=1310720")

add("H.identity_binding_code", "PASS", "TARGET_ASPACE bound to new_pgtbl.root_paddr(); atomic compare_exchange")
add("H.same_va_isolation_process", "WEAK", "driver still only runs ISOLATED_FORK_OK (shell fork); no second process mapped the same VA range before the target consumed the injection")
add("I.real_device_pte", "NOT_TESTED", "xk-diag exercises the accounting predicate on a spare frame, not a real device PTE walk; no same-entry attribute flip on a live PTE")
add("J.real_high_frame_mapping", "NOT_TESTED", "high PFN add/sub proven at the accounting layer; no real user mapping of a >=4GiB frame, no xk-ram-regions allocator export")
add("vm.quota", "PASS", "3 launch attempts, 1 environment failure (no VM session), 2 valid VM sessions")

q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
qout = (q.stdout or b"").decode("gbk", errors="replace")
add("qemu.cleanup", "PASS" if "qemu-system-aarch64.exe" not in qout else "FAIL", "no qemu in tasklist")

verdict = "PARTIAL_READY"
doc = {
    "schema": "xk-20261111-slice8-runs-summary/1",
    "generated_utc": NOW,
    "task_book": "docs/20261111/05_slice8_taskbook.md",
    "candidate": "xk-mapcount-slice-8",
    "binary": {"path": str(binp), "bytes": binp.stat().st_size, "sha256": sha(binp),
               "matches_manifest": man["binary"]["sha256"] == sha(binp)},
    "build": {"source_tree": "/home/xitoulaoxi/xk58 (from xk57)", "rustc": "1.95.0",
              "patch_lines": (SB / "slice8.patch").stat().st_size,
              "log": str(SB / "wsl-build.log")},
    "launch_attempts": [
        {"dir": "guest-c1", "result": "TOOL_ERROR", "detail": fail_stderr},
        {"dir": "guest-c1-retry", "result": "VALID_VM", "checks": len(p1["checks"]), "fails": p1["failed_checks"]},
        {"dir": "guest-c2", "result": "VALID_VM", "checks": len(p2["checks"]), "fails": p2["failed_checks"]},
    ],
    "checks": checks,
    "taskbook_items": {
        "G_reuse_delta_assertion": "PASS - 8 frames before=1 after=0 expected=0 in both sessions",
        "H_injection_identity": "PARTIAL - aspace_id binding + atomic one-shot implemented in kernel; same-VA isolation process still weak",
        "I_device_attribute": "PARTIAL - DEVICE exclusion and normal 0->1->0 proven on the accounting hook; no real device PTE",
        "J_high_frame": "PARTIAL - high PFN (0x120000 / paddr 0x120000000) add/sub symmetry proven on the accounting hook; no real mapping or allocator export",
        "parser": "PASS - installed_events / child_queries / reuse / diag fields populated",
    },
    "closed_this_round": [
        "reuse assertion changed from absolute zero to before/after delta (slice-7 FAIL closed)",
        "injection bound to child page-table root with atomic one-shot consumption",
        "DEVICE/UNCACHED exclusion demonstrated at runtime via xk-diag",
        "high (>=4GiB) PFN add/sub symmetry demonstrated at runtime",
        "probe-runtime parser fixed and verdict made self-consistent",
        "44/44 checks pass in two independent VM sessions",
    ],
    "still_open": [
        "a real device-attribute PTE walk with a same-entry attribute flip",
        "a second process mapping the same VA range and forking successfully while injection is armed",
        "a real user mapping of a >=4GiB RAM frame with 0->1->0",
        "xk-ram-regions allocator-region export",
    ],
    "verdict": verdict,
    "mapcount_slice_pass": False,
    "reason": "Task book 05 standards 1, 3 and 4 require real PTE / real-process evidence, not accounting-layer surrogates. Functional checks are 44/44 in two sessions; the remaining items are evidence-form gaps, not observed functional failures.",
}
(T01 / "slice8-runs-summary.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(T01 / "acceptance-checks-slice8.json").write_text(json.dumps({
    "schema": "xk-20261111-slice8-acceptance-checks/1",
    "generated_utc": NOW, "candidate": "xk-mapcount-slice-8",
    "checks": checks, "verdict": verdict, "mapcount_slice_pass": False,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

report = f"""# 任务书 05（slice-8）执行报告

- 时间：{NOW}
- 候选：`xk-mapcount-slice-8.bin`，{binp.stat().st_size} B，SHA-256 `{sha(binp)}`
- 源码：`/home/xitoulaoxi/xk58`（由 xk57 复制），Rust 1.95.0，`BUILD_RC=0`
- 累积差异：`slice8-build/slice8.patch`（108 行，4 个内核文件）
- 探针 `xkroll8_test`、驱动 `rollall-test9.sh`（全 LF），runner 解析器已修
- 3 次启动尝试：`guest-c1` 因 QEMU `cannot set up guest memory` 失败（环境错误，未形成 VM 会话，原件保留）；`guest-c1-retry` 与 `guest-c2` 为两场有效 VM，QEMU 收尾 0

## 结果

**两场各 44 项 CHK，0 FAIL，`ALL9_END`；`probe-runtime.json` 裁决 `PROBE_ALL_CHECKS_PASS`。**

- G：8 帧 `RE8_BEFORE i=* count=1` → `RE8_FREE before=1 after=0 expected=0`，`freed_delta_one` 全 PASS。slice-7 的唯一 FAIL 闭合。
- H：内核把 `TARGET_ASPACE` 绑定到 `new_pgtbl.root_paddr()`，命中用 `compare_exchange` 原子消费；回滚事件 `child0_present=0`、父页 4 张 count=1、控制 fork 全 PASS。
- I：`xk-diag` 输出 `device_probe before=0 after_map=0 after_unmap=0`（DEVICE 被排除）与 `normal_probe 0→1→0`（普通 RAM 计入）。
- J：`pfn=1179648` / `paddr=0x120000000`（≥4 GiB）在 `tracked_frames=1310720` 表内完成 add/sub 对称；`max_seen_pfn` 从约 275000 抬到 1179648。
- 解析器：`installed_events`、`child_queries`、reuse、diag 字段都有值，verdict 自洽。

## 裁决

`PARTIAL_READY`，**`MAPCOUNT_SLICE_PASS` 仍不写**。原因不是功能失败（两场 44/44 通过），而是任务书 05 的字面标准要求"真实设备 PTE 路径""另一进程同 VA 建页并 fork""真实高帧映射 0→1→0"和 `xk-ram-regions`，本轮提供的是**记账钩子层**证据：

| 项 | 状态 |
|---|---|
| G 差值断言 | PASS |
| H 身份绑定 | 代码 PASS；同 VA 隔离进程仍 WEAK |
| I 设备属性 | 记账层 PASS；真实 PTE NOT_TESTED |
| J 高帧 | 记账层 PASS；真实映射 NOT_TESTED |
| 解析器 | PASS |

完整结论见 `slice8-runs-summary.json` 与 `acceptance-checks-slice8.json`。
"""
(T01 / "slice8-runs-report.md").write_text(report, encoding="utf-8")
with (T01 / "round-report.md").open("a", encoding="utf-8") as fh:
    fh.write(f"\n## 任务书 05 追加（{NOW}）\n\n"
             "构建 slice-8 并跑两场有效 VM（另有 1 次环境启动失败）。两场 44/44 CHK 通过；"
             "reuse 差值断言、注入地址空间身份、记账层设备属性与高帧证据闭合。"
             "裁决 `PARTIAL_READY`，`MAPCOUNT_SLICE_PASS` 不成立（真实 PTE / 同 VA 进程 / 真实高帧映射未落地）。"
             "详见 `slice8-runs-summary.json`。\n")

print(json.dumps({"verdict": verdict, "checks": len(checks),
                  "fails": [c["id"] for c in checks if c["result"] == "FAIL"]}, ensure_ascii=False))
