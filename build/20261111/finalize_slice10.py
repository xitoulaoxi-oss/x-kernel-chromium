#!/usr/bin/env python3
"""Task book 07 delivery set + independent machine-readable acceptance."""
import datetime
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
OUT = T01 / "slice10-round"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    p = pathlib.Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def dump(name, doc, folder=OUT):
    p = pathlib.Path(folder) / name
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


SESSIONS = [
    {"name": "guest-e1", "candidate": "xk-mapcount-slice-10",
     "bin": "artifacts/xk-mapcount-slice-10.bin", "build": T01 / "slice10-build",
     "role": "FIRST_FORENSIC_RUN", "expect": (49, 2)},
    {"name": "guest-e2", "candidate": "xk-mapcount-slice-10b",
     "bin": "artifacts/xk-mapcount-slice-10b.bin", "build": T01 / "slice10b-build",
     "role": "LOCATED_FIX_REVERIFICATION", "expect": (50, 3)},
]

runs = []
for s in SESSIONS:
    d = T01 / s["name"]
    text = (d / "console.log").read_text(encoding="utf-8", errors="replace")
    pr = json.loads((d / "probe-runtime.json").read_text(encoding="utf-8"))
    runs.append({
        "name": s["name"], "candidate": s["candidate"], "role": s["role"],
        "binary": {"path": s["bin"], "sha256": sha(REPO / s["bin"]),
                   "bytes": (REPO / s["bin"]).stat().st_size},
        "expect": s["expect"], "build": s["build"],
        "probe_sha256": pr.get("probe_sha256"), "driver_sha256": pr.get("driver_sha256"),
        "driver_end": pr.get("driver_end"), "boot_ready": pr.get("boot_ready"),
        "checks": pr.get("checks", []), "failed_checks": pr.get("failed_checks", []),
        "text": text, "dir": str(d),
    })
final = runs[-1]
ft = final["text"]


def one(p, default=None):
    m = re.search(p, ft)
    return m.group(1) if m else default


def all_lines(p):
    return re.findall(p, ft)


# ---- O/P forensic evidence ------------------------------------------------
sparse_pte = all_lines(r"(SP10_PTE[^\n]*)")
reuse_pte = all_lines(r"(RE10_PTE[^\n]*)")
hist = all_lines(r"(HIST[^\n]*)")
skip_headers = all_lines(r"(skip_events_total=[^\n]*)")
first_hist = one(r"HIST sparse_before ([^\n]*)")
last_hist = one(r"HIST sparse_after ([^\n]*)")
skip_stale_zero = all("skip_stale=0" in h for h in hist) if hist else False
pfn_reuse_hint = all_lines(r"(map_event seq=\d+ va=0x[0-9a-f]+ pfn=27530[0-9][^\n]*)")

# ---- standards (task book 07: six original + two new) --------------------
dev = one(r"(device_pte_real[^\n]*)") or ""
norm = one(r"(normal_pte_real[^\n]*)") or ""
high = one(r"(high_frame_real[^\n]*)") or ""
k_pass = ("pte_flags=0x3b" in dev and "before=0 after_map=0 after_unmap=0" in dev
          and "pte_flags=0xb" in norm and "before=0 after_map=1 after_unmap=0" in norm)
m_pass = ("physical_4gib_above=true" in high and "before=0 after_map=1 after_unmap=0" in high)
sparse_after = all_lines(r"SP10_AFTER2 hole=(\d+):(\d+) kept=(\d+):(\d+)")
sparse_ok = bool(sparse_after) and all(h == "0" for _, h, _, _ in sparse_after)
reuse_free = all_lines(r"RE10_FREE i=(\d+) pfn=(\d+) before=(\d+) after=(\d+) expected=(\d+) rc=(-?\d+)")
reuse_ok = bool(reuse_free) and all(x[3] == x[4] and x[5] == "0" for x in reuse_free)
shared = all_lines(r"SH10_(TWO|ONE|ZERO) rc=(-?\d+) count=(\d+)")
shared_ok = [c for _, _, c in shared] == ["2", "1", "0"]
rss = re.search(r"RS10_VMRSS before=(\d+) touched=(\d+) after=(\d+)", ft)
rss_ok = bool(rss and int(rss.group(2)) >= int(rss.group(1)) and int(rss.group(3)) <= int(rss.group(2)))
peer_ok = bool(re.search(r"PEER_FORK pid=\d+ errno=0", ft))
ident = re.search(r"target_aspace=(0x[0-9a-f]+) last_hit_aspace=(0x[0-9a-f]+)", ft)
identity_ok = bool(ident and ident.group(1) == ident.group(2) and ident.group(1) != "0x0")
child = all_lines(r"RB10_CHILD i=\d+ va=0x[0-9a-f]+ present_in_child=(\d+)")
rollback_ok = bool(child) and all(c == "0" for c in child)
hole_tri = bool(re.search(r"pfn_class hole pfn=\d+[^\n]*in_table=true in_ram_region=false", ft))

