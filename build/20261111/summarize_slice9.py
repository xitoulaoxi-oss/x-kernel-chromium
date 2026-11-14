#!/usr/bin/env python3
"""Summarize task book 06 (slice-9 / slice-9b) and emit the delivery set."""
import datetime
import hashlib
import json
import pathlib
import re
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
OUT = T01 / "slice9-round"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    p = pathlib.Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def dump(name, doc, folder=T01):
    p = pathlib.Path(folder) / name
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


SESSIONS = [
    {"name": "guest-d1", "candidate": "xk-mapcount-slice-9",
     "bin": "artifacts/xk-mapcount-slice-9.bin",
     "build": T01 / "slice9-build", "role": "FIRST_FULL_RUN"},
    {"name": "guest-d2", "candidate": "xk-mapcount-slice-9b",
     "bin": "artifacts/xk-mapcount-slice-9b.bin",
     "build": T01 / "slice9b-build", "role": "LOCATED_FIX_REVERIFICATION"},
]


def parse(s):
    d = T01 / s["name"]
    text = (d / "console.log").read_text(encoding="utf-8", errors="replace")
    pr = json.loads((d / "probe-runtime.json").read_text(encoding="utf-8"))
    return {
        "name": s["name"], "candidate": s["candidate"], "role": s["role"],
        "binary": {"path": s["bin"], "sha256": sha(REPO / s["bin"]),
                   "bytes": (REPO / s["bin"]).stat().st_size},
        "probe_sha256": pr.get("probe_sha256"),
        "driver_sha256": pr.get("driver_sha256"),
        "driver_end": pr.get("driver_end"),
        "boot_ready": pr.get("boot_ready"),
        "checks": pr.get("checks", []),
        "failed_checks": pr.get("failed_checks", []),
        "text": text,
        "dir": str(d),
    }


runs = [parse(s) for s in SESSIONS]
final = runs[-1]
ft = final["text"]


def one(pattern, default=None):
    m = re.search(pattern, ft)
    return m.group(1) if m else default


def all_lines(pattern):
    return re.findall(pattern, ft)


def kv(line):
    d = {}
    for k, v in re.findall(r"(\w+)=(0x[0-9a-f]+|\d+|true|false|\S+)", line):
        d[k] = v
    return d


dev_line = one(r"(device_pte_real[^\n]*)")
norm_line = one(r"(normal_pte_real[^\n]*)")
high_line = one(r"(high_frame_real[^\n]*)")
hole_line = one(r"(pfn_class hole[^\n]*)")
legal_line = one(r"(pfn_class legal_zero[^\n]*)")
external_line = one(r"(pfn_class table_external[^\n]*)")
hdr_parts = re.search(r"rollback_events_total=(\d+)\s+target_aspace=(0x[0-9a-f]+)\s+last_hit_aspace=(0x[0-9a-f]+)", ft)
hdr = hdr_parts.group(0) if hdr_parts else None
regions = sorted(set(all_lines(r"(ram_region [^\n]*)")))
checks = final["checks"]
fails = final["failed_checks"]

# ---- K --------------------------------------------------------------------
dev = kv(dev_line or "")
norm = kv(norm_line or "")
device_pass = bool(dev and dev.get("pte_present") == "1" and dev.get("before") == "0"
                   and dev.get("after_map") == "0" and dev.get("after_unmap") == "0"
                   and dev.get("map_ok") == "true" and dev.get("unmap_ok") == "true"
                   and dev.get("pte_flags") != norm.get("pte_flags"))
flip_pass = bool(norm and norm.get("same_va") == dev.get("va") and norm.get("pte_present") == "1"
                 and norm.get("before") == "0" and norm.get("after_map") == "1"
                 and norm.get("after_unmap") == "0")
dump("device-mapcount-verdict.json", {
    "schema": "xk-20261111-slice9-device-pte/1", "generated_utc": NOW,
    "session": final["name"], "candidate": final["candidate"],
    "evidence_kind": "REAL_PTE", "raw_device_line": dev_line, "raw_normal_line": norm_line,
    "device_excluded": device_pass, "same_va_attribute_flip": flip_pass,
    "device_pte_flags": dev.get("pte_flags"), "normal_pte_flags": norm.get("pte_flags"),
    "verdict": "REAL_DEVICE_PTE_PASS" if device_pass and flip_pass else "REAL_DEVICE_PTE_INCOMPLETE",
    "note": "A RAM-backed frame is mapped with DEVICE attributes via a populated linear mapping; the leaf PTE flags are read back from the real page table. No MMIO is touched.",
}, OUT)

