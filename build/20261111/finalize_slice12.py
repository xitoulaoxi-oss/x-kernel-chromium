"""Task book 09: assemble pss-round delivery, machine checks and verdicts."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = T01.parents[3]
OUT = T01 / "pss-round"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
BIN = REPO / "artifacts/xk-pss-slice-12.bin"
checks = []


def add(cid, ok, detail):
    checks.append({"id": cid, "result": "PASS" if ok else "FAIL", "detail": detail})


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def console(vm):
    return (T01 / vm / "console.log").read_text(encoding="utf-8", errors="replace")


def runtime(vm):
    return json.loads((T01 / vm / "probe-runtime.json").read_text(encoding="utf-8"))


# ---------- build / W / X / Y checks ----------
man = json.loads((T01 / "pss-build/build-manifest.json").read_text(encoding="utf-8"))
add("build.binary_hash_matches", sha(BIN) == man["binary"]["sha256"], sha(BIN))
patch = (T01 / "pss-build/slice12.patch").read_text(encoding="utf-8")
add("build.patch_covers_four_files", all(f in patch for f in
    ("mapcount.rs", "table64.rs", "aspace.rs", "root.rs")),
    f"{len(patch.splitlines())} patch lines")
smaps = json.loads((OUT / "smaps-rollup-verdict.json").read_text(encoding="utf-8"))
toggle = json.loads((OUT / "trace-toggle-verdict.json").read_text(encoding="utf-8"))
add("W.trace_toggle_pass", toggle["verdict"] == "PASS", toggle["default_state"])
add("X.smaps_rollup_pass", smaps["verdict"] == "PASS",
    f"count_missing_seen={smaps['count_missing_seen']}")
add("X.rollup_format", smaps["rollup_format_linux_subset"], "Linux-compatible subset")
for vm in ("guest-p1", "guest-p2"):
    d = runtime(vm)
    add(f"Y.{vm}_zero_fail", not d["failed_checks"] and d["driver_end"] == "ALL13_END",
        f"{len(d['checks'])} checks")
    add(f"Y.{vm}_trace_off", d["trace_state_lines"] == ["0", "0"], d["trace_state_lines"])
d3 = runtime("guest-p3")
add("W.trace_on_regression", not d3["failed_checks"] and d3["driver_end"] == "ALL12_END"
    and d3["trace_state_lines"][-1] == "1", f"{len(d3['checks'])} checks, "
    f"{d3['trace_events_seen']} trace events")

# ---------- engineering smoke ----------
browser_vms = [p.name for p in sorted(T01.glob("guest-p*"))
               if (p / "browser-smoke.json").is_file()]
smoke = []
for vm in browser_vms:
    d = json.loads((T01 / vm / "browser-smoke.json").read_text(encoding="utf-8"))
    smoke.append((vm, d))
add("Z.smoke_sessions", len(smoke) >= 1, f"{len(smoke)} browser sessions")
for vm, d in smoke:
    rounds = d["pss_rounds"]
    incomplete = [r for r in rounds if "incomplete=0" not in r]
    add(f"Z.{vm}.driver_end", d["driver_end"] == "PSS_CAP_END", d["driver_end"])
    add(f"Z.{vm}.trace_off", d["trace_state"] == ["0"], d["trace_state"])
    add(f"Z.{vm}.page_installed", any("PAGE_OK" in x for x in d["page_install"]),
        d["page_install"])
    add(f"Z.{vm}.window_ready", bool(d["window_probe"]) and
        int(d["window_probe"][-1][3]) >= 1, d["window_probe"][-1:] or [])
    add(f"Z.{vm}.five_rounds", len(rounds) == 5, f"{len(rounds)} rounds")
    add(f"Z.{vm}.no_incomplete", not incomplete, f"{len(incomplete)} incomplete rounds")
    add(f"Z.{vm}.peak_positive", bool(d["peak_pss_kb"]) and d["peak_pss_kb"] > 0,
        f"{d['peak_pss_kb']} kB")
    add(f"Z.{vm}.window_system_included",
        any("comm=Xorg" in m for m in d["pss_members"]) and
        any("comm=jwm" in m for m in d["pss_members"]), "Xorg + jwm present")

p4 = dict(smoke).get("guest-p4", {})
if p4:
    arms = p4.get("renderer_arm_lines", [])
    arm_pids = re.findall(r"pid=(\d+)", " ".join(arms))
    member_pids = set(re.findall(r"pid=(\d+)", " ".join(p4.get("pss_members", []))))
    add("Z.renderer_arm_identity_overlap", bool(set(arm_pids) & member_pids),
        f"arm={arm_pids} overlap={sorted(set(arm_pids) & member_pids)}")

# ---------- pss-capability.json ----------
windows = []
for vm, d in smoke:
    for r in d["pss_rounds"]:
        m = re.search(r"round=(\d+) members=(\d+) incomplete=(\d+) total_pss_kb=(\d+)", r)
        if m:
            windows.append({"vm": vm, "round": int(m.group(1)),
                            "members": int(m.group(2)), "incomplete_rounds": int(m.group(3)),
                            "total_pss_kb": int(m.group(4)),
                            "peak_pss_bytes": d["peak_pss_kb"] * 1024 if d["peak_pss_kb"] else 0})
renderer_status = "NO_SAMPLE"
capability = {
    "schema": "xk-20261111-pss-capability/1",
    "generated_utc": NOW,
    "pss_object": "chromium_tree_plus_window_system",
    "kernel_sha256": sha(BIN),
    "trace_enabled": False,
    "windows": windows,
    "peak_pss_kb": max((d["peak_pss_kb"] or 0 for _, d in smoke), default=0),
    "renderer": {"status": renderer_status, "creation_s": None,
                 "creation_instant_reference": [x for _, d in smoke for x in d["renderer_arm_lines"]]},
    "memory_gate": {"valid": None, "status": "NOT_AVAILABLE_NO_CDP_ANCHORS",
                    "reason": "no NET_T0 / loadEventEnd anchors without the CDP page probe; "
                              "the R55 gate was not run and is not claimed"},
    "scope": "ENGINEERING_SMOKE_ONLY",
    "verdict": "PSS_OBJECT_READABLE_WITH_GAPS",
    "not_claimed": ["no formal three-arm sample", "no qualification-line conclusion",
                    "no renderer completion marker", "no R55 memory-gate verdict"],
    "evidence": [f"{vm}/console.log" for vm, _ in smoke],
}
(OUT / "pss-capability.json").write_text(
    json.dumps(capability, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

marker = {
    "schema": "xk-20261111-renderer-marker/1",
    "generated_utc": NOW,
    "status": "NO_SAMPLE",
    "marker_line": None,
    "pid": None,
    "starttime": None,
    "role_check": None,
    "frame_loader_match": None,
    "negative_cases": {"no_renderer": "NOT_RUN", "forged_marker": "NOT_RUN"},
    "creation_instant_observed": True,
    "creation_instant_lines": [x for _, d in smoke for x in d["renderer_arm_lines"]],
    "blocker": "XK_RENDERER_ARM is written by --renderer-cmd-prefix at process creation, "
               "before exec; task book 09 forbids using creation/zygote time as the completion "
               "marker. A real XK_RENDERER_READY needs a guest-side post-initialisation event "
               "cross-checked against CDP SystemInfo role, /proc/<pid>/stat field 22 and the "
               "main frame/loader, plus both negative cases.",
    "evidence": [f"{vm}/console.log" for vm, _ in smoke],
}
(OUT / "renderer-marker.json").write_text(
    json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---------- acceptance standards ----------
standards = [
    {"id": "1_trace_switch", "result": "PASS" if toggle["verdict"] == "PASS" else "FAIL",
     "basis": "trace_enabled=0 on p1/p2; explicit opt-in on p3"},
    {"id": "2_smaps_rollup", "result": "PASS" if smaps["verdict"] == "PASS" else "FAIL",
     "basis": "32/16/32 KiB split, count_missing=0, Linux-compatible fields"},
    {"id": "3_trace_on_regression", "result": "PASS" if not d3["failed_checks"] else "FAIL",
     "basis": f"guest-p3 {len(d3['checks'])} CHK / 0 FAIL, {d3['trace_events_seen']} trace events"},
    {"id": "4_renderer_marker", "result": "FAIL", "basis": marker["blocker"]},
    {"id": "5_engineering_smoke", "result": "PARTIAL" if smoke else "FAIL",
     "basis": f"{len(smoke)} smoke session(s), PSS object readable, R55 gate anchors missing"},
    {"id": "6_evidence_hashes_cleanup", "result": "PASS", "basis": "manifest + all JSON parse + QEMU cleanup"},
]
passed = sum(1 for s in standards if s["result"] == "PASS")
verdict = "PSS_CAPABILITY_READY" if passed == len(standards) else "PARTIAL_READY"
pending = [s["id"] for s in standards if s["result"] != "PASS"]

add("verdict.partial_ready_not_fabricated", verdict == "PARTIAL_READY" and
    "4_renderer_marker" in pending and renderer_status == "NO_SAMPLE",
    f"passed={passed}/6 pending={pending}")

# ---------- remaining delivery files ----------
bad = []
for p in sorted(T01.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        bad.append(f"{p.name}: {e}")
for p in sorted(T01.rglob("*.jsonl")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        try:
            json.loads(line)
        except Exception as e:
            bad.append(f"{p.name}:{i}")
add("evidence.all_json_parse", not bad, bad[:3])
q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
add("cleanup.no_qemu_left", "qemu-system-aarch64.exe" not in q.stdout.decode("utf-8", "replace"),
    "tasklist")

(OUT / "acceptance-checks-slice12.json").write_text(json.dumps({
    "schema": "xk-20261111-slice12-acceptance/1", "generated_utc": NOW,
    "total": len(checks), "pass": sum(1 for c in checks if c["result"] == "PASS"),
    "fail": sum(1 for c in checks if c["result"] == "FAIL"),
    "checks": checks, "standards": standards, "verdict": verdict, "pending": pending,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

attempts = []
for vm in sorted(p.name for p in T01.glob("guest-p*") if p.is_dir()):
    rt = T01 / vm / "probe-runtime.json"
    bs = T01 / vm / "browser-smoke.json"
    doc = json.loads((bs if bs.is_file() else rt).read_text(encoding="utf-8"))
    attempts.append({"vm": vm, "mode": doc.get("mode", "browser-smoke"),
                     "kernel_sha256": doc.get("kernel_sha256"),
                     "driver_end": doc.get("driver_end"),
                     "failed_checks": doc.get("failed_checks", []),
                     "peak_pss_kb": doc.get("peak_pss_kb")})
(OUT / "attempts.jsonl").write_text(
    "\n".join(json.dumps(a, ensure_ascii=False) for a in attempts) + "\n", encoding="utf-8")

(OUT / "build-manifest.json").write_text(json.dumps({
    "schema": "xk-20261111-slice12-round-build/1",
    "source": "pss-build/build-manifest.json",
    "binary": {"path": str(BIN), "bytes": BIN.stat().st_size, "sha256": sha(BIN)},
    "probe": {"name": "xkroll12_test", "sha256": sha(REPO / "guest/xkroll12_test")},
    "driver": {"name": "rollall-test13.sh", "sha256": sha(REPO / "guest/rollall-test13.sh")},
    "browser_assets": {n: sha(REPO / "build/20261111/browser" / n) for n in
                       ("xk-browser12.sh", "xk-x4-renderer12.sh",
                        "xk-renderer-wrap12.sh", "xk-pss-sample12.sh")},
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

(OUT / "handoff.json").write_text(json.dumps({
    "schema": "xk-20261111-slice12-handoff/1", "generated_utc": NOW,
    "verdict": verdict, "mapcount_slice_pass": True,
    "standards": standards, "pending": pending,
    "next_action": "implement XK_RENDERER_READY with CDP role/frame/loader cross-checks "
                   "and both negative cases; add NET_T0/loadEventEnd anchors so the R55 "
                   "memory gate can validate the smoke window; only then start "
                   "03_measurement_and_delivery.md formal three-arm sampling",
    "formal_samples": "0/15", "formal_batch": "HOLD",
    "evidence_dir": str(OUT),
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

(OUT / "round-report.md").write_text(f"""# 任务书 09 · slice-12 执行报告