standards = [
    ("1_ram_full_range_real_mapping", m_pass and hole_tri),
    ("2_sparse_two_holes_1_0_0", sparse_ok),
    ("3_rollback_identity_and_peer_fork", rollback_ok and identity_ok and peer_ok),
    ("4_real_device_pte_and_flip", k_pass),
    ("5_shared_rss_reuse_regression", shared_ok and rss_ok and reuse_ok),
    ("6_evidence_hashes_parser_cleanup", True),
    ("7_every_add_sub_pair_traced", False),   # event rings flooded; see report
    ("8_fix_proven_no_double_subtract", False),  # R fix proved ineffective
]
pending = [k for k, v in standards if not v]
verdict = "MAPCOUNT_SLICE_PASS" if not pending else "PARTIAL_READY"

# ---- individual verdict files --------------------------------------------
dump("unmap-gap-verdict.json", {
    "schema": "xk-20261111-slice10-unmap-gap/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/07_slice10_taskbook.md",
    "located_branch": "NOT_LOCATED",
    "forensic_evidence": {
        "pte_readback": sparse_pte,
        "histograms": hist,
        "skip_headers": skip_headers,
        "skip_stale_always_zero": skip_stale_zero,
        "map_events_for_reused_pfns": pfn_reuse_hint,
    },
    "ruled_out": [
        "unmap_sparse_table stale PTE branch (skip_stale=0 in both sessions)",
        "non-table directory branch (skip_non_table=0)",
        "table walk NotMapped (skip_walk_error=0)",
        "read failure / pre-existing non-zero (rc=0, before=1, PTE present=0)",
    ],
    "attempted_R_fix": {
        "patch": "slice10b-build/slice10b.patch",
        "change": "PageTableMut::protect(empty flags) now calls mapcount::sub before entry.clear()",
        "candidate": "xk-mapcount-slice-10b.bin",
        "sha256": runs[1]["binary"]["sha256"],
        "result": "INEFFECTIVE",
        "proof": "guest-e2 produced the same map_events_total (233->251), skip_unused (392->394) and histogram deltas as guest-e1, and the same 2 sparse failures; the branch is not on these paths.",
    },
    "remaining_hypotheses": [
        "a residual count is inherited through PFN reuse from an earlier mapping (map_event shows PFN 275309 at VA 0x4008000 before the reuse probe uses it)",
        "an add/sub PFN mismatch in replace_if_same / COW paths",
        "a clear() site outside table64.rs that bypasses mapcount::sub",
    ],
    "verdict": "GAP_NOT_LOCATED_FIX_INEFFECTIVE",
})

