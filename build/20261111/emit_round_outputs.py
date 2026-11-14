#!/usr/bin/env python3
"""Emit the 2026-11-11 task-book execution outputs (offline-only round)."""
import datetime
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]).resolve()
REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = ROOT / "continue-20261111-t01"
T02 = ROOT / "continue-20261111-t02"
T03 = ROOT / "continue-20261111-t03"
R55 = REPO / "experiments/FINALS-RUNS/20261110T1716Z/continue-r55-manual"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
INPUT_BIN = REPO / "artifacts/xk-mapcount-slice-5.bin"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def jwrite(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def lines(path, rows):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def handoff(directory, verdicts, blocker, next_action, vm_launches=0):
    evidence = []
    for p in sorted(directory.rglob("*")):
        if p.is_file() and p.name != "handoff.json":
            evidence.append({
                "rel": str(p.relative_to(directory)).replace("\\", "/"),
                "bytes": p.stat().st_size,
                "sha256": sha(p),
            })
    jwrite(directory / "handoff.json", {
        "schema": "xk-20261111-handoff/1",
        "finished_utc": NOW,
        "vm_launches": vm_launches,
        "qemu_after": 0,
        "verdicts": verdicts,
        "blocker": blocker,
        "next_action": next_action,
        "evidence": evidence,
    })


# ---------------- T01 ----------------
jwrite(T01 / "preflight.json", {
    "schema": "xk-20261111-t01-preflight/1",
    "generated_utc": NOW,
    "task_book": "docs/20261111/01_mapcount_closure.md",
    "checks": [
        {"id": "wsl_build_channel", "status": "BLOCKED",
         "detail": "In the 2026-11-11 01:16 session, wsl.exe was refused by the host program blacklist (PROGRAM BLOCKED BY SECURITY POLICY). Not retried in this round: the task book and the sandbox policy forbid retrying or routing around a blocked program.",
         "action_required": "Remove wsl.exe from Security Center -> Command Security -> Program Blacklist, or provide a Linux build host with Rust 1.95.0."},
        {"id": "host_toolchain", "status": "MISSING",
         "detail": "cargo, rustc, rustup, aarch64-linux-gnu-gcc and docker are absent from the Windows PATH; no aarch64 cross build is possible on Windows."},
        {"id": "qemu", "status": "AVAILABLE_NOT_USED",
         "detail": "qemu-system-aarch64 exists at C:/Program Files/qemu/. No VM was launched because no new candidate could be built."},
        {"id": "input_candidate", "status": "PRESENT",
         "detail": "artifacts/xk-mapcount-slice-5.bin", "sha256": sha(INPUT_BIN)},
        {"id": "existing_artifacts", "status": "PRESENT",
         "detail": "R54/R55 DTB, patches, probe source and host gate scripts are readable."},
    ],
    "verdict": "BLOCKED_BUILD_CHANNEL",
})

jwrite(T01 / "build-manifest.json", {
    "schema": "xk-20261111-t01-build-manifest/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-5 (input candidate, unchanged)",
    "build_status": "NOT_RUN_WSL_BLOCKED",
    "reason": "No Linux build channel; see preflight.json.",
    "artifact": {"path": str(INPUT_BIN), "bytes": INPUT_BIN.stat().st_size, "sha256": sha(INPUT_BIN)},
    "new_patch": None,
    "new_candidate": None,
    "probe_source": {
        "path": str(T01 / "src/xkroll6_test.c"),
        "sha256": sha(T01 / "src/xkroll6_test.c"),
        "status": "SOURCE_PREPARED_NOT_COMPILED_NOT_RUN",
    },
    "input_material": [
        {"path": str(R55 / "pfn-coverage.json"), "sha256": sha(R55 / "pfn-coverage.json")},
        {"path": str(R55 / "device-mapcount-verdict.json"), "sha256": sha(R55 / "device-mapcount-verdict.json")},
        {"path": str(REPO / "experiments/FINALS-RUNS/20261110T1613Z/continue-r54-manual/build/slice5.patch"),
         "sha256": sha(REPO / "experiments/FINALS-RUNS/20261110T1613Z/continue-r54-manual/build/slice5.patch")},
    ],
})

r55_pfn = json.loads((R55 / "pfn-coverage.json").read_text(encoding="utf-8"))
jwrite(T01 / "pfn-coverage.json", {
    "schema": "xk-20261111-t01-pfn-coverage/1",
    "generated_utc": NOW,
    "verdict": "COVERAGE_GAP_CONFIRMED_STATIC",
    "method": "STATIC_DTB_PLUS_OFFLINE_ASSERTIONS",
    "limitation": "No booted guest and no allocator-region export; the 0->1->0 measurement is still outstanding.",
    "dtb": r55_pfn["dtb"],
    "memory_regions": r55_pfn["memory_regions"],
    "table": r55_pfn["table"],
    "gap": r55_pfn["gap"],
    "offline_assertions": {
        "path": "pfn-offline-assertions.json",
        "sha256": sha(T01 / "pfn-offline-assertions.json"),
        "verdict": "OFFLINE_ASSERTIONS_PASS",
        "cases": 6,
    },
    "required_fix": r55_pfn["required_fix"],
    "acceptance_blocked_until": r55_pfn["acceptance_blocked_until"],
})

r55_dev = json.loads((R55 / "device-mapcount-verdict.json").read_text(encoding="utf-8"))
jwrite(T01 / "device-mapcount-verdict.json", {
    "schema": "xk-20261111-t01-device-mapcount/1",
    "generated_utc": NOW,
    "verdict": "NOT_TESTED_STATIC_AUDIT_ONLY",
    "predicate": r55_dev["predicate"],
    "device_paths": r55_dev["device_paths"],
    "user_facing_device_pte": r55_dev["user_facing_device_pte"],
    "attribute_control": "NOT_RUN",
    "implementation_plan": [
        "extend mapcount::add/sub (or add flagged variants) to receive MappingFlags / PTE attributes",
        "apply the predicate to both the old and the new entry in map/replace/unmap",
        "add a diagnostic page-table case with an explicit device attribute and a same-entry attribute flip",
        "prove a normal RAM user page still goes 0->1->0",
    ],
    "remaining_work": r55_dev["remaining_work"],
})

not_run = "NOT_RUN_ROUND_T01"
reason = "No slice-6 candidate could be built; the build channel is blocked (see preflight.json). No QEMU was launched."
(T01 / "rollback-kernel-evidence.jsonl").write_text(json.dumps({
    "schema": "xk-20261111-t01-rollback-evidence/1", "status": not_run,
    "reason": reason,
    "required": ["installed child VA/PFN from kernel events", "unmap return",
                 "NotMapped for every installed VA", "parent PTE permission/PFN/count"],
}, ensure_ascii=False) + "\n", encoding="utf-8")
for name, schema, required in [
    ("rollback-verdict.json", "rollback", ["non-target fork succeeds", "target ENOMEM",
                                          "installed child PTEs NotMapped", "parent unchanged", "control fork ok"]),
    ("sparse-verdict.json", "sparse", ["original PFN before/after1/after2", "1->0->0 for holes",
                                      "kept pages stay 1", "second unmap does not decrement"]),
    ("shared-cow-verdict.json", "shared-cow", ["shared 2", "after exit 1", "after both exit 0", "COW path"]),
    ("rss-regression.json", "rss", ["VmRSS before/after", "stat24 same session"]),
    ("frame-reuse-verdict.json", "frame-reuse", ["freed frames zero", "reuse hit with count 1"]),
]:
    jwrite(T01 / name, {"schema": "xk-20261111-t01-%s/1" % schema,
                        "generated_utc": NOW, "verdict": not_run,
                        "reason": reason, "required": required})

jwrite(T01 / "mapcount-slice-verdict.json", {
    "schema": "xk-20261111-t01-mapcount-slice-verdict/1",
    "generated_utc": NOW,
    "verdict": "BLOCKED_BUILD_CHANNEL",
    "passed_this_round": ["PFN coverage offline assertions (6/6)", "probe source prepared",
                          "static device/predicate audit carried forward"],
    "not_run": ["PFN coverage with allocator regions and 0->1->0",
                "device attribute exclusion and attribute flip", "rollback with installed-VA query",
                "sparse by original PFN", "shared/COW and RSS regression", "frame reuse"],
    "static_findings": [
        "DTB RAM [0x40000000,0x140000000), max PFN 1310719; 1<<20 table covers only 0..1048575",
        "262144 frames / 1 GiB are silently dropped by the current table",
        "mapcount eligibility is VA-range only; no PTE-attribute predicate",
        "DRM dumb buffers and framebuffer shadow are RAM-backed, not device PTEs",
    ],
    "decision": "MAPCOUNT_SLICE_PASS not claimed; task book 02 may only run offline design",
})

lines(T01 / "attempts.jsonl", [
    {"seq": 1, "type": "PREFLIGHT", "status": "DONE", "note": "build channel blocked; host toolchain missing"},
    {"seq": 2, "type": "OFFLINE_PFN_ASSERTIONS", "status": "DONE", "note": "6/6 arithmetic assertions pass"},
    {"seq": 3, "type": "PROBE_SOURCE", "status": "DONE_NOT_COMPILED", "note": "src/xkroll6_test.c + probe-design.md"},
    {"seq": 4, "type": "BUILD_CANDIDATE", "status": "BLOCKED", "note": "wsl.exe blacklisted; no cargo/rustc"},
    {"seq": 5, "type": "A_LINE_QEMU", "status": "NOT_RUN", "note": "requires slice-6 candidate"},
])

(T01 / "round-report.md").write_text("""# 任务书 01 执行报告 · mapcount 页帧记账闭合

## 结论

**`BLOCKED_BUILD_CHANNEL`。** 本轮没有构建候选、没有启动 QEMU、没有提交 `MAPCOUNT_SLICE_PASS`。按 `docs/20261111/01_mapcount_closure.md` 第 2 节的前置检查，构建通道仍不可用，因此只执行了全部离线可做部分。

## 前置检查

- `wsl.exe` 在 2026-11-11 01:16 的会话被宿主程序黑名单拒绝；按任务书与安全策略，本轮不重试、不换 shell、不绕过。
- Windows PATH 上 `cargo`、`rustc`、`rustup`、`aarch64-linux-gnu-gcc`、`docker` 全部缺失。
- QEMU 可用但未启动；输入候选 `xk-mapcount-slice-5.bin` 哈希已核对。
- 详见 `preflight.json`。

## 本轮实际完成

1. **PFN 覆盖离线断言 6/6 通过**（`pfn-offline-assertions.json`）：验证 PFN 0、262144、1048575 在旧表内；1048576、1310719 被旧表静默排除而新表可表达；1310720 超 RAM 返回 `OUT_OF_RANGE`。再次确认 262144 帧 / 1 GiB 未记账。
2. **`pfn-coverage.json`**：把 R55 的同配置 DTB 结论与本轮断言合档，状态保持 `COVERAGE_GAP_CONFIRMED_STATIC`，没有冒充实测。
3. **`device-mapcount-verdict.json`**：沿用静态审计并补齐实现计划——`add/sub` 接收 PTE 属性、谓词同时作用新旧项、属性翻转对照。状态仍是 `NOT_TESTED_STATIC_AUDIT_ONLY`。
4. **`src/xkroll6_test.c`**：按任务书 5.2/6 写好探针源码，修正三处证据缺陷（按已安装子 VA 查询、按原 PFN 查 1→0→0、区分读错误与合法 0），并加入 shared/COW 模式。**未编译、未运行**，只做了括号配平与占位符检查（`probe-static-check.json`）。
5. **`probe-design.md`**：接口依赖、驱动握手流程、编译方式与接手步骤。

## 未完成（全部标 `NOT_RUN_ROUND_T01`）

RAM 全范围实测、设备属性页实测、回滚已装 VA 复查、稀疏原 PFN、共享/COW、RSS、帧复用；相关 verdict 文件保留占位与 `required` 清单。

## 接手命令（构建通道恢复后）

```
wsl.exe --status
wsl.exe -e bash -lc 'source ~/.cargo/env; rustc --version'
cp -a /home/xitoulaoxi/xk54 /home/xitoulaoxi/xk56
# 修改 mapcount.rs 与记账钩子，编译 xk-mapcount-slice-6.bin
# 复制 src/xkroll6_test.c 到 guest/ 并用 aarch64 工具链编译
# 然后按 probe-design.md 跑两场 QEMU
```

## 边界

未修改主源码树、未覆盖任何候选、未改写历史证据；QEMU 进程数 0。
""", encoding="utf-8")

handoff(T01, {
    "preflight": "BLOCKED_BUILD_CHANNEL",
    "offline_pfn_assertions": "OFFLINE_ASSERTIONS_PASS",
    "probe_source": "SOURCE_PREPARED_NOT_COMPILED",
    "mapcount_slice": "BLOCKED_BUILD_CHANNEL",
}, "wsl.exe on host program blacklist; no cargo/rustc or aarch64 toolchain on Windows",
   "restore the WSL build channel, build slice-6, compile the probe and run the two A-line VM sessions")

# ---------------- T02 ----------------
jwrite(T02 / "verdict.json", {
    "schema": "xk-20261111-t02-verdict/1",
    "generated_utc": NOW,
    "task_book": "docs/20261111/02_pss_and_renderer.md",
    "verdict": "DESIGN_ONLY",
    "reason": "Prerequisite 01 MAPCOUNT_SLICE_PASS is not available; only offline design was allowed.",
    "delivered": ["pss-design.md", "renderer-marker-design.md", "host-side-plan.md"],
    "waiting_on": ["MAPCOUNT_SLICE_PASS", "smaps_rollup implementation",
                   "renderer completion marker", "one engineering smoke"],
    "formal_batch": "NOT_STARTED",
    "pss": "PSS_UNAVAILABLE",
    "renderer": "NO_SAMPLE",
})
lines(T02 / "attempts.jsonl", [
    {"seq": 1, "type": "PREREQUISITE_CHECK", "status": "FAILED", "note": "01 is BLOCKED_BUILD_CHANNEL"},
    {"seq": 2, "type": "OFFLINE_DESIGN", "status": "DONE", "note": "pss / renderer / host-side plans"},
    {"seq": 3, "type": "GUEST_IMPLEMENTATION", "status": "NOT_RUN", "note": "requires slice-6/7 candidate"},
])
(T02 / "round-report.md").write_text("""# 任务书 02 执行报告 · PSS 切片与 renderer 完成标志

## 结论

**`DESIGN_ONLY`。** 任务书 01 未产出 `MAPCOUNT_SLICE_PASS`，构建通道被阻，因此按 `02_pss_and_renderer.md` 第 2 节只做离线设计与宿主侧准备，未实现 `smaps_rollup`、未加串口标志、未做客机冒烟。

## 交付

- `pss-design.md`：赛题 PSS 对象清单、分摊公式、`smaps_rollup` 最小字段、验证矩阵（32/16/32 KiB 共享页对照）、异常处理。
- `renderer-marker-design.md`：标志格式（nonce/pid/starttime/role/frame/loader/guest_ms）、打印点、四项交叉核对、两个负例。
- `host-side-plan.md`：现有可复用组件（R55 门、监督器、摘要）、新增采样器与摘要一致性改造、一键入口、工程冒烟边界。

## 状态

- 赛题 PSS：`PSS_UNAVAILABLE`（阻塞层：01 的 mapcount 未闭合 + 无构建通道）。
- renderer：`NO_SAMPLE`。
- 正式批次：`NOT_STARTED`，有效样本 `0/15`。
- 未用 RSS、整客机 `RAM − MemFree` 或 JS heap 顶替任何指标。

## 下一步

01 闭合后：实现 `smaps_rollup` 并跑共享页对照 → 加 renderer 标志并跑伪造负例 → 1 场工程冒烟（标 `ENGINEERING_SMOKE_ONLY`）→ 再进入 03。
""", encoding="utf-8")
handoff(T02, {"design": "DESIGN_ONLY", "pss": "PSS_UNAVAILABLE", "renderer": "NO_SAMPLE"},
        "01 MAPCOUNT_SLICE_PASS not available; build channel blocked",
        "after 01 closes, implement smaps_rollup and the renderer marker")

# ---------------- T03 ----------------
jwrite(T03 / "baseline-provenance.json", {
    "schema": "xk-20261111-t03-baseline-provenance/1",
    "generated_utc": NOW,
    "source": "docs/finals_local_v42/first_runnable_provenance.md",
    "candidates": [
        {"id": "first-runnable-archive", "commit": "457e70621ec744e338f62e94184ad6f599a42d0b",
         "binary": "kernel-keepalive.bin", "bytes": 8544026,
         "sha256": "7eca45acee9de2dce3cb0945b3bad18088e635a0f1841f127384abd077c2d403",
         "status": "ARCHIVED_ENGINEERING_BASELINE",
         "caveat": "post-hoc rebuild including TCP keep-alive changes; not the earliest confirmed rendering"},
        {"id": "earliest-confirmed-render", "report": "RENDER-20261015T141742Z",
         "sha256": "8253a4cc4d09771c53ca7cd7bac85dc03940026818f97822beb68d237a06c4df",
         "status": "BINARY_NOT_RECOVERED",
         "caveat": "original binary and exact source still need tracing from old WSL build logs"},
    ],
    "verdict": "PARTIAL_BASELINE_PROVENANCE",
    "note": "A usable engineering baseline is archived; the earliest rendering binary is not. No formal before/after comparison was run in this round.",
    "blocking_for": "optimisation before/after scoring in task book 03",
})
jwrite(T03 / "measurement-contract.json", {
    "schema": "xk-20261111-t03-measurement-contract/1",
    "generated_utc": NOW,
    "status": "DRAFT_NOT_ACTIVE",
    "arms": {"before": {"required_valid": 5}, "control": {"required_valid": 5},
             "preload": {"required_valid": 5}},
    "total_required_valid": 15,
    "metrics": {
        "first_frame": "QEMU process creation -> first valid content of the official page",
        "page_load": "navigationStart -> loadEventEnd on the official page",
        "renderer": "serial completion marker (02); NO_SAMPLE until available",
        "pss_peak": "per-round sum of Chromium tree + window-system PSS, then max (02)",
        "whole_guest": "RAM - MemFree <= 1,500,000,000 B, reported separately",
    },
    "environment_record": ["host CPU", "host RAM", "host OS", "QEMU version",
                           "kernel hash", "rootfs/page/script fingerprints", "TCG only"],
    "statistics": "median of >=5 valid samples plus range; all failed attempts retained in the denominator",
    "note": "Contract only. No formal measurement may start before 01 and 02 close.",
})
jwrite(T03 / "verdict.json", {
    "schema": "xk-20261111-t03-verdict/1",
    "generated_utc": NOW,
    "verdict": "NOT_STARTED_FORMAL_MEASUREMENT",
    "reason": "Prerequisites 01 and 02 are not closed; formal sampling, diagnostics, regression and delivery freeze must not start.",
    "valid_samples": "0/15",
    "renderer": "NO_SAMPLE",
    "pss": "PSS_UNAVAILABLE",
    "delivered": ["baseline-provenance.json", "measurement-contract.json (draft)"],
})
lines(T03 / "attempts.jsonl", [
    {"seq": 1, "type": "PREREQUISITE_CHECK", "status": "FAILED", "note": "01 BLOCKED, 02 DESIGN_ONLY"},
    {"seq": 2, "type": "BASELINE_PROVENANCE", "status": "DONE", "note": "archive baseline found; earliest render binary not recovered"},
    {"seq": 3, "type": "MEASUREMENT_CONTRACT", "status": "DRAFT", "note": "not active"},
    {"seq": 4, "type": "FORMAL_BATCH", "status": "NOT_RUN", "note": "blocked by 01/02"},
])
(T03 / "round-report.md").write_text("""# 任务书 03 执行报告 · 正式测量与交付冻结

## 结论

**`NOT_STARTED_FORMAL_MEASUREMENT`。** 01 与 02 的前置条件都未满足，按 `03_measurement_and_delivery.md` 不启动正式三臂采样、不做诊断正例、不做最终组合回归、不冻结交付包。

## 本轮实际完成（仅准备）

1. **`baseline-provenance.json`**：核查 `docs/finals_local_v42/first_runnable_provenance.md`。初赛归档基线 `kernel-keepalive.bin`（SHA-256 `7eca45ac…`）可作为工程对照，但它是事后重建且含 TCP keep-alive 改动；最早的 `RENDER-20261015T141742Z` 渲染二进制尚未找回。裁决 `PARTIAL_BASELINE_PROVENANCE`，不把它当完整赛题基线。
2. **`measurement-contract.json`**：三臂各 ≥5、合计 ≥15 有效样本的草案，含四指标口径、环境信息清单与统计规则，状态 `DRAFT_NOT_ACTIVE`。

## 未启动

正式三臂、四指标中位数与波动范围、优化 before/after、三类故障诊断正例、最终组合 F2/F4/20 次冷启动/清洁复建、交付包冻结、三场景彩排。有效样本仍为 `0/15`。

## 边界

没有预支现场名次 16 分或答辩 10 分，没有用工程冒烟凑样本，没有修改历史证据，没有推送仓库。
""", encoding="utf-8")
handoff(T03, {"baseline": "PARTIAL_BASELINE_PROVENANCE",
              "measurement": "NOT_STARTED_FORMAL_MEASUREMENT",
              "delivery": "NOT_STARTED"},
        "01 and 02 prerequisites not met; build channel blocked",
        "after 01/02 close, run formal three-arm sampling, diagnostics, regression and delivery freeze")

print("written", ROOT)
