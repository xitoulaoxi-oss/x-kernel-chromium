"""Build and launch the preinstalled applications on the Niri demo data disk."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

MOUNT = Path("/mnt/xk-offline-apps")
STORE = Path("/opt/xk-store")


def build(store, image):
    from store import checksum, extract, load_catalog, package_type

    image = image.resolve()
    if image.exists() or image.with_suffix(image.suffix + ".sha256").exists():
        raise ValueError("请为离线应用盘指定新文件名")
    with tempfile.TemporaryDirectory(prefix="xk-offline-apps-") as staging:
        media = Path(staging) / "media"
        media.mkdir()
        shutil.copyfile(__file__, media / "offline_apps.py")
        released = []
        for release in sorted((store / "releases").iterdir()):
            if not release.is_dir() or release.name.startswith("."):
                continue
            app_id = release.name
            app = load_catalog(release, store / "trusted.pem")[app_id]
            archive = release / "packages" / (app["sha256"] + "." + package_type(app))
            target = media / "apps" / app_id / app["version"]
            target.parent.mkdir(parents=True)
            extract(archive, target, app)
            destination = media / "releases" / app_id
            destination.mkdir(parents=True)
            for name in ("catalog.json", "catalog.sig"):
                shutil.copyfile(release / name, destination / name)
            released.append((app_id, app["version"]))
        if not released:
            raise ValueError("找不到可预装的已审核应用")
        for folder, dirs, files in os.walk(media, followlinks=False):
            Path(folder).chmod(0o755)
            for file in files:
                path = Path(folder) / file
                mode = path.lstat().st_mode
                if stat.S_ISREG(mode):
                    path.chmod(0o755 if mode & 0o100 else 0o644)
        used = int(subprocess.check_output(["du", "-sb", str(media)], text=True).split()[0])
        capacity_mib = (used + max(64 * 1024**2, used // 8) + 1024**2 - 1) // 1024**2
        with tempfile.TemporaryDirectory(prefix=".xk-offline-", dir=image.parent) as output:
            candidate = Path(output) / image.name
            subprocess.run(["mke2fs", "-q", "-t", "ext4", "-O", "^orphan_file",
                            "-L", "XK-OFFLINE-APPS", "-d", str(media), str(candidate),
                            f"{capacity_mib}M"], check=True)
            subprocess.run(["e2fsck", "-fn", str(candidate)], check=True)
            manifest = candidate.with_suffix(candidate.suffix + ".sha256")
            manifest.write_text(f"{checksum(candidate)}  {image.name}\n", encoding="utf-8")
            candidate.rename(image)
            manifest.rename(image.with_suffix(image.suffix + ".sha256"))
        for app_id, version in released:
            print(f"{app_id} {version}")


def preinstalled(app_id):
    sys.path.insert(0, str(STORE))
    from catalog_signature import verify_ed25519
    from store import bounded_read, managed_segment, validate_spec

    release = MOUNT / "releases" / managed_segment(app_id)
    catalog = bounded_read(release / "catalog.json", 1024**2)
    signature = bounded_read(release / "catalog.sig", 64)
    if len(signature) != 64:
        raise ValueError("审核目录签名长度无效")
    verify_ed25519(bounded_read(STORE / "trusted.pem", 4096), catalog, signature)
    record = json.loads(catalog)
    entries = [app for app in record["apps"] if app["id"] == app_id]
    if record["schema"] != 1 or len(entries) != 1 or entries[0]["review"]["state"] != "approved":
        raise ValueError("预装应用缺少有效的签名审核记录")
    app = entries[0]
    validate_spec(app)
    version = MOUNT / "apps" / app_id / app["version"]
    entry = (version / app["entry"]).resolve(strict=True)
    entry.relative_to(version)
    if not entry.is_file() or not os.access(entry, os.X_OK):
        raise ValueError("预装应用的 ARM64 入口不可执行")
    return app, entry


def register():
    from official import curated

    directory = Path.home() / ".local/share/applications"
    directory.mkdir(parents=True, exist_ok=True)
    for release in sorted((MOUNT / "releases").iterdir()):
        app, _ = preinstalled(release.name)
        title = " ".join(app["title"].split()).replace("\\", "\\\\")
        icon = curated().get(app["id"], {}).get("icon")
        icon = str(STORE / "icons" / icon) if icon else "application-x-executable"
        launcher = directory / f"xk-offline-{app['id']}.desktop"
        content = ("[Desktop Entry]\nType=Application\n"
                   f"Name={title}（离线预装）\nIcon={icon}\n"
                   f"Exec=/usr/bin/python3 -B {MOUNT}/offline_apps.py launch {app['id']}\n"
                   "Terminal=false\n")
        launcher.write_text(content, encoding="utf-8")
        print(f"XK_OFFLINE_APP {app['id']} {app['version']}")


def launch(app_id):
    app, entry = preinstalled(app_id)
    environment = dict(os.environ)
    libraries = STORE / "runtime" / app["id"]
    if libraries.is_dir():
        previous = environment.get("LD_LIBRARY_PATH")
        environment["LD_LIBRARY_PATH"] = str(libraries) + (":" + previous if previous else "")
    os.chdir(entry.parent)
    os.execve(entry, [str(entry)], environment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    command = sub.add_parser("build")
    command.add_argument("store", type=Path)
    command.add_argument("image", type=Path)
    command = sub.add_parser("launch")
    command.add_argument("app_id")
    sub.add_parser("register")
    args = parser.parse_args()
    if args.action == "build":
        build(args.store, args.image)
    elif os.geteuid() == 0:
        parser.error("请使用普通桌面用户载入离线应用")
    elif args.action == "register":
        sys.path.insert(0, str(STORE))
        register()
    else:
        launch(args.app_id)


if __name__ == "__main__":
    main()