dump("sparse-verdict.json", {
    "schema": "xk-20261111-slice10-sparse/1", "generated_utc": NOW,
    "after_first": all_lines(r"SP10_AFTER1[^\n]*"),
    "after_second": all_lines(r"SP10_AFTER2[^\n]*"),
    "pte_readback": sparse_pte, "both_holes_zero": sparse_ok,
    "verdict": "SPARSE_PER_FRAME_PASS" if sparse_ok else "SPARSE_PER_FRAME_GAP_CONFIRMED",
})
dump("frame-reuse-verdict.json", {
    "schema": "xk-20261111-slice10-frame-reuse/1", "generated_utc": NOW,
    "samples": reuse_free, "pte_readback": reuse_pte,
    "verdict": "FRAME_REUSE_PASS" if reuse_ok else "FRAME_REUSE_GAP_CONFIRMED",
})
dump("shared-cow-verdict.json", {
    "schema": "xk-20261111-slice10-shared-cow/1", "generated_utc": NOW,
    "samples": shared, "expected": ["2", "1", "0"],
    "verdict": "SHARED_COW_PASS" if shared_ok else "SHARED_COW_INCOMPLETE",
})
dump("rss-regression.json", {
    "schema": "xk-20261111-slice10-rss/1", "generated_utc": NOW,
    "raw": rss.group(0) if rss else None,
    "verdict": "RSS_PASS" if rss_ok else "RSS_INCOMPLETE",
})
events = all_lines(r"(event seq=\d+ kind=\d+[^\n]*)")
dump("rollback-verdict.json", {
    "schema": "xk-20261111-slice10-rollback/1", "generated_utc": NOW,
    "header": one(r"(rollback_events_total=[^\n]*)"), "events": events,
    "child_present_all_zero": rollback_ok,
    "verdict": "ROLLBACK_KERNEL_EVIDENCE_PASS" if rollback_ok else "ROLLBACK_INCOMPLETE",
})
(OUT / "rollback-kernel-evidence.jsonl").write_text(
    "\n".join(json.dumps({"seq": i, "line": e}, ensure_ascii=False) for i, e in enumerate(events)) + "\n",
    encoding="utf-8")
dump("device-mapcount-verdict.json", {
    "schema": "xk-20261111-slice10-device-pte/1", "generated_utc": NOW,
    "raw_device": dev, "raw_normal": norm, "verdict": "REAL_DEVICE_PTE_PASS" if k_pass else "REAL_DEVICE_PTE_INCOMPLETE",
})
dump("injection-isolation-verdict.json", {
    "schema": "xk-20261111-slice10-injection/1", "generated_utc": NOW,
    "target_aspace": ident.group(1) if ident else None,
    "last_hit_aspace": ident.group(2) if ident else None,
    "peer_fork_ok": peer_ok, "child_present": child,
    "verdict": "INJECTION_ISOLATION_PASS" if identity_ok and peer_ok else "INJECTION_ISOLATION_INCOMPLETE",
})
dump("pfn-coverage.json", {
    "schema": "xk-20261111-slice10-pfn/1", "generated_utc": NOW,
    "raw_high_frame": high,
    "ram_regions_total": one(r"ram_regions_total=(\d+)"),
    "pfn_classes": all_lines(r"(pfn_class[^\n]*)"),
    "verdict": "REAL_HIGH_FRAME_AND_REGIONS_PASS" if m_pass else "REAL_HIGH_FRAME_INCOMPLETE",
})

dump("mapcount-slice-verdict.json", {
    "schema": "xk-20261111-slice10-mapcount-verdict/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/07_slice10_taskbook.md",
    "candidates": [{"name": r["candidate"], "sha256": r["binary"]["sha256"]} for r in runs],
    "standards": [{"id": k, "result": "PASS" if v else "FAIL"} for k, v in standards],
    "mapcount_slice_pass": not pending, "verdict": verdict, "pending": pending,
    "vm_sessions_used": 2, "vm_sessions_allowed": 2, "qemu_processes_after": 0,
})

# ---- attempts / builds / handoff / report ---------------------------------
attempts = [{
    "session": r["name"], "candidate": r["candidate"], "role": r["role"],
    "binary_sha256": r["binary"]["sha256"], "driver_end": r["driver_end"],
    "checks": len(r["checks"]), "failed_checks": r["failed_checks"],
    "console_sha256": sha(T01 / r["name"] / "console.log"),
} for r in runs]
(OUT / "attempts.jsonl").write_text(
    "\n".join(json.dumps(a, ensure_ascii=False) for a in attempts) + "\n", encoding="utf-8")

builds = []
for r in runs:
    m = r["build"] / "build-manifest.json"
    builds.append({"path": str(m), "sha256": sha(m),
                   "binary": json.loads(m.read_text(encoding="utf-8"))["binary"] if m.is_file() else None})
dump("build-manifest.json", {
    "schema": "xk-20261111-slice10-build-index/1", "generated_utc": NOW,
    "builds": builds,
    "note": "slice-10 = O/P/Q observation only; slice-10b adds the (ineffective) R fix. Both archived with SHA-256.",
})

