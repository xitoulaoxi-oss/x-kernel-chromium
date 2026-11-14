"""Task book 20 stage A: final baseline provenance closure."""
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t05-baseline-keepalive"
M = T / "measure"
PKG = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\D6-001")
CR = M / "clean-rebuild"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def txt(p):
    return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")


prov = json.loads((M / "baseline-provenance-closure.json").read_text(encoding="utf-8"))
smoke_dir = M / "probes/clean-rebuild-smoke-01"
smoke = json.loads((smoke_dir / "sample.json").read_text(encoding="utf-8"))
console = txt(smoke_dir / "console.log")
runtime_id = re.search(r"^build_id = (\S+)", console, re.M)
build_v2 = txt(CR / "build-meta-v2.txt")
v2_hash = re.search(r"([0-9a-f]{64})\s+target/", build_v2)

r24_backup = pathlib.Path("/home/xitoulaoxi/kernel-src-backup-20261016-181041/xkernel_aarch64-qemu.bin")
r24 = {
    "reported_sha256": "8253a4cc4d09771c53ca7cd7bac85dc03940026818f97822beb68d237a06c4df",
    "reported_size": 8539930,
    "reported_build_id": "548801ef4a0f8c1f7323ae65416e378cf87769fb028750ecfc635f711fad9fbe",
    "exact_binary_found": False,
    "search_scope": "all *.bin 7-10 MB under D:/x-kernel-dsh-bridge plus WSL $HOME and /mnt/d",
    "related_sources_found": [
        "/home/xitoulaoxi/build-kernel-20261015-220902.log",
        "/home/xitoulaoxi/build-kernel-20261015-221455.log",
        "/home/xitoulaoxi/kernel-src-backup-20261015-215346",
        "/home/xitoulaoxi/kernel-src-backup-20261015-215425",
        "/home/xitoulaoxi/kernel-src-backup-20261016-181041",
    ],
    "same_size_backup_binary": {
        "path": str(r24_backup),
        "sha256": "6b5679323823a3b431fda93ce81b7f04a1ae2dbdd7a7c658c69070c22bab6893",
        "size": 8539930,
        "gnu_build_id": "0a363ad6967b3c7d65612b2e8c19d638ddade9332b71a49d1d72dc2f7cb26fa3",
        "note": "same size but different hash/build ID; cannot substitute for 8253a4cc",
    },
    "resolution": "exact binary and exact source equivalence for R24 are unobtainable; R24 is retained as an earlier full-render record, not the first-runnable baseline",
}

doc = {
    "schema": "xk-20261112-baseline-final-provenance/1",
    "status": "OFFICIAL_BASELINE_CLOSED",
    "scope": "first-runnable baseline, three common endpoints only",
    "baseline": {
        "binary": str(PKG / "kernel/kernel-keepalive.bin"),
        "sha256": sha(PKG / "kernel/kernel-keepalive.bin"),
        "tag": "first-runnable",
        "commit": prov["source_identity"]["refs"]["refs/tags/first-runnable"],
        "old_serial_build_id": prov["baseline_binary"]["build_id_from_stable_serial"],
    },
    "post_hoc_tag": {
        "original_work_never_tagged": True,
        "reconstructed_by_path": True,
        "tag_commit_time": "2026-10-19T08:54:59+08:00",
    },
    "clean_rebuild": {
        "source": "solution.bundle first-runnable tag",
        "commit": "457e70621ec744e338f62e94184ad6f599a42d0b",
        "build_rc": 0,
        "build_log": str(CR / "build-v2.log"),
        "output_size": (CR / "kernel-first-runnable-clean-v2.bin").stat().st_size,
        "output_sha256": v2_hash.group(1) if v2_hash else sha(CR / "kernel-first-runnable-clean-v2.bin"),
        "elf": str(CR / "kernel-first-runnable-clean.elf") if (CR / "kernel-first-runnable-clean.elf").is_file() else None,
        "gnu_build_id_v2": "00513d7034a1182542a6e6f1a9c0261806e17310a1c9ccc54c7ca8bd390f1d8e",
        "v1_functional_smoke": {
            "binary": str(CR / "kernel-first-runnable-clean.bin"),
            "sha256": sha(CR / "kernel-first-runnable-clean.bin"),
            "runtime_build_id": runtime_id.group(1) if runtime_id else None,
            "metrics": smoke["metrics"],
            "reasons": smoke["invalid_reasons"],
        },
        "bitwise_reproducible": False,
        "reason_not_bitwise": "Rust build embeds path, timestamp and build metadata; Cargo.lock is regenerated",
        "equivalence_basis": [
            "same source tag/commit and build configuration",
            "same Image size as archived keepalive",
            "clean build rc=0",
            "functional smoke completes official page with three comparable endpoints",
            "PSS unavailability and stat22=0 match the archived baseline",
        ],
    },
    "r24_alias_conflict": r24,
    "official_optimization_allowed_endpoints": ["first_frame_s", "page_load_ms", "renderer_create_s"],
    "not_comparable": ["peak_pss_kb"],
    "not_claimed": ["no official score", "no qualification-line or ranking points"],
}

(M / "baseline-provenance-final.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
prov["identity_status"] = "OFFICIAL_BASELINE_CLOSED"
prov["final_verdict_path"] = str(M / "baseline-provenance-final.json")
(M / "baseline-provenance-closure.json").write_text(
    json.dumps(prov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": doc["status"], "commit": doc["clean_rebuild"]["commit"],
                  "build_rc": doc["clean_rebuild"]["build_rc"],
                  "r24_exact_found": r24["exact_binary_found"]}, ensure_ascii=False))
