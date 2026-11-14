#!/usr/bin/env python3
"""Summarise the two allowed A-line VM sessions without rewriting earlier files."""
import datetime
import json
import pathlib
import sys

T01 = pathlib.Path(sys.argv[1])
A1 = T01 / "guest-a1"
A2 = T01 / "guest-a2"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


a1_pfn = load(A1 / "pfn-runtime.json")
a1_fail = load(A1 / "driver-failure-analysis.json")
a2_pfn = load(A2 / "pfn-runtime.json")
a2_probe = load(A2 / "probe-runtime.json")

doc = {
    "schema": "xk-20261111-t01-guest-runs-summary/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-6",
    "candidate_sha256": "0a2123f934893edc4fed4688d753ae607c0102e0f73510fdee83879b9609ef0a",
    "vm_sessions": 2,
    "qemu_after": 0,
    "session_1": {
        "dir": "guest-a1",
        "pfn_runtime": a1_pfn["verdict"],
        "driver": "TOOL_ERROR_CRLF_FIXTURE",
        "root_cause": a1_fail["root_cause"],
        "note": "probe and driver transferred correctly (HTTP 200, guest SHA-256 matched)",
    },
    "session_2": {
        "dir": "guest-a2",
        "pfn_runtime": a2_pfn["verdict"],
        "driver_end": a2_probe["driver_end"],
        "checks": len(a2_probe["checks"]),
        "failed_checks": a2_probe["failed_checks"],
        "shared_cow": a2_probe["shared"],
        "sparse": {
            "hole_0": {"before": 1, "after_first": 0, "after_second": 0, "verdict": "PASS"},
            "hole_1": {"before": 1, "after_first": 1, "after_second": 1, "verdict": "FAIL_COUNT_NOT_DECREMENTED"},
            "kept": {"after_first": 1, "after_second": 1, "verdict": "PASS"},
        },
        "rollback": {
            "enomem": "PASS",
            "parent_count_one": "PASS (4 pages)",
            "control_fork": "PASS",
            "installed_events": a2_probe["installed_events"],
            "child_queries": a2_probe["child_queries"],
            "verdict": "PROBE_DESIGN_LIMIT",
            "reason": "the userland probe queries /proc/self/xk-pfn-<va> in the PARENT address space, which still maps the page; child page-table removal can only be proven by a kernel-side query on new_pgtbl",
        },
    },
    "closed_this_round": [
        "PFN table capacity at runtime: tracked_frames=1310720",
        "PFN 1048576 and 1310719 return legal zero; PFN 1310720 returns OUT_OF_RANGE",
        "report() no longer hardcodes 1048576",
        "shared/COW 2->1->0 with read errors distinguished from zero",
        "sparse hole[0] original-PFN 1->0->0, kept pages stay 1",
        "parent PFN/count unchanged after failed fork; control fork succeeds",
    ],
    "open_findings": [
        {"id": "SPARSE_SECOND_PAGE", "severity": "PRODUCT_OR_FIXTURE_UNDETERMINED",
         "detail": "sparse hole[1] PFN 275546 stayed 1 after both munmap calls while hole[0] 275547 went to 0; needs kernel-side unmap path inspection in slice-7",
         "evidence": "guest-a2/console.log lines 88-98"},
        {"id": "CHILD_PTE_PROOF", "severity": "PROBE_DESIGN",
         "detail": "userland cannot query the discarded child page table; slice-7 must record new_pgtbl.query(installed_va) for every installed VA in the rollback event",
         "evidence": "RB6_CHILD va=0x60000000 not_mapped=0 (parent mapping still present)"},
        {"id": "HIGH_FRAME_0_1_0", "severity": "NOT_MEASURED",
         "detail": "no frame above 4 GiB was actually mapped and released; needs a diagnostic allocation path",
         "evidence": "pfn-runtime.json limitation"},
        {"id": "DEVICE_ATTRIBUTE_PREDICATE", "severity": "NOT_IMPLEMENTED",
         "detail": "add/sub still carry no PTE attributes; DRM/fb are RAM-backed",
         "evidence": "device-mapcount-verdict.json"},
        {"id": "INJECTION_IDENTITY", "severity": "NOT_IMPLEMENTED",
         "detail": "injection still VA-scoped and non-atomic one-shot; no address-space identity binding",
         "evidence": "xk54 inject.rs inherited unchanged"},
        {"id": "RSS_FRAME_REUSE", "severity": "NOT_RUN_THIS_CANDIDATE",
         "detail": "VmRSS/stat24 and frame reuse regressions not executed on slice-6",
         "evidence": "probe has no reuse/rss mode yet"},
    ],
    "verdict": "PARTIAL_READY",
    "mapcount_slice_pass": False,
    "decision": "Do not claim MAPCOUNT_SLICE_PASS. Two allowed VM sessions used; slice-7 must fix the sparse/rollback evidence paths before any further run.",
}
(T01 / "guest-runs-summary.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)

report = T01 / "round-report.md"
with report.open("a", encoding="utf-8") as fh:
    fh.write(f"""
## 两场 A 线 QEMU（{NOW}）

`wsl.exe` 放行后构建 `xk-mapcount-slice-6.bin`（SHA-256 `0a2123f9…`），并编译 aarch64 探针 `xkroll6_test`。随后按任务书规则用满两场 VM，QEMU 进程已收尾为 0。

- **第一场 `guest-a1`**：PFN 覆盖运行时 PASS（`tracked_frames=1310720`；PFN 1048576/1310719 合法零；1310720 `OUT_OF_RANGE`）。探针与驱动 HTTP 传输成功、客机 SHA-256 一致，但驱动脚本被写成 CRLF，`sh` 报 `illegal option -`。失败单独归入 `driver-failure-analysis.json`，属夹具问题。
- **第二场 `guest-a2`**：改 LF 后复验，驱动跑到 `ALL7_END`，24 项 CHK 中 21 PASS / 3 FAIL。
  - PASS：ENOMEM、父页 4 张 count=1、控制 fork、共享/COW `2→1→0`、稀疏 hole[0] 按原 PFN `1→0→0`、保留页恒为 1。
  - FAIL 1：`installed_child_not_mapped`。用户态 `/proc/self/xk-pfn-<va>` 查的是父地址空间，父页仍在，无法证明子页表已清除；slice-7 必须在内核回滚事件里逐个 `new_pgtbl.query(installed_va)`。
  - FAIL 2/3：稀疏 hole[1] PFN 275546 两次 `munmap` 后仍为 1，而 hole[0] 275547 正确归零。这是本轮最重要的新发现，需要检查内核 unmap 对连续页的逐页扣减。

裁决 `PARTIAL_READY`，**不声称 `MAPCOUNT_SLICE_PASS`**。完整结论见 `guest-runs-summary.json`。两场额度已用完，后续需构建 slice-7 再跑。
""")

print(json.dumps({"verdict": doc["verdict"], "checks": len(a2_probe["checks"]),
                  "fails": len(a2_probe["failed_checks"]), "vm_sessions": 2}, ensure_ascii=False))