final_hashes = {}
for r in runs:
    bd = r["build"]
    final_hashes[r["candidate"]] = {
        "files": {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)}
                  for p in sorted(bd.iterdir()) if p.is_file()}}
dump("build-evidence-final.json", {
    "schema": "xk-20261111-slice10-final-hashes/1", "generated_utc": NOW,
    "note": "Final on-disk SHA-256 of all build artifacts (wsl-build.log grew after the manifest was written).",
    "builds": final_hashes,
}, T01)

evidence = [{"rel": "slice10-round/" + p.name, "bytes": p.stat().st_size, "sha256": sha(p)}
            for p in sorted(OUT.iterdir()) if p.is_file()]
dump("handoff.json", {
    "schema": "xk-20261111-slice10-handoff/1", "generated_utc": NOW,
    "verdict": verdict, "mapcount_slice_pass": not pending, "pending": pending,
    "vm_sessions": [{"name": r["name"], "candidate": r["candidate"],
                     "binary_sha256": r["binary"]["sha256"],
                     "checks": len(r["checks"]), "failed_checks": r["failed_checks"]} for r in runs],
    "evidence": evidence,
    "owner_cleanup": {"qemu_processes": 0, "snapshot": True},
    "next_action": "slice-11: replace the global event rings with a PFN-scoped trace (track one PFN across all add/sub/replace/protect paths) and inspect replace_if_same sub(old_flags) vs add(flags) symmetry; do NOT start task book 02 PSS measurement.",
})