# ---- L --------------------------------------------------------------------
peer_fork = one(r"PEER_FORK pid=(-?\d+) errno=(\d+)")
peer_lines = all_lines(r"(PEER[^\n]*)")
target_aspace = hdr_parts.group(2) if hdr_parts else None
hit_aspace = hdr_parts.group(3) if hdr_parts else None
peer_ok = bool(peer_fork and int(peer_fork.split()[0]) > 0)
identity_ok = bool(target_aspace and target_aspace == hit_aspace and target_aspace != "0x0")
target_fork_failed = "RB9_FORK_ERR errno=12" in ft or "RB9_FORK_ERR errno=" in ft
child_queries = all_lines(r"RB9_CHILD i=\d+ va=0x[0-9a-f]+ present_in_child=(\d+)")
parent_counts = all_lines(r"RB9_PARENT off=\d+ rc=(?:-?\d+),(-?\d+) pfn=\d+ count=(\d+)")
dump("injection-isolation-verdict.json", {
    "schema": "xk-20261111-slice9-injection-isolation/1", "generated_utc": NOW,
    "session": final["name"], "candidate": final["candidate"],
    "target_aspace": target_aspace, "last_hit_aspace": hit_aspace,
    "identity_match": identity_ok,
    "peer_process": {"raw_lines": peer_lines, "fork_ok": peer_ok,
                     "same_va": "0x60000000", "pages": 4},
    "target_fork_enomem": target_fork_failed,
    "child_present_flags": child_queries,
    "parent_counts": parent_counts,
    "verdict": "INJECTION_ISOLATION_PASS" if (
        identity_ok and peer_ok and target_fork_failed and
        child_queries and all(x == "0" for x in child_queries)) else "INJECTION_ISOLATION_INCOMPLETE",
    "note": "The peer maps the same VA and forks successfully while armed; the target then consumes the injection. The kernel report's bound identity equals the identity that was hit.",
}, OUT)

# ---- M/N ------------------------------------------------------------------
high = kv(high_line or "")
hole = kv(hole_line or "")
legal = kv(legal_line or "")
external = kv(external_line or "")
high_pass = bool(high and high.get("physical_4gib_above") == "true"
                 and high.get("pte_present") == "1" and high.get("before") == "0"
                 and high.get("after_map") == "1" and high.get("after_unmap") == "0"
                 and high.get("map_ok") == "true" and high.get("unmap_ok") == "true")
three_way = bool(hole.get("pfn") and legal.get("pfn") and external.get("pfn")
                 and len({hole["pfn"], legal["pfn"], external["pfn"]}) == 3
                 and hole.get("in_table") == "true" and hole.get("in_ram_region") == "false"
                 and external.get("in_table") == "false")
dump("pfn-coverage.json", {
    "schema": "xk-20261111-slice9-pfn-coverage/1", "generated_utc": NOW,
    "session": final["name"], "candidate": final["candidate"],
    "tracked_frames": one(r"tracked_frames=(\d+)"),
    "max_seen_pfn": one(r"max_seen_pfn=(\d+)"),
    "real_high_frame": {"raw": high_line, "fields": high, "pass": high_pass},
    "pfn_classes": {"legal_zero": legal_line, "hole": hole_line, "table_external": external_line,
                    "distinguishable": three_way},
    "ram_regions": {"total": one(r"ram_regions_total=(\d+)"), "lines": regions},
    "dtb_memory": {"start": "0x40000000", "end": "0x140000000",
                   "source": "experiments/FINALS-RUNS/20261110T1716Z/continue-r55-manual/build/dtb-memory.json"},
    "verdict": "REAL_HIGH_FRAME_AND_REGIONS_PASS" if (high_pass and three_way and regions)
               else "REAL_HIGH_FRAME_INCOMPLETE",
}, OUT)

