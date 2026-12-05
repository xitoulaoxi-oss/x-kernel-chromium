"""Pinned, signed publisher rules and search aliases for the offline storefront."""

from datetime import date, datetime, timezone
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from catalog_signature import StoreError, verify_ed25519


KEY_SHA256 = "de41a2d5836d20876709b8100527485ceeee340d45f07eb5118463424250b7a0"
FOLDER = Path(__file__).parent


def read_small(filename, limit):
    with (FOLDER / filename).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise StoreError("官网目录文件超出大小限制")
    return data


def exact_https(parsed, host):
    return bool(host and parsed.scheme == "https" and parsed.netloc in (host, host + ":443")
                and not parsed.query and not parsed.fragment)


def read_signed(stem):
    body = read_small(stem + ".json", 64 * 1024)
    signature = read_small(stem + ".sig", 64)
    key = read_small("official-curated.pub.pem", 4096)
    if sha256(key).hexdigest() != KEY_SHA256 or len(signature) != 64:
        raise StoreError("官网目录公钥或签名无效")
    verify_ed25519(key, body, signature)
    record = json.loads(body)
    today = datetime.now(timezone.utc).date()
    if (record["schema"] != 1 or not date.fromisoformat(record["reviewed_on"]) <= today
            < date.fromisoformat(record["expires_on"])):
        raise StoreError("官网目录版本或有效期无效")
    return record


@lru_cache(maxsize=1)
def curated():
    record = read_signed("official-curated")
    for vendor in record["apps"].values():
        homepage = urlsplit(vendor["homepage"])
        if not exact_https(homepage, vendor["homepage_host"]) or homepage.path != vendor["homepage_path"]:
            raise StoreError("官网目录中的入口与固定域名和路径不符")
    return record["apps"]


def publisher_url(app_id, url):
    vendor = curated().get(app_id)
    if not vendor or vendor["policy"] != "signed_arm64_deb":
        return False
    parsed = urlsplit(url)
    rule = vendor["download_paths"].get(parsed.hostname)
    return bool(rule and exact_https(parsed, parsed.hostname) and re.fullmatch(rule, parsed.path))


def cards(approved, vendors):
    publisher_apps = {
        app_id: approved.get(app_id, {"id": app_id, "title": vendor["title"],
                                     "description": vendor["description"]})
        for app_id, vendor in vendors.items()
    }
    return {**publisher_apps, **approved}


def keywords(app, vendor):
    fields = [app["id"], app["title"], app["description"]]
    if vendor:
        fields.extend([vendor["publisher"], *vendor["aliases"]])
    return " ".join(fields).casefold()