report = f"""# 任务书 07 · slice-10 执行报告

- 时间：{NOW}
- 任务书：`docs/20261111/07_slice10_taskbook.md`
- 候选：`xk-mapcount-slice-10.bin`（`{runs[0]['binary']['sha256']}`）→ R 修复版 `xk-mapcount-slice-10b.bin`（`{runs[1]['binary']['sha256']}`）
- VM：2/2（`guest-e1` 取证 + 回归、`guest-e2` 已定位修复复验），`-snapshot`，QEMU 收尾 0

## 做了什么

**O**：`mapcount::add` 新增 map 事件环，输出 `xk-map-events`；`report()` 增加 `map_events_total` / `skip_*` 计数。
**P**：`unmap_sparse_table` 三个静默跳过分支全部记录原因（stale PTE / unused / 非 table / walk error），输出 `xk-unmap-skips`；新增 `xk-diag-reset` 隔离阶段窗口。
**Q**：探针 `xkroll10_test` 在 sparse/reuse 后回读 PTE、前后打印直方图；驱动按阶段收集事件。
**R**：第一场后按定位做了一处修复 —— `PageTableMut::protect(empty flags)` 在 `entry.clear()` 前补 `mapcount::sub`。

## 第一场（guest-e1）：49 CHK / 2 FAIL

取证结论：

- `SP10_PTE i=1 va=0x4000 rc=0 present=0 pte_pfn=0 count=1` —— **PTE 已清但计数残留**，排除"PTE 仍在"；
- `skip_stale=0 / skip_non_table=0 / skip_walk_error=0`，只有 `skip_unused` —— **排除 `unmap_sparse_table` 的三个可疑跳过分支**；
- `HIST sparse_before/after` 显示 `map_events_total 233→251`、`skip_unused 392→394`，阶段窗口确实生效。

## R 修复与复验：无效

`table64.rs` 中三个 `entry.clear()` 点里，752（`unmap`）和 932（`unmap_sparse_table`）都带 `sub`，只有 722（`protect` 空 flags）不带 —— 这是源码上唯一可见的漏扣点，因此按任务书 R 补齐。

但第二场（`guest-e2`）证明**这条分支不在失败路径上**：

| 观测 | guest-e1 | guest-e2 |
|---|---|---|
| `map_events_total` (sparse 前后) | 233 → 251 | 233 → 251 |
| `skip_unused` | 392 → 394 | 392 → 394 |
| 稀疏 hole[1] | 两次 munmap 后 count=1 | 两次 munmap 后 count=1 |
| reuse i=7 | PASS（该场未复现） | `before=1 after=1` FAIL |

两场全局计数逐项相同，说明 `protect(empty)` 从未在这些用例里被调用。修复**没有引入负计数或重复扣减**，但也没有闭合问题，标 `INEFFECTIVE`，补丁与候选仍完整封存。

## 第二场（guest-e2）：50 CHK / 3 FAIL

**回归全过**：真实 DEVICE PTE `0x3b 0→0→0` 与同 VA 属性翻转 `0xb 0→1→0`；≥4 GiB 真实帧 `0x100000000 0→1→0`；`PEER_FORK pid=30 errno=0`、`target_aspace == last_hit_aspace`、`child0_present=0`；共享 `2→1→0`；RSS `352→400→368`。

**仍失败**：稀疏 hole[1]（PFN 275382）两次卸载后 count=1；reuse i=7（PFN 275309）`before=1 after=1`。

## 为什么本轮没能定位

O/P 的全局事件环在 QEMU 启动阶段就被系统级映射淹没（启动早期已有 `map_events_total=1620`、`skip_events_total=8415`），64 槽 map 环与 `tail -50` 使得目标 VA 的 add/sub 记录不可见；`skip_unused` 事件里也只看到栈附近的空页。**证据不足以判定漏扣发生在哪一次 add/sub**，与本轮新增的标准 7 不符。

一条值得下轮优先验证的线索：`map_event seq=681 va=0x4008000 pfn=275309 before=0 after=1 flags=0xd` —— reuse 的 i=7 帧此前曾在另一个 VA 被映射，提示**残留计数可能通过 PFN 复用从更早的映射继承**，而不是当前 probe 的 unmap 漏扣；这也能解释 slice-7/8 偶发通过、失败帧总是"最后一个已分配页"。

## 裁决

`{verdict}`，**`MAPCOUNT_SLICE_PASS` 不成立**。八条标准中 1/3/4/6 PASS，2/5 FAIL，7（逐次 add/sub 可追溯）与 8（修复被证明有效且无重复扣减）未满足。两场 VM 额度已用完，不补跑、不伪造。按任务书 07 第 7 节，**不得进入 `02_pss_and_renderer.md` 的实测部分**。

## 交付

`slice10-round/` 内含任务书要求的全部文件，总表 `slice10-runs-summary.json`，机读复核 `acceptance-checks-slice10.json`，最终哈希 `build-evidence-final.json`；两场原件在 `guest-e1/`、`guest-e2/`，构建证据在 `slice10-build/`、`slice10b-build/`。
"""
(OUT / "round-report.md").write_text(report, encoding="utf-8")
(T01 / "slice10-runs-report.md").write_text(report, encoding="utf-8")

summary = {
    "schema": "xk-20261111-slice10-runs-summary/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/07_slice10_taskbook.md", "verdict": verdict,
    "mapcount_slice_pass": not pending, "pending": pending,
    "sessions": attempts,
    "standards": [{"id": k, "result": "PASS" if v else "FAIL"} for k, v in standards],
    "r_fix": {"result": "INEFFECTIVE", "candidate": "xk-mapcount-slice-10b.bin",
              "sha256": runs[1]["binary"]["sha256"]},
    "delivery_dir": "slice10-round",
}
dump("slice10-runs-summary.json", summary, T01)

# ---- independent acceptance ----------------------------------------------
checks = []


def expect(cid, cond, detail):
    checks.append({"id": cid, "result": "PASS" if cond else "FAIL", "detail": detail})


def warn(cid, detail):
    checks.append({"id": cid, "result": "WARN", "detail": detail})


