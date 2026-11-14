"""Task book 20: derive 20 cold starts from frozen-baseline raw sessions."""
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T7 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t07-final-regression"
BATCHES = [
    ("t03-gpu", ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03-gpu"),
    ("t04-preload", ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t04-preload"),
]


def txt(p):
    return pathlib.Path(p).read_text(encoding="utf-8", errors="replace") if pathlib.Path(p).is_file() else ""


def scan():
    rows, env = [], []
    for batch, root in BATCHES:
        for d in sorted((root / "measure/sessions").glob("formal-*")):
            sp = d / "sample.json"
            if not sp.is_file():
                continue
            s = json.loads(sp.read_text(encoding="utf-8"))
            if not s.get("valid"):
                continue
            console = txt(d / "console.log")
            q = txt(d / "qemu-cmd.txt")
            gate_p = d / "memory-gate.json"
            gate = json.loads(gate_p.read_text(encoding="utf-8")) if gate_p.is_file() else {"valid": False}
            no_reload = not re.search(r"(?i)\b(?:ctrl\+r|recovery|reload|restart)\b", console)
            one_boot = len(re.findall(r"^RENDERER_RUN_BEGIN", console, re.M)) == 1
            one_client = len(re.findall(r"^CDP_CLIENT_BEGIN", console, re.M)) == 1
            row = {
                "batch": batch, "vm": d.name, "nonce": s["nonce"],
                "boot_ready": txt(d / "boot-ready.txt").strip() == "READY",
                "driver_end": txt(d / "driver-finished.txt").strip() == "RENDERER_RUN_END",
                "snapshot": "-snapshot" in q,
                "qemu_cmd_sha256": hashlib.sha256(q.encode("utf-8", "replace")).hexdigest(),
                "no_reload_restart": no_reload,
                "single_boot": one_boot, "single_client": one_client,
                "gate_valid": bool(gate.get("valid")),
                "qemu_exit_code": s.get("qemu_exit_code"),
                "environment": s.get("environment"),
            }
            row["cold_start_valid"] = all(row[k] for k in
                                          ("boot_ready", "driver_end", "snapshot",
                                           "no_reload_restart", "single_boot",
                                           "single_client", "gate_valid"))
            rows.append(row)
            env.append(s.get("environment") or {})
    return rows, env


rows, env = scan()
valid = [r for r in rows if r["cold_start_valid"]]
unique_nonce = len({r["nonce"] for r in valid})
unique_qemu = len({r["qemu_cmd_sha256"] for r in valid})
fingerprint = {}
for k in ("kernel_sha256", "page_sha256", "cdp_client_sha256", "qemu_version", "accel"):
    fingerprint[k] = sorted({str(e.get(k)) for e in env})
attempts = []
for batch, root in BATCHES:
    p = root / "attempts.jsonl"
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            a = json.loads(line)
            a["batch"] = batch
            attempts.append(a)

doc = {
    "schema": "xk-20261112-cold-start-20/1",
    "verdict": "COLD_START_20_READY" if len(valid) >= 20 and unique_nonce >= 20 and unique_qemu >= 20 else "INSUFFICIENT",
    "valid_cold_starts": len(valid), "target": 20,
    "unique_nonce": unique_nonce, "unique_qemu_cmd": unique_qemu,
    "environment_fingerprint": fingerprint,
    "driver_hash_note": "driver_sha256 differs per session because runner injects HTTP port, nonce and arm tokens into the staged driver",
    "attempts_total": len(attempts),
    "attempts_valid": sum(1 for a in attempts if a.get("status") == "VALID"),
    "attempts_invalid": sum(1 for a in attempts if a.get("status") != "VALID"),
    "sessions": valid,
    "attempts": attempts,
}
M = T7 / "measure"
M.mkdir(parents=True, exist_ok=True)
(M / "cold-start-20.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": doc["verdict"], "valid": len(valid),
                  "unique_nonce": unique_nonce, "unique_qemu": unique_qemu,
                  "attempts": len(attempts)}, ensure_ascii=False))
