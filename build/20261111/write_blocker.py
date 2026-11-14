"""Write the blocker record for task book 11 from the archived attempts."""
import json
import pathlib
import re

T03 = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github"
                   r"\experiments\FINALS-RUNS\20261111T0350Z\continue-20261111-t03")
rows = json.loads((T03 / "measure/attempt-signatures.json").read_text(encoding="utf-8"))
attempts = [json.loads(l) for l in (T03 / "attempts.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
success = [r for r in rows if r["page_load_ms"]]
sigs = {}
for r in rows:
    sigs[r["signature"]] = sigs.get(r["signature"], 0) + 1

# every session that got through the whole driver and reported a real page load
proof = []
for r in rows:
    if r["page_load_ms"]:
        sp = T03 / "measure/attempts" / r["dir"] / "sample.json"
        s = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {
            "metrics": {"renderer_create_s": None}, "pss_rounds": None}
        proof.append({
            "attempt": r["dir"],
            "page_load_ms": r["page_load_ms"],
            "renderer_create_s": s["metrics"]["renderer_create_s"],
            "peak_pss_kb": r["peak_pss_kb"],
            "pss_rounds": s["pss_rounds"],
            "gate": json.loads((T03 / "measure/attempts" / r["dir"] / "memory-gate.json")
                               .read_text(encoding="utf-8"))["valid"]
            if (T03 / "measure/attempts" / r["dir"] / "memory-gate.json").is_file() else None,
            "why_excluded": ("first_frame_s could not be measured: the framebuffer "
                             "analyser had no Pillow and the exception was swallowed"
                             if r["dir"] == "tooling-first-frame-01" else
                             "sample.json was never written: bulk frame deletion was "
                             "blocked by the safe-delete guard after the run finished"),
        })

doc = {
    "schema": "xk-20261111-t03-blocker/1",
    "verdict": "FORMAL_MEASUREMENT_BLOCKED",
    "valid_samples": "0/15",
    "attempts_total": len(attempts),
    "sessions_on_disk": len(rows),
    "signature_histogram": sigs,
    "primary_signature": "completion_not_confirmed: page target exists, main frame stays "
                         "empty, loadEventEnd stays 0",
    "timeline": {
        "last_complete_session": "2026-11-11T14:05Z (22:05 local): page_load 14900.8 ms, "
                                 "renderer_create 92.148 s, peak PSS 449174 kB",
        "first_failure": "2026-11-11T14:20Z (22:20 local)",
        "failure_run": "18 further sessions between 14:20Z and 15:45Z",
    },
    "environment_equal": {
        "kernel_sha256": "8e40daac8abb50cdfc50060ac0a7cf77b97cced3f17b4b4fdb320de88e4afe27",
        "disk_head_sha256_prefix": "1dce948e56c01d93",
        "disk_mtime": "2026-09-27 20:13 (untouched)",
        "page_sha256": "831cf28f3748940b450d1da325aa39a2dcaea2fee15b0532bf4111144d176b38",
        "note": "the 14:05 success and the later failures share kernel, disk, page and "
                "QEMU build; the t10 driver and client pair that succeeded at 14:05 "
                "reproduced the stall at 15:38, so the harness is not the difference",
    },
    "sessions_that_completed": proof,
    "not_claimed": [
        "no median, range or ranking for any of the four metrics",
        "no optimisation quantification against any baseline",
        "no qualification-line figure; the three arms stay HOLD",
        "no claim that the kernel is defective: the cause of the navigation stall is "
        "not isolated, only located to the guest side of the CDP boundary",
    ],
    "next_step": "isolate why the page target never commits after 14:20Z: compare the "
                 "14:05 console with a failing one at the first divergent syscall, and "
                 "test the same page through the http path once the harness fetch names "
                 "are consistent",
}
out = T03 / "measure" / "blocker.json"
out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": doc["verdict"], "signatures": sigs,
                  "attempts": len(attempts), "proof": bool(proof)}, ensure_ascii=False))