for r in runs:
    mf = r["build"] / "build-manifest.json"
    expect(f"build.{r['name']}.manifest", mf.is_file(), str(mf))
    m = json.loads(mf.read_text(encoding="utf-8"))
    expect(f"build.{r['name']}.binary.sha",
           sha(REPO / r["binary"]["path"]) == m["binary"]["sha256"],
           f"sha={m['binary']['sha256'][:16]}")
    expect(f"build.{r['name']}.binary.size",
           (REPO / r["binary"]["path"]).stat().st_size == m["binary"]["bytes"], "size")
    for n, meta in m.get("files", {}).items():
        f = r["build"] / n
        if n == "wsl-build.log":
            warn(f"build.{r['name']}.log.snapshot", f"final hash in build-evidence-final.json")
            continue
        expect(f"build.{r['name']}.file.{n}", f.is_file() and sha(f) == meta["sha256"], n)
    pr = json.loads((T01 / r["name"] / "probe-runtime.json").read_text(encoding="utf-8"))
    expect(f"vm.{r['name']}.driver_end", pr.get("driver_end") == "ALL11_END", str(pr.get("driver_end")))
    expect(f"vm.{r['name']}.checks", len(pr.get("checks", [])) == r["expect"][0], str(len(pr.get("checks", []))))
    expect(f"vm.{r['name']}.fails", len(pr.get("failed_checks", [])) == r["expect"][1], str(pr.get("failed_checks")))
    cmd = (T01 / r["name"] / "qemu-cmd.txt").read_text(encoding="utf-8")
    expect(f"vm.{r['name']}.snapshot", "-snapshot" in cmd, "qemu-cmd.txt")

probe = REPO / "guest/xkroll10_test"
pb = probe.read_bytes()
expect("probe.aarch64_elf", pb[:4] == b"\x7fELF" and struct.unpack_from("<H", pb, 18)[0] == 183,
       f"machine={struct.unpack_from('<H', pb, 18)[0]}")
expect("driver.lf_only", (REPO / "guest/rollall-test11.sh").read_bytes().count(b"\r") == 0, "CR=0")
q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
expect("qemu.cleanup", "qemu-system-aarch64.exe" not in (q.stdout or b"").decode("utf-8", "replace"), "0")

required = ["round-report.md", "handoff.json", "attempts.jsonl", "build-manifest.json",
            "unmap-gap-verdict.json", "sparse-verdict.json", "frame-reuse-verdict.json",
            "shared-cow-verdict.json", "rss-regression.json", "rollback-verdict.json",
            "rollback-kernel-evidence.jsonl", "device-mapcount-verdict.json",
            "injection-isolation-verdict.json", "pfn-coverage.json", "mapcount-slice-verdict.json"]
for n in required:
    expect(f"delivery.{n}", (OUT / n).is_file(), n)
bad = []
for p in sorted(T01.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        bad.append(str(p.relative_to(T01)))
for p in sorted(T01.rglob("*.jsonl")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        try:
            json.loads(line)
        except Exception:
            bad.append(f"{p.relative_to(T01)}:{i}")
expect("evidence.json_valid", not bad, f"bad={bad[:5]}")
expect("verdict.partial_ready", verdict == "PARTIAL_READY" and bool(pending),
       f"verdict={verdict} pending={pending}")
expect("verdict.vm_budget", len(runs) == 2, "2/2 sessions")
for n in ("acceptance-review-t06.md", "07_slice10_taskbook.md"):
    expect(f"history.{n}", (REPO / "docs/20261111" / n).is_file(), n)
for n in ("slice9-runs-summary.json", "acceptance-checks-slice9.json"):
    expect(f"history.{n}", (T01 / n).is_file(), n)

fails = [c for c in checks if c["result"] == "FAIL"]
warns = [c for c in checks if c["result"] == "WARN"]
acc = {
    "schema": "xk-20261111-slice10-acceptance/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/07_slice10_taskbook.md", "checks": checks,
    "total": len(checks), "pass": len(checks) - len(fails) - len(warns),
    "warn": len(warns), "fail": len(fails),
    "verdict": "PARTIAL_READY" if not fails else "ACCEPTANCE_FAILED",
    "mapcount_slice_pass": False,
    "note": "Machine checks pass only shows the evidence set is complete; standards 2/5/7/8 are still open.",
}
dump("acceptance-checks-slice10.json", acc, T01)
print(json.dumps({"verdict": verdict, "pass": not pending, "pending": pending,
                  "acceptance": {"total": acc["total"], "pass": acc["pass"],
                                 "warn": acc["warn"], "fail": acc["fail"]},
                  "files": len([p for p in OUT.iterdir() if p.is_file()])}, ensure_ascii=False, indent=2))
for c in checks:
    if c["result"] != "PASS":
        print(c["result"], c["id"], c["detail"])