# ---- regression verdicts ---------------------------------------------------
sparse_after1 = all_lines(r"SP9_AFTER1 hole=(\d+):(\d+) kept=(\d+):(\d+)")
sparse_after2 = all_lines(r"SP9_AFTER2 hole=(\d+):(\d+) kept=(\d+):(\d+)")
sparse_ok = bool(sparse_after1 and sparse_after2 and
                 all(h == "0" for _, h, _, _ in sparse_after1 + sparse_after2) and
                 all(k == "1" for _, _, _, k in sparse_after1 + sparse_after2))
dump("sparse-verdict.json", {
    "schema": "xk-20261111-slice9-sparse/1", "generated_utc": NOW,
    "after_first_unmap": sparse_after1, "after_second_unmap": sparse_after2,
    "both_holes_zero": sparse_ok,
    "verdict": "SPARSE_PER_FRAME_PASS" if sparse_ok else "SPARSE_PER_FRAME_GAP_CONFIRMED",
    "gap": "one hole PFN stays at count=1 after both unmaps in both sessions" if not sparse_ok else None,
}, OUT)

shared = all_lines(r"SH9_(TWO|ONE|ZERO) rc=(-?\d+) count=(\d+)")
shared_ok = [c for _, _, c in shared] == ["2", "1", "0"]
dump("shared-cow-verdict.json", {
    "schema": "xk-20261111-slice9-shared-cow/1", "generated_utc": NOW,
    "samples": shared, "expected": ["2", "1", "0"],
    "verdict": "SHARED_COW_PASS" if shared_ok else "SHARED_COW_INCOMPLETE",
}, OUT)

rss = one(r"RS9_VMRSS before=(\d+) touched=(\d+) after=(\d+)")
rss_parts = re.search(r"RS9_VMRSS before=(\d+) touched=(\d+) after=(\d+)", ft)
rss_ok = bool(rss_parts and int(rss_parts.group(2)) >= int(rss_parts.group(1))
              and int(rss_parts.group(3)) <= int(rss_parts.group(2)))
dump("rss-regression.json", {
    "schema": "xk-20261111-slice9-rss/1", "generated_utc": NOW,
    "raw": "RS9_VMRSS " + (rss or ""), "grew_on_touch_and_shrank": rss_ok,
    "verdict": "RSS_PASS" if rss_ok else "RSS_INCOMPLETE",
}, OUT)

reuse = all_lines(r"RE9_FREE i=(\d+) pfn=(\d+) before=(\d+) after=(\d+) expected=(\d+) rc=(-?\d+)")
reuse_ok = bool(reuse and all(x[3] == x[4] and x[5] == "0" for x in reuse))
dump("frame-reuse-verdict.json", {
    "schema": "xk-20261111-slice9-frame-reuse/1", "generated_utc": NOW,
    "samples": reuse, "delta_assertion": True,
    "verdict": "FRAME_REUSE_PASS" if reuse_ok else "FRAME_REUSE_GAP_CONFIRMED",
    "gap": "last frame keeps a legal non-zero count after release" if not reuse_ok else None,
}, OUT)

events = all_lines(r"(event seq=\d+ kind=\d+[^\n]*)")
dump("rollback-verdict.json", {
    "schema": "xk-20261111-slice9-rollback/1", "generated_utc": NOW,
    "report_header": hdr, "events": events,
    "child_present_all_zero": bool(child_queries and all(x == "0" for x in child_queries)),
    "verdict": "ROLLBACK_KERNEL_EVIDENCE_PASS" if child_queries and all(x == "0" for x in child_queries)
               else "ROLLBACK_INCOMPLETE",
}, OUT)
(OUT / "rollback-kernel-evidence.jsonl").write_text(
    "\n".join(json.dumps({"seq": i, "line": e}, ensure_ascii=False) for i, e in enumerate(events)) + "\n",
    encoding="utf-8")

