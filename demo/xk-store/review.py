"""Acquire releases, scan with ClamAV and sign a reviewed application catalog."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from store import StoreError, acquire, checksum, deb_unpacked_limit, extract, package_limit, package_type, read_json, utc


def emit(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scan(spec, archive, engine, database):
    if archive.stat().st_size > package_limit(spec) or checksum(archive) != spec["sha256"]:
        raise StoreError("待扫描文件与目录哈希不符")
    env = dict(os.environ, LC_ALL="C", TZ="UTC")
    prefix = [engine, "--database=" + str(database.resolve())]
    version = subprocess.check_output(prefix + ["--version"], text=True, timeout=20, env=env).strip()
    try:
        name, revision, stamp = version.split("/", 2)
        database_time = datetime.strptime(stamp.strip(), "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - database_time
        if not revision.isdigit() or not timedelta(hours=-2) <= age <= timedelta(days=7):
            raise ValueError("stale")
    except ValueError as error:
        raise StoreError("病毒库不可用、过期或无法识别") from error
    receipt = {
        "state": "error", "sha256": spec["sha256"], "engine": name,
        "database_revision": revision, "database_time": database_time.isoformat(),
        "checked_at": datetime.now(timezone.utc).isoformat(), "checks": [],
    }
    with tempfile.TemporaryDirectory(prefix="xk-scan-") as work:
        stage = Path(work) / "extracted"
        deb = package_type(spec) == "deb"
        max_file = max(384, package_limit(spec) // (1024 * 1024)) if deb else 128
        max_scan = deb_unpacked_limit(spec) // (1024 * 1024) if deb else 256
        for path in (archive.resolve(), stage):
            if path == stage:
                extract(archive, stage, spec)
            result = subprocess.run(prefix + [
                "--recursive", f"--max-filesize={max_file}M", f"--max-scansize={max_scan}M",
                "--max-recursion=12", "--max-files=" + ("30000" if deb else "2048"), "--alert-exceeds-max=yes",
                "--alert-encrypted=yes", "--infected", "--no-summary", str(path),
            ], text=True, capture_output=True, timeout=600 if deb else 120, env=env)
            receipt["checks"].append({"target": path.name, "exit": result.returncode,
                                      "output": (result.stdout + result.stderr)[-4096:]})
            if result.returncode:
                receipt["state"] = "detected" if result.returncode == 1 else "error"
                return receipt
    receipt["state"] = "clean"
    return receipt


def publish(spec, archive, static, dynamic, deploy, signing_key):
    now = datetime.now(timezone.utc)
    digest = checksum(archive)
    if (digest != spec["sha256"] or digest != static["sha256"] or digest != dynamic["sha256"]
            or static["state"] != "clean" or dynamic["state"] != "passed"
            or not dynamic["network_disabled"] or not dynamic["base_disk_verified"]
            or not timedelta(0) <= now - utc(static["checked_at"]) <= timedelta(days=1)
            or not timedelta(0) <= now - utc(static["database_time"]) <= timedelta(days=7)
            or not timedelta(0) <= now - utc(dynamic["tested_at"]) <= timedelta(days=1)):
        raise StoreError("发布要求同一附件通过查毒和 KVM 试运行，且记录在有效期内")
    if package_type(spec) == "deb" and not dynamic.get("app_window"):
        raise StoreError("发布官网 DEB 包需要离线客机中的应用窗口记录")
    reviewed = dict(spec, review={
        "state": "approved", "scan_engine": static["engine"],
        "database_revision": static["database_revision"],
        "kernel_sha256": dynamic["kernel_sha256"],
        "base_disk_sha256": dynamic.get("base_disk_sha256"),
        "scan_time": static["checked_at"], "test_time": dynamic["tested_at"],
    })
    if deploy.exists():
        raise StoreError("请选择新的发布目录")
    deploy.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".catalog-", dir=deploy.parent) as tmp:
        root = Path(tmp) / "release"
        (root / "packages").mkdir(parents=True)
        asset = root / "packages" / (digest + "." + package_type(spec))
        shutil.copyfile(archive, asset)
        if checksum(asset) != digest:
            raise StoreError("发布归档发生变更")
        emit(root / "catalog.json", {
            "schema": 1, "expires_at": min(now + timedelta(days=6),
                                          utc(static["database_time"]) + timedelta(days=7)).isoformat(),
            "apps": [reviewed],
        })
        subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(signing_key),
                        "-in", str(root / "catalog.json"), "-out", str(root / "catalog.sig")], check=True)
        root.rename(deploy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("fetch", "scan", "publish"):
        cmd = actions.add_parser(name)
        cmd.add_argument("spec", type=Path)
        cmd.add_argument("archive", type=Path)
        if name == "scan":
            cmd.add_argument("receipt", type=Path)
            cmd.add_argument("--engine", default="clamscan")
            cmd.add_argument("--database", type=Path, required=True)
        if name == "publish":
            for arg in ("static", "dynamic", "deploy", "key"):
                cmd.add_argument(arg, type=Path)
    args = parser.parse_args()
    spec = read_json(args.spec)
    if args.action == "fetch":
        with tempfile.TemporaryDirectory(dir=args.archive.parent) as tmp:
            incoming = Path(tmp) / "asset"
            acquire(spec, Path(tmp), incoming)
            incoming.replace(args.archive)
    elif args.action == "scan":
        result = scan(spec, args.archive, args.engine, args.database)
        emit(args.receipt, result)
        print(result["state"])
        return 0 if result["state"] == "clean" else 1
    else:
        publish(spec, args.archive, read_json(args.static), read_json(args.dynamic), args.deploy, args.key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
