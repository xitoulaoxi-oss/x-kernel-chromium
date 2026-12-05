"""Read-only discovery in signed ARM64 APT archives."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import build_opener
from urllib.error import HTTPError
from zipfile import BadZipFile, ZipFile

import public_catalog


CACHE = Path.home() / ".cache/xk-store/apt"
KYLIN_KEY = "33104E0C61AEB52790AB3010F49EC40DDCE76770"
OPENKYLIN_KEY = "09FFC10EA273DD29A986B1108B313CEAFF592D96"
RELEASE_LIMIT = 256 * 1024
KEY_LIMIT = 256 * 1024
INDEX_LIMIT = 32 * 1024 * 1024
HASH = re.compile(r"[a-f0-9]{64}")
PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]+")
ALIASES = {"微信": "wechat", "qq": "linuxqq", "蓝信": "cn.lanxin", "金山wps": "wps-office"}


@dataclass(frozen=True)
class Archive:
    name: str
    base: str
    suite: str
    label: str
    components: tuple
    fingerprint: str

    @property
    def url(self):
        return f"{self.base}/dists/{self.suite}/"


ARCHIVES = {
    "kylin": Archive("银河麒麟 V10 SP1", "https://archive.kylinos.cn/kylin/KYLIN-ALL",
                     "10.1-kylin-2503", "KYLIN", ("main", "restricted", "universe", "multiverse"), KYLIN_KEY),
    "kylin-partner": Archive("银河麒麟 V10 SP1 合作源",
                             "https://archive2.kylinos.cn/deb/kylin/production/PART-V10-SP1/custom/partner/V10-SP1",
                             "default", "4-PART-V10-SP1-production-ed816435-e7fd-4c09-97ef-9a4c0c8bccaf",
                             ("all",), KYLIN_KEY),
    "openkylin": Archive("openKylin 2.0 官方源", "https://archive.build.openkylin.top/openkylin",
                         "nile", "openKylin", ("main", "cross", "pty"), OPENKYLIN_KEY),
}


@dataclass(frozen=True)
class AptPackage:
    name: str
    version: str
    architecture: str
    sha256: str
    listing: str
    evidence: str
    website: str = ""
    link_label: str = "签名索引 ↗"


def bounded(stream, limit):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("APT 索引超过大小限制")
    return data


def read_fields(text):
    fields = {}
    field = None
    for line in text.splitlines():
        if line.startswith((" ", "\t")) and field:
            fields[field] += "\n" + line.strip()
        elif ": " in line or line.endswith(":"):
            field, value = line.split(":", 1)
            fields[field] = value.strip()
    return fields


def verify_release(archive, release, key):
    with tempfile.TemporaryDirectory(prefix="xk-apt-") as directory:
        keyring = Path(directory) / "archive.gpg"
        keyring.write_bytes(key)
        result = subprocess.run(
            ["gpgv", "--keyring", str(keyring), "--status-fd", "2", "--output", "-", "-"],
            input=release, capture_output=True, timeout=10,
        )
    status = [line.split()[1:] for line in result.stderr.decode("ascii", "replace").splitlines()
              if line.startswith("[GNUPG:] ")]
    signers = [line[1:] for line in status if len(line) > 1 and line[0] == "VALIDSIG"]
    rejected = {"EXPSIG", "EXPKEYSIG", "REVKEYSIG", "BADSIG", "KEYEXPIRED", "SIGEXPIRED"}
    if (result.returncode or any(line and line[0] in rejected for line in status)
            or not any(archive.fingerprint in (line[0], line[-1]) for line in signers)):
        raise ValueError(f"{archive.name} InRelease 签名无效")
    fields = read_fields(result.stdout.decode("utf-8"))
    if (fields.get("Suite") != archive.suite or fields.get("Label") != archive.label
            or "arm64" not in fields.get("Architectures", "").split()):
        raise ValueError(f"{archive.name} 发行套件或架构不符")
    try:
        date = parsedate_to_datetime(fields.get("Date", ""))
        expires = parsedate_to_datetime(fields["Valid-Until"]) if "Valid-Until" in fields else None
        now = datetime.now(timezone.utc)
        if date > now + timedelta(minutes=10) or (expires is not None and expires <= now):
            raise ValueError("APT 索引日期无效或已过期")
    except (TypeError, OverflowError) as error:
        raise ValueError("APT 索引日期无效") from error
    hashes = {}
    for line in fields.get("SHA256", "").splitlines():
        row = line.split()
        if len(row) == 3 and HASH.fullmatch(row[0]) and row[1].isascii() and row[1].isdecimal():
            hashes[row[2]] = (row[0], int(row[1]))
    return hashes, date.date().isoformat(), fields.get("Acquire-By-Hash") == "yes"


def checked_index(data, digest, size):
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise ValueError("APT ARM64 索引 SHA-256 不匹配")


def fetch(url, limit):
    with build_opener(public_catalog.NoRedirect()).open(url, timeout=20) as response:
        return bounded(response, limit)


def index_path(component):
    return f"{component}/binary-arm64/Packages.gz"


def refresh(cache, source, keyring):
    archive = ARCHIVES[source]
    with keyring.open("rb") as stream:
        key = bounded(stream, KEY_LIMIT)
    release = fetch(archive.url + "InRelease", RELEASE_LIMIT)
    hashes, date, by_hash = verify_release(archive, release, key)
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".xk-apt-", dir=cache) as directory:
        snapshot = Path(directory) / "snapshot.zip"
        with ZipFile(snapshot, "w") as bundle:
            bundle.writestr("InRelease", release)
            bundle.writestr("archive.gpg", key)
            for component in archive.components:
                path = index_path(component)
                digest, size = hashes[path]
                url = archive.url + path
                limit = min(size, INDEX_LIMIT)
                by_hash_url = url.rsplit("/", 1)[0] + "/by-hash/SHA256/" + digest
                try:
                    data = fetch(by_hash_url if by_hash else url, limit)
                except HTTPError as error:
                    if not by_hash or error.code not in (403, 404):
                        raise
                    data = fetch(url, limit)
                checked_index(data, digest, size)
                bundle.writestr(path, data)
        os.replace(snapshot, cache / (source + ".zip"))
    return date


def bundled_file(bundle, path, limit):
    with bundle.open(path) as stream:
        return bounded(stream, limit)


def search_archive(snapshot, archive, query):
    query = query.strip().casefold()
    needle = ALIASES.get(query, query)
    exact_only = needle in ALIASES.values()
    matches = {}
    with ZipFile(snapshot) as bundle:
        release = bundled_file(bundle, "InRelease", RELEASE_LIMIT)
        key = bundled_file(bundle, "archive.gpg", KEY_LIMIT)
        hashes, date, _ = verify_release(archive, release, key)
        for component in archive.components:
            path = index_path(component)
            digest, size = hashes[path]
            compressed = bundled_file(bundle, path, min(size, INDEX_LIMIT))
            checked_index(compressed, digest, size)
            with gzip.GzipFile(fileobj=BytesIO(compressed)) as stream:
                data = bounded(stream, INDEX_LIMIT)
            # Filter on package names and the short description, avoiding dependency matches.
            for block in data.decode("utf-8", "replace").split("\n\n"):
                fields = read_fields(block)
                name = fields.get("Package", "")
                description = fields.get("Description", "").split("\n", 1)[0].casefold()
                architecture = fields.get("Architecture")
                digest = fields.get("SHA256", "")
                version = fields.get("Version", "")
                if (not PACKAGE_NAME.fullmatch(name) or not HASH.fullmatch(digest) or not version
                        or architecture not in ("arm64", "all")
                        or (exact_only and name != needle)
                        or not (needle in name or needle in description)):
                    continue
                current = matches.get(name)
                if current and subprocess.run(
                    ["dpkg", "--compare-versions", version, "gt", current.version], timeout=3,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                ).returncode != 0:
                    continue
                match = AptPackage(name, version, architecture, digest, archive.url + "InRelease",
                                   f"{archive.name} · {architecture} · {version} · 签名索引 {date}")
                matches[name] = match
    if needle in matches:
        return [matches[needle]]
    return sorted(matches.values(), key=lambda item: (not item.name.startswith(needle), len(item.name), item.name))[:5]


def lookup(cache, query):
    found, issues = [], []
    if not query.strip():
        return found, issues
    for source, archive in ARCHIVES.items():
        snapshot = cache / (source + ".zip")
        if not snapshot.is_file():
            continue
        try:
            found.extend(search_archive(snapshot, archive, query))
        except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError, EOFError):
            issues.append(f"{archive.name}索引验证失败。")
    return found, issues


def lookup_public(query):
    if len(query.strip()) < 2:
        return [], ["请输入至少两个字符。"]
    found, issues = lookup(CACHE, query)
    try:
        found = public_catalog.lookup(query) + found
    except (OSError, ValueError, HTTPException):
        cached = public_catalog.lookup_snapshot(query)
        found = cached + found
        if not cached:
            issues.append(public_catalog.UNAVAILABLE)
    if not found and not issues:
        issues.append(public_catalog.NO_RESULTS)
    return found, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    actions = parser.add_subparsers(dest="action", required=True)
    update = actions.add_parser("refresh")
    update.add_argument("source", choices=ARCHIVES)
    update.add_argument("--keyring", type=Path, required=True)
    search = actions.add_parser("search")
    search.add_argument("query")
    args = parser.parse_args()
    if args.action == "refresh":
        print(args.source, refresh(args.cache, args.source, args.keyring))
    else:
        found, issues = lookup(args.cache, args.query[:100])
        for item in found:
            print(item.name, item.version, item.evidence, item.sha256)
        for issue in issues:
            print(issue)


if __name__ == "__main__":
    main()