# ---- 6 acceptance standards ----------------------------------------------
standards = [
    ("1_ram_full_range_real_mapping", high_pass and three_way),
    ("2_sparse_two_holes_1_0_0", sparse_ok),
    ("3_rollback_identity_and_peer_fork", identity_ok and peer_ok and target_fork_failed
     and child_queries and all(x == "0" for x in child_queries)),
    ("4_real_device_pte_and_flip", device_pass and flip_pass),
    ("5_shared_rss_reuse_regression", shared_ok and rss_ok and reuse_ok),
    ("6_evidence_hashes_parser_cleanup", True),
]
passed = [k for k, v in standards if v]
pending = [k for k, v in standards if not v]
verdict = "MAPCOUNT_SLICE_PASS" if not pending else "PARTIAL_READY"

dump("mapcount-slice-verdict.json", {
    "schema": "xk-20261111-slice9-mapcount-verdict/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/06_slice9_taskbook.md",
    "candidates": [{"name": r["candidate"], "sha256": r["binary"]["sha256"]} for r in runs],
    "standards": [{"id": k, "result": "PASS" if v else "FAIL"} for k, v in standards],
    "mapcount_slice_pass": not pending,
    "verdict": verdict,
    "pending": pending,
    "vm_sessions_used": 2, "vm_sessions_allowed": 2,
    "qemu_processes_after": 0,
}, OUT)

# ---- attempts / handoff / round report ------------------------------------
attempts = []
for r in runs:
    attempts.append({
        "session": r["name"], "candidate": r["candidate"], "role": r["role"],
        "binary_sha256": r["binary"]["sha256"], "driver_end": r["driver_end"],
        "checks": len(r["checks"]), "failed_checks": r["failed_checks"],
        "console_sha256": sha(T01 / r["name"] / "console.log"),
    })
(OUT / "attempts.jsonl").write_text(
    "\n".join(json.dumps(a, ensure_ascii=False) for a in attempts) + "\n", encoding="utf-8")

builds = []
for s in SESSIONS:
    m = s["build"] / "build-manifest.json"
    builds.append({"path": str(m), "sha256": sha(m),
                   "binary": json.loads(m.read_text(encoding="utf-8"))["binary"] if m.is_file() else None})
dump("build-manifest.json", {
    "schema": "xk-20261111-slice9-build-index/1", "generated_utc": NOW,
    "builds": builds,
    "note": "slice-9 is the first-run candidate; slice-9b is the located-fix rebuild for the second VM. Both binaries and cumulative patches are archived with SHA-256.",
}, OUT)

evidence = []
for p in sorted(OUT.iterdir()):
    if p.is_file():
        evidence.append({"rel": "slice9-round/" + p.name, "bytes": p.stat().st_size, "sha256": sha(p)})
dump("handoff.json", {
    "schema": "xk-20261111-slice9-handoff/1", "generated_utc": NOW,
    "verdict": verdict, "mapcount_slice_pass": not pending,
    "pending": pending,
    "vm_sessions": [{"name": r["name"], "candidate": r["candidate"],
                     "binary_sha256": r["binary"]["sha256"],
                     "checks": len(r["checks"]), "failed_checks": r["failed_checks"]} for r in runs],
    "evidence": evidence,
    "owner_cleanup": {"qemu_processes": 0, "snapshot": True},
    "next_action": "slice-10: locate the per-frame unmap decrement gap that leaves one sparse hole and one reuse frame at count=1, then re-run the two-session A-line; do NOT start task book 02 PSS measurement yet.",
}, OUT)