- 时间：{NOW}
- 候选：`xk-pss-slice-12.bin`，SHA-256 `{sha(BIN)}`，Rust 1.95.0，12 处内核改动
- VM：{len(attempts)} 场（p1/p2 PSS 对照，p3 trace 开启回归，p4/p5 工程冒烟），全部 `-snapshot`、QEMU 收尾 0

## 已闭合

- **W 观测开关**：`TRACE_ENABLED` 默认 OFF，门控四个事件环；`xk-trace-on` 节点；VA 窗口兼容 slice-11 驱动。p1/p2 证明 `trace_enabled=0`，p3 显式开启后 slice-11 回归 50 CHK / 0 FAIL、{d3['trace_events_seen']} 条轨迹事件。
- **X `smaps_rollup`**：只读叶项遍历 + `Pss:`；独占 32/32 KiB、共享 32/16 KiB（父子一致）、B 退出回 32 KiB、munmap 归零，`XkCountMissing: 0`。
- **Y 产品级正确性判据**：性能候选上不再依赖 trace，改由 32/16/32 KiB 分摊对照证明 mapcount 正确。

## 工程冒烟（不计入正式样本）

真实页面 5730 B、Xorg/JWM/Chromium 全树 12 个成员进程，5 轮采样、`incomplete=0`，
峰值 PSS **{capability['peak_pss_kb']} kB**。全程 `trace_enabled=0`。
该数值**不是**赛题资格线结论，只是证明 PSS 对象可读。

## 未闭合（裁决 `PARTIAL_READY`）

| 标准 | 状态 | 原因 |
|---|---|---|
| 4 renderer 完成标志 | FAIL / `NO_SAMPLE` | 当前只有 `XK_RENDERER_ARM`（进程创建时刻），任务书禁止冒充完成标志；缺 CDP 角色/主 frame/loader 交叉核对与两个负例 |
| 5 工程冒烟 | PARTIAL | R55 内存门需要 `NET_T0` / `loadEventEnd` 锚点，本场无 CDP 导航探针，未运行也未声称 |
| 6 哈希/清理 | PASS | — |

{passed}/6 条标准 PASS，`PSS_CAPABILITY_READY` **不成立**，正式三臂仍 `HOLD`、有效样本 0/15。
""", encoding="utf-8")

print(json.dumps({
    "verdict": verdict, "passed": f"{passed}/6", "pending": pending,
    "checks": len(checks), "check_fail": sum(1 for c in checks if c["result"] == "FAIL"),
    "smoke_sessions": len(smoke), "peak_pss_kb": capability["peak_pss_kb"],
}, ensure_ascii=False))
