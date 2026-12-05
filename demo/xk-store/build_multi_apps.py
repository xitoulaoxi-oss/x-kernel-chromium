"""Build the preinstalled Niri application disk from the verified downloads."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from store import checksum


def build(downloads, registry, image, compat):
    entries = json.loads(registry.read_bytes())
    inventory = json.loads((downloads / "downloads.json").read_bytes())["downloads"]
    records = {row["app"]: row for row in inventory}
    sidecar = image.with_suffix(image.suffix + ".sha256")
    if image.exists() or sidecar.exists():
        raise ValueError("Choose a new application disk filename")
    for key in entries:
        if not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError(f"Invalid application ID {key!r}")
    if any(row.get("x11") and row.get("enabled", True) for row in entries.values()) and compat is None:
        raise ValueError("Pass the verified Debian X11 package directory with --compat")

    with tempfile.TemporaryDirectory(prefix=".xk-full-apps-", dir=image.parent) as stage:
        stage = Path(stage)
        media = stage / "media"
        apps = media / "apps"
        apps.mkdir(parents=True)

        def prepare(item):
            key, entry = item
            record = records[key]
            archive = (downloads / record["file"]).resolve(strict=True)
            archive.relative_to(downloads)
            if archive.stat().st_size != record["size"] or checksum(archive) != record["sha256"]:
                raise ValueError(f"Application package verification failed: {key}")
            if "entry" in entry and entry.get("enabled", True):
                target = apps / key
                target.mkdir()
                subprocess.run(["dpkg-deb", "-x", str(archive), str(target)], check=True)
                program = (target / entry["entry"]).resolve(strict=True)
                program.relative_to(target)
                if not program.is_file():
                    raise ValueError(f"Application entry is missing: {key}")
            print(key, record["version"], flush=True)
            return key, dict(entry, version=record["version"], package_sha256=record["sha256"])

        with ThreadPoolExecutor(max_workers=3) as pool:
            catalog = dict(pool.map(prepare, entries.items()))
        (media / "apps.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
        shutil.copyfile(Path(__file__).with_name("multi_apps.py"), media / "multi_apps.py")
        if compat is not None:
            shutil.copyfile(Path(__file__).with_name("multi_apps_x11.py"), media / "multi_apps_x11.py")
            required = json.loads((compat / "dependencies.json").read_bytes())
            for row in required.values():
                package = compat / Path(row["Filename"]).name
                if checksum(package) != row["SHA256"]:
                    raise ValueError(f"Compatibility package verification failed: {package.name}")
                subprocess.run(["dpkg-deb", "-x", str(package), str(media / "compat")], check=True)
        used = int(subprocess.check_output(["du", "-sb", str(media)], text=True).split()[0])
        capacity_mib = (used + max(64 * 1024**2, used // 4) + 1024**2 - 1) // 1024**2
        version = subprocess.check_output(["mke2fs", "-V"], stderr=subprocess.STDOUT, text=True)
        release = tuple(map(int, re.search(r"mke2fs (\d+)\.(\d+)", version).groups()))
        features = ["-O", "^orphan_file"] if release >= (1, 47) else []
        candidate = stage / image.name
        subprocess.run(
            ["mke2fs", "-q", "-t", "ext4", "-m", "0", *features, "-L", "XK-FULL-APPS",
             "-d", str(media), str(candidate), f"{capacity_mib}M"],
            check=True,
        )
        subprocess.run(["e2fsck", "-fn", str(candidate)], check=True)
        manifest = stage / sidecar.name
        manifest.write_text(f"{checksum(candidate)}  {image.name}\n", encoding="utf-8")
        candidate.chmod(0o444)
        manifest.chmod(0o444)
        os.link(manifest, sidecar)
        try:
            os.link(candidate, image)
        except OSError:
            sidecar.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("--registry", type=Path, default=Path(__file__).with_name("multi-apps.json"))
    parser.add_argument("--compat", type=Path)
    args = parser.parse_args()
    build(args.downloads.resolve(), args.registry, args.image.resolve(), args.compat)