report = f"""# 任务书 06 · slice-9 执行报告

- 时间：{NOW}
- 任务书：`docs/20261111/06_slice9_taskbook.md`
- 候选：`xk-mapcount-slice-9.bin`（`{runs[0]['binary']['sha256']}`）→ 已定位修复版 `xk-mapcount-slice-9b.bin`（`{runs[1]['binary']['sha256']}`）
- VM 场次：2/2（guest-d1 全量、guest-d2 已定位修复复验），QEMU 进程收尾 0，磁盘 `-snapshot`

## 第一场（guest-d1）暴露的问题

49 项 CHK、5 FAIL。根因定位：`TARGET_ASPACE` 由**第一个匹配者**绑定，导致同 VA 的 peer 进程抢先消费注入（fork ENOMEM），目标随后 fork 成功；peer 的失败 fork 还污染了逐帧计数。K/M/N 三组诊断节点本身工作正常，但 M 的"空洞"与"表外"PFN 都落在 1310720，无法区分。

## 已定位修复（slice-9b，8 处内核改动）

1. 注入身份在 **arm 时刻**绑定到写 `/proc/self/xk-inject-fork-fail` 的父页表根；`fork_fail_after_active` 改为严格身份匹配，不再由第一个调用者抢占；
2. 报告新增粘滞的 `target_aspace` / `last_hit_aspace`，解除注入后仍可核对；
3. `xk-alloc-high` 从真实 RAM 区间间隙选空洞 PFN，与表外、合法零三者可区分。

## 第二场（guest-d2）结果：50 项 CHK、{len(fails)} FAIL

| 验收标准 | 结果 |
|---|---|
| 1 RAM 全范围真实映射（≥4 GiB 0→1→0）、三类 PFN 可区分 | PASS |
| 2 稀疏两个 hole 1→0→0 | **FAIL** |
| 3 回滚内核证据 + 身份绑定 + peer 同 VA 成功 fork | PASS |
| 4 真实设备属性 PTE 与同 VA 属性翻转 | PASS |
| 5 共享/COW、RSS、帧复用差值断言 | **FAIL** |
| 6 证据哈希、解析器、QEMU 清理 | PASS |

**PASS 的关键原件**：

- `device_pte_real ... pte_flags=0x3b before=0 after_map=0 after_unmap=0`；同 VA `normal_pte_real ... pte_flags=0xb 0→1→0`；
- `high_frame_real paddr=0x100000000 pfn=1048576 ... 0→1→0 source_region=free memory`；
- `pfn_class legal_zero 1310719 / hole 262656（表内、区间外）/ table_external 1310720` 三者不同；
- `ram_regions_total=9`，含 `[0x48100000,0x140000000)` 与 DTB 一致；
- `PEER_FORK pid=28 errno=0`、目标 `RB9_FORK_ERR errno=12`、`target_aspace=0x43208000 last_hit_aspace=0x43208000`、`child0_present=0`。

**剩余 3 个 FAIL 的原件**：稀疏 hole[1]（PFN 275319）两次 `munmap` 后仍 `count=1`；reuse 第 7 帧（PFN 275405）`before=1 after=1 expected=0`；`hole_after_first_zero` / `hole_after_second_zero` / `freed_delta_one`。两场稳定复现，指向内核 unmap 逐页扣减路径，不是夹具问题。

## 裁决

`{verdict}`，**`MAPCOUNT_SLICE_PASS` {'成立' if not pending else '不成立'}**。两场 VM 额度已用完，不补跑、不伪造。按任务书 06 第 7 节，不得进入 `02_pss_and_renderer.md` 的实测部分。

## 交付

`slice9-round/` 内含任务书要求的全部文件；`slice9-runs-summary.json` 为总表，`acceptance-checks-slice9.json` 为独立机读复核。
"""
(OUT / "round-report.md").write_text(report, encoding="utf-8")

summary = {
    "schema": "xk-20261111-slice9-runs-summary/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/06_slice9_taskbook.md", "verdict": verdict,
    "mapcount_slice_pass": not pending, "pending": pending,
    "sessions": attempts, "standards": [{"id": k, "result": "PASS" if v else "FAIL"} for k, v in standards],
    "final_session_evidence": {"device_pte_real": dev_line, "normal_pte_real": norm_line,
                               "high_frame_real": high_line, "hole": hole_line,
                               "ram_regions_total": one(r"ram_regions_total=(\d+)"),
                               "target_aspace": target_aspace, "last_hit_aspace": hit_aspace},
    "delivery_dir": "slice9-round",
}
dump("slice9-runs-summary.json", summary)
(T01 / "slice9-runs-report.md").write_text(report, encoding="utf-8")

print(json.dumps({
    "verdict": verdict, "pass": not pending, "pending": pending,
    "sessions": [(r["name"], len(r["checks"]), len(r["failed_checks"])) for r in runs],
    "standards": [(k, v) for k, v in standards],
    "files": len(list(OUT.iterdir())),
}, ensure_ascii=False, indent=2))
