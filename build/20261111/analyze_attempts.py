"""Classify every formal attempt from its archived console.

The point is to separate "the harness mis-measured" from "the guest did not get
a page", and to show which signature each session ended on.  Nothing here is
inferred: every field is either a printed line or an absence of one.
"""
import json
import pathlib
import re

T03 = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github"
                   r"\experiments\FINALS-RUNS\20261111T0350Z\continue-20261111-t03")


def last(pattern, text, default=None):
    hits = re.findall(pattern, text, re.M)
    return hits[-1] if hits else default


def classify(d):
    text = (d / "console.log").read_text(encoding="utf-8", errors="replace") \
        if (d / "console.log").is_file() else ""
    sample = json.loads((d / "sample.json").read_text(encoding="utf-8")) \
        if (d / "sample.json").is_file() else {}
    w2 = re.findall(r"^W2 t=\d+ procs=\d+ log=\d+ wins=\d+", text, re.M)
    m = sample.get("metrics") or {}
    if not m.get("page_load_ms"):
        hit = last(r"load_event_end_ms=([0-9.]+)", text)
        m = {"page_load_ms": float(hit) if hit else None,
             "peak_pss_kb": int(last(r"PSS_PEAK peak_pss_kb=(\d+)", text, 0) or 0) or None}
    return {
        "dir": d.name,
        "arm": sample.get("arm"),
        "valid": sample.get("valid"),
        "invalid_reasons": sample.get("invalid_reasons"),
        "elapsed_s": None,
        "page_load_ms": m.get("page_load_ms"),
        "peak_pss_kb": m.get("peak_pss_kb"),
        "last_w2": w2[-1] if w2 else None,
        "net_t0": bool(re.search(r"^NET_T0 ", text, re.M)),
        "run_end": "RENDERER_RUN_END" in text,
        "cdp_block": last(r"CDP_BLOCK reason=\S+", text),
        "version_ready": last(r"version_ready_s=(\d+)", text),
        "list_rounds": last(r"list_wait_s=(\d+)", text),
        "network_service_crash": text.count("Network service crashed"),
        "sockopt_rejected": text.count("sockopt rejected"),
        "eafnosupport": text.count("Address family not supported"),
        "chrome_procs": last(r"W2 t=\d+ procs=(\d+)", text),
        "windows": last(r"W2 t=\d+ log=\d+ wins=(\d+)", text),
    }


def signature(row):
    if not row["net_t0"]:
        return "no_driver_start"
    if row["cdp_block"]:
        return row["cdp_block"].replace("CDP_BLOCK reason=", "")
    if not row["run_end"]:
        return "driver_never_finished"
    return "completed"


def main():
    dirs = sorted(p for p in (T03 / "measure/attempts").iterdir() if p.is_dir())
    rows = [classify(d) for d in dirs]
    for r in rows:
        r["signature"] = signature(r)
    out = T03 / "measure/attempt-signatures.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    counts = {}
    for r in rows:
        counts[r["signature"]] = counts.get(r["signature"], 0) + 1
    print(f"{'attempt':34} {'sig':34} {'page_load':>9} {'pss':>7} last W2")
    for r in rows:
        print(f"{r['dir'][:34]:34} {r['signature'][:34]:34} "
              f"{str(r['page_load_ms']):>9} {str(r['peak_pss_kb']):>7} {r['last_w2']}")
    print("\nsignatures:", json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
