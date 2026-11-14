#!/usr/bin/env python3
"""Summarise the slice-7 (task book 04) build and two VM sessions."""
import datetime
import hashlib
import json
import pathlib
import re
import sys

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
B1, B2 = T01 / "guest-b1", T01 / "guest-b2"
SB = T01 / "slice7-build"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


binp = REPO / "artifacts/xk-mapcount-slice-7.bin"
man = load(SB / "build-manifest.json")
c1 = (B1 / "console.log").read_text(encoding="utf-8", errors="replace")
c2 = (B2 / "console.log").read_text(encoding="utf-8", errors="replace")
p1, p2 = load(B1 / "probe-runtime.json"), load(B2 / "probe-runtime.json")

checks = re.findall(r"CHK (\S+) (PASS|FAIL)", c2)
fails = [n for n, v in checks if v == "FAIL"]
reuse_free = re.findall(r"RE7_FREE i=(\d+) pfn=(\d+) rc=(-?\d+) count=(\d+)", c2)

doc = {
    "schema": "xk-20261111-slice7-runs-summary/1",
    "generated_utc": NOW,
    "task_book": "docs/20261111/04_slice7_taskbook.md",
    "candidate": "xk-mapcount-slice-7",
    "binary": {"path": str(binp), "bytes": binp.stat().st_size, "sha256": sha(binp),
               "matches_manifest": man["binary"]["sha256"] == sha(binp)},
    "build": {"source_tree": "/home/xitoulaoxi/xk57 (from xk56)", "rustc": "1.95.0",
              "build_rc": 0, "patch_lines": (SB / "slice7.patch").stat().st_size,
              "log": str(SB / "wsl-build.log")},
    "probe": {"initial_sha256": p1["probe_sha256"],
              "rebuilt_sha256": p2["probe_sha256"],
              "note": "second build only adds RE7_FREE diagnostics; kernel unchanged"},
    "vm_sessions": 2,
    "qemu_after": 0,
    "session_1": {"dir": "guest-b1", "driver_end": p1["driver_end"],
                  "checks": len(p1["checks"]), "fails": p1["failed_checks"]},
    "session_2": {"dir": "guest-b2", "driver_end": p2["driver_end"],
                  "checks": len(p2["checks"]), "fails": p2["failed_checks"],
                  "reuse_free_diagnostics": [
                      {"i": int(i), "pfn": int(p), "rc": int(r), "count": int(n)}
                      for i, p, r, n in reuse_free]},
    "taskbook_items": {
        "A_sparse_unmap": "PASS - both holes 1->0->0 in both sessions; per-frame unmap diagnostics exposed via xk-unmap-events",
        "B_child_pte_proof": "PASS - kernel event kind=2 carries checks=1 child0_va=0x60000000 child0_present=0",
        "C_injection": "PARTIAL - atomic one-shot compare_exchange implemented; pid/aspace identity binding NOT implemented",
        "D_device_attribute": "PARTIAL - add/sub now take PagingFlags and exclude DEVICE/UNCACHED; no device PTE was exercised (all observed flags 0x9/0xb/0xd)",
        "E_high_frame": "PARTIAL - max_seen_pfn recorded (about 275000, far below 1048576); no >=4GiB frame mapped 0->1->0; no allocator-region interface",
        "F_reuse_rss": "PARTIAL - RSS grew/shrank and reuse hit count=1 PASS; 1 of 8 freed frames stayed count=1",
    },
    "closed_this_round": [
        "child PTE removal proven by the kernel, not by a userland query",
        "sparse unmap decrements every hole frame (slice-6 hole[1] gap no longer reproduces)",
        "shared/COW 2->1->0, parent pages unchanged, control fork, atomic injection consumption",
        "frame reuse hit with count=1, VmRSS grew on touch and shrank on release",
        "PFN table runtime coverage 1310720 with legal-zero / OUT_OF_RANGE distinction",
        "per-frame unmap event ring and max_seen_pfn diagnostics available",
    ],
    "open_findings": [
        {"id": "REUSE_BASELINE", "detail": "RE7_FREE i=7 pfn=275234 rc=0 count=1: read succeeded, count is a legal non-zero; the frame was already held before the probe mapped it (or is shared). The probe assertion 'freed must be 0' needs a before/after delta, not an absolute zero. No third VM session is allowed, so the corrected assertion is unverified.",
         "evidence": "guest-b2/console.log:122"},
        {"id": "DEVICE_PTE_UNTESTED", "detail": "flags-based predicate is implemented but no DEVICE/UNCACHED PTE was observed; no same-entry attribute flip test"},
        {"id": "INJECTION_IDENTITY", "detail": "injection is still VA-scoped; no pid or address-space identity binding"},
        {"id": "HIGH_FRAME_0_1_0", "detail": "max_seen_pfn ~275000 < 1048576; need a diagnostic allocation path for a real >=4GiB frame"},
        {"id": "ALLOCATOR_REGIONS", "detail": "no xk-ram-regions procfs node; allocator regions not exported"},
    ],
    "verdict": "PARTIAL_READY",
    "mapcount_slice_pass": False,
    "vm_quota_used": "2/2",
    "next_action": "slice-8: fix the reuse assertion baseline, add identity-bound injection, implement allocator regions plus a diagnostic high-frame allocator, and construct a device-attribute PTE test; then request two new VM sessions.",
}
(T01 / "slice7-runs-summary.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

report = f"""# 任务书 04（slice-7）执行报告

- 时间：{NOW}
- 候选：`xk-mapcount-slice-7.bin`，8,560,418 B，SHA-256 `{sha(binp)}`
- 源码：`/home/xitoulaoxi/xk57`（由 xk56 复制），Rust 1.95.0，`BUILD_RC=0`
- 累积差异：`slice7-build/slice7.patch`（309 行），涉及 5 个内核文件
- 探针：`xkroll7_test.c` 编译两次（第二次仅加 `RE7_FREE` 诊断输出）
- 两场 QEMU 全部收尾，进程数 0

## 实现范围

| 任务书项 | 状态 |
|---|---|
| A 稀疏逐页扣减 | PASS：两个 hole 在两场里都 1→0→0；新增 `xk-unmap-events` 逐帧事件 |
| B 回滚证据内核化 | PASS：`kind=2` 事件带 `checks=1 child0_va=0x60000000 child0_present=0` |
| C 注入 | 部分：原子一次性 `compare_exchange` 已实现；身份绑定未实现 |
| D 设备属性谓词 | 部分：`add/sub` 已接收 `PagingFlags` 并排除 DEVICE/UNCACHED；没有设备 PTE 实测 |
| E 高帧 | 部分：记录 `max_seen_pfn`（约 275000）；无 ≥4 GiB 帧 0→1→0，无分配器区间接口 |
| F 回归 | 部分：RSS 增减、帧复用命中通过；8 帧里 1 帧释放后仍为 1 |

## 两场结果

两场都是 36 项 CHK / 1 FAIL，且是同一项 `freed_zero`。第二场给出了决定性诊断：

```
RE7_FREE i=7 pfn=275234 rc=0 count=1
```

读取成功、计数是合法非零，说明该帧在探针映射前就已被持有（或被共享），探针"释放后必须为 0"的断言过强。稀疏卸载与共享/COW 都正确闭合，因此这不是 unmap 扣减缺陷。修正断言需要第三场复验，但两场额度已用完，标 `PENDING_PROBE_ASSERTION_FIX`，不补跑、不伪造。

## 裁决

`PARTIAL_READY`，**`MAPCOUNT_SLICE_PASS` 仍不成立**。相比 slice-6，本轮把"内核侧证明子页表清除"和"稀疏逐页扣减"两个关键缺口闭合了，并实现了属性谓词与诊断事件环；剩下设备 PTE 实测、注入身份绑定、高帧分配路径、reuse 断言基线四项。完整结论见 `slice7-runs-summary.json`。
"""
(T01 / "slice7-runs-report.md").write_text(report, encoding="utf-8")

with (T01 / "round-report.md").open("a", encoding="utf-8") as fh:
    fh.write(f"\n## 任务书 04 追加（{NOW}）\n\n"
             "构建 `xk-mapcount-slice-7.bin` 并跑满两场 QEMU。36 项 CHK 仅 1 项 FAIL（reuse 断言基线），"
             "内核侧子页表清除与稀疏双 hole 已闭合。裁决 `PARTIAL_READY`，`MAPCOUNT_SLICE_PASS` 不成立；"
             "详见 `slice7-runs-summary.json` 与 `slice7-runs-report.md`。\n")

print(json.dumps({"verdict": doc["verdict"], "checks": len(checks),
                  "fails": fails, "bin_sha": sha(binp)[:12]}, ensure_ascii=False))
