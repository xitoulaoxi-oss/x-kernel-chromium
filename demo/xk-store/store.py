"""Verified, per-user ARM64 application installer and loopback storefront."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import hmac
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import posixpath
import re
import secrets
import shutil
import socket
import stat
import struct
import subprocess
import tarfile
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
import zipfile

from catalog_signature import StoreError, verify_ed25519
from official import cards, curated, keywords, publisher_url
from apt_catalog import ARCHIVES, lookup_public
from repository_catalog import lookup as lookup_repositories
import public_catalog

LIMIT = 128 * 1024 * 1024
CATALOG_LIMIT = 1024 * 1024
OFFER_LIMIT = 2 * CATALOG_LIMIT
DEB_LIMIT = 350 * 1024 * 1024
DEB_UNPACKED = 1536 * 1024 * 1024
LARGE_DEB_LIMITS = {"dingtalk": 400 * 1024 * 1024, "wps-office": 800 * 1024 * 1024}
LARGE_DEB_UNPACKED = {"wps-office": 3600 * 1024 * 1024}
HOSTS = {
    "github.com", "release-assets.githubusercontent.com",
    "objects.githubusercontent.com", "gitee.com", "foruda.gitee.com", "giteeusercontent.com",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def checksum(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def path_parts(value):
    parts = value.split("/")
    if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}", p) for p in parts):
        raise StoreError("安装包包含非法路径")
    return tuple(parts)


def validate_source(url, initial=False):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username
            or parsed.password or parsed.port not in (None, 443)):
        raise StoreError("下载地址不属于允许的 HTTPS 发行渠道")
    if initial:
        github = parsed.hostname == "github.com" and re.fullmatch(
            r"/[^/]+/[^/]+/releases/download/[^/]+/[^/]+", parsed.path)
        gitee = parsed.hostname == "gitee.com" and re.fullmatch(
            r"/[^/]+/[^/]+/(?:attach_files/\d+/download(?:/[^/]+)?|releases/download/[^/]+/[^/]+)",
            parsed.path)
        if not (github or gitee):
            raise StoreError("请选择 GitHub 或 Gitee 的固定 Release 附件地址")


def package_type(spec):
    return spec.get("format", "zip")


def package_limit(spec):
    return LARGE_DEB_LIMITS.get(spec["id"], DEB_LIMIT) if package_type(spec) == "deb" else LIMIT


def deb_unpacked_limit(spec):
    return LARGE_DEB_UNPACKED.get(spec["id"], DEB_UNPACKED)


def validate_download(spec, url, initial=False):
    if package_type(spec) == "deb":
        if spec.get("source") == "kylin-partner":
            base = ARCHIVES["kylin-partner"].base
            filename = f"linuxqq_{spec['version']}_arm64.deb"
            if spec["id"] != "qq" or url != f"{base}/pool/main/deb/linuxqq/{filename}":
                raise StoreError("安装包地址不在银河麒麟合作源规则内")
            return
        if not publisher_url(spec["id"], url):
            raise StoreError("安装包地址不在此应用的官网白名单内")
    else:
        validate_source(url, initial)


class AssetRedirect(HTTPRedirectHandler):
    def __init__(self, spec):
        self.spec = spec

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_download(self.spec, newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_spec(spec):
    for key in ("id", "version"):
        managed_segment(spec[key])
    if not re.fullmatch(r"[0-9a-f]{64}", spec["sha256"]):
        raise StoreError("目录缺少有效的 SHA-256")
    if spec["architecture"] != "aarch64":
        raise StoreError("此商店只接受 ARM64 软件包")
    path_parts(spec["entry"])
    kind = package_type(spec)
    if kind == "deb":
        official = curated().get(spec["id"])
        if (not official or official["policy"] != "signed_arm64_deb"
                or spec.get("package") != official["package"] or not spec.get("sources")):
            raise StoreError("DEB 包必须对应官网目录中的应用、包名和下载地址")
    elif kind != "zip":
        raise StoreError("不支持的软件包格式")
    elif spec["id"] in curated():
        raise StoreError("官网应用 ID 保留给对应厂商的 DEB 包")
    for url in spec.get("sources", []):
        validate_download(spec, url, initial=True)


def bounded_copy(source, output, limit):
    remaining = limit
    while chunk := source.read(min(1024 * 1024, remaining + 1)):
        remaining -= len(chunk)
        if remaining < 0:
            raise StoreError("软件包超出大小限制")
        output.write(chunk)


def acquire(spec, cache, destination):
    validate_spec(spec)
    cached = cache / (spec["sha256"] + "." + package_type(spec))
    limit = package_limit(spec)
    if cached.is_file():
        with cached.open("rb") as source, destination.open("wb") as target:
            bounded_copy(source, target, limit)
        if checksum(destination) == spec["sha256"]:
            return
        raise StoreError("缓存软件包哈希不符")
    if not spec.get("sources"):
        raise StoreError("找不到已审核的软件包")
    opener = build_opener(AssetRedirect(spec))
    for url in spec["sources"]:
        try:
            with opener.open(url, timeout=20) as source, destination.open("wb") as target:
                bounded_copy(source, target, limit)
            if checksum(destination) == spec["sha256"]:
                return
        except (OSError, StoreError):
            continue
    raise StoreError("下载失败或附件哈希不符")


def verify_entry(binary):
    if not binary.is_file():
        raise StoreError("软件包缺少应用入口")
    with binary.open("rb") as stream:
        header = stream.read(64)
    if (len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01"
            or struct.unpack_from("<HH", header, 16)[0] not in (2, 3)
            or struct.unpack_from("<HH", header, 16)[1] != 183):
        raise StoreError("入口不是 ARM64 ELF 应用")
    binary.chmod(0o700)


def managed_segment(value):
    if len(path_parts(value)) != 1:
        raise StoreError("应用 ID 和版本必须是单个路径段")
    return value


def deb_parts(value):
    value = value.removeprefix("./").rstrip("/")
    if value in ("", "."):
        return ()
    parts = value.split("/")
    if any(p in ("", ".", "..") or len(p.encode("utf-8")) > 255 or
           any(ord(c) < 32 or c == "\\" for c in p) for p in parts):
        raise StoreError("DEB 包含非法路径")
    return tuple(parts)


def extract_deb(archive, target, spec):
    fields = "\n".join("$" + "{" + name + "}" for name in ("Package", "Architecture", "Version"))
    identity = subprocess.check_output(
        ["dpkg-deb", "--show", "--showformat=" + fields, str(archive)],
        text=True, timeout=15).splitlines()
    if identity != [spec["package"], "arm64", spec["version"]]:
        raise StoreError("DEB 包名、版本或 ARM64 架构与目录不符")
    target.mkdir(mode=0o700)
    files, links, directories = set(), {}, {()}
    total = 0
    limit = deb_unpacked_limit(spec)
    # Bound the xz decoder's working set on the ARM64 demo VM.
    environment = dict(os.environ, DPKG_DEB_THREADS_MAX="1")
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
            ["dpkg-deb", "--fsys-tarfile", str(archive)],
            stdout=subprocess.PIPE, stderr=errors, env=environment) as dpkg:
        try:
            with tarfile.open(fileobj=dpkg.stdout, mode="r|") as package:
                for number, member in enumerate(package, 1):
                    total += member.size
                    if number > 30000 or total > limit or member.size < 0:
                        raise StoreError("DEB 解包预算超限")
                    parts = deb_parts(member.name)
                    output = target.joinpath(*parts)
                    parents = {parts[:i] for i in range(1, len(parts))}
                    if any(p in files or p in links for p in parents) or parts in files or parts in links:
                        raise StoreError("DEB 路径冲突")
                    if member.isdir() and not member.size:
                        directories.add(parts)
                        output.mkdir(mode=0o700, parents=True, exist_ok=True)
                        continue
                    if parts in directories or not parts:
                        raise StoreError("DEB 条目覆盖目录")
                    directories.update(parents)
                    if member.issym() and not member.size:
                        parent = "/".join(parts[:-1]) or "."
                        resolved = posixpath.normpath(
                            member.linkname.lstrip("/") if member.linkname.startswith("/")
                            else posixpath.join(parent, member.linkname))
                        deb_parts(resolved)
                        links[parts] = posixpath.relpath(resolved, parent)
                    elif member.isfile():
                        files.add(parts)
                        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                        with package.extractfile(member) as source, output.open("xb") as stream:
                            bounded_copy(source, stream, member.size)
                        output.chmod(0o700 if member.mode & 0o111 else 0o600)
                    else:
                        raise StoreError("DEB 包含不支持的特殊文件")
            padding = dpkg.stdout.read(1024 * 1024 + 1)
            if len(padding) > 1024 * 1024 or any(padding) or dpkg.wait(timeout=15):
                raise StoreError("DEB 数据流校验失败")
        except tarfile.ReadError as error:
            status = dpkg.wait(timeout=15)
            errors.seek(0)
            detail = errors.read(2048).decode("utf-8", errors="replace").strip()
            raise StoreError(f"DEB 解包中断（dpkg-deb {status}） · {detail or error}") from error
        finally:
            if dpkg.poll() is None:
                dpkg.kill()
    for parts, link in links.items():
        output = target.joinpath(*parts)
        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        output.symlink_to(link)
    entry = path_parts(spec["entry"])
    if entry not in files:
        raise StoreError("应用入口必须是包内的普通文件")
    verify_entry(target.joinpath(*entry))


def extract(archive, target, spec):
    """Extract a hash-pinned package without executing installer scripts."""
    validate_spec(spec)
    if archive.stat().st_size > package_limit(spec) or checksum(archive) != spec["sha256"]:
        raise StoreError("软件包大小或哈希不符")
    if package_type(spec) == "deb":
        return extract_deb(archive, target, spec)
    with zipfile.ZipFile(archive) as package:
        members = package.infolist()
        if not 1 <= len(members) <= 1024 or sum(x.file_size for x in members) > LIMIT:
            raise StoreError("解压预算超限")
        files, directories = {}, set()
        for info in members:
            name = path_parts(info.orig_filename.removesuffix("/"))
            mode = stat.S_IFMT(info.external_attr >> 16)
            if info.flag_bits & 1 or info.compress_type not in (0, 8):
                raise StoreError("软件包含加密或不支持的压缩条目")
            if info.is_dir():
                if mode not in (0, stat.S_IFDIR) or info.file_size or name in directories:
                    raise StoreError("软件包包含异常目录")
                directories.add(name)
            else:
                if mode not in (0, stat.S_IFREG) or name in files:
                    raise StoreError("软件包包含链接、特殊文件或重复条目")
                files[name] = info
        parents = {name[:depth] for name in files.keys() | directories for depth in range(1, len(name))}
        entry = path_parts(spec["entry"])
        if files.keys() & (directories | parents) or entry not in files:
            raise StoreError("软件包目录冲突或缺少入口")
        target.mkdir(mode=0o700)
        for parts, info in files.items():
            output = target.joinpath(*parts)
            output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with package.open(info) as source, output.open("xb") as stream:
                bounded_copy(source, stream, info.file_size)
        verify_entry(target.joinpath(*entry))


@contextmanager
def locked_app(directory, app_id, *, create=False, shared=False):
    app_dir = directory.resolve() / managed_segment(app_id)
    if create:
        app_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    app_fd = os.open(app_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        if create:
            flags |= os.O_CREAT
        guard = os.open(".install.lock", flags, 0o600, dir_fd=app_fd)
        try:
            if not stat.S_ISREG(os.fstat(guard).st_mode):
                raise StoreError("应用安装锁无效")
            fcntl.flock(guard, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
            yield app_dir, app_fd
        finally:
            os.close(guard)
    finally:
        os.close(app_fd)


def install(archive, directory, spec):
    validate_spec(spec)
    with locked_app(directory, spec["id"], create=True) as (app_dir, app_fd):
        target = app_dir / spec["version"]
        if os.path.lexists(target):
            raise StoreError("此版本已经安装")
        with tempfile.TemporaryDirectory(prefix=".pending-", dir=app_dir) as pending:
            extracted = Path(pending) / "app"
            extract(archive, extracted, spec)
            os.rename(extracted, spec["version"], dst_dir_fd=app_fd)
    return target / spec["entry"]


def installed_versions(directory):
    """List managed versions, including apps absent from the current catalog."""
    def children(folder):
        for child in folder.iterdir():
            if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}", child.name)
                    and not child.is_symlink() and child.is_dir()):
                yield child

    if not directory.is_dir():
        return []
    versions = []
    for app in children(directory):
        guard = app / ".install.lock"
        if guard.is_symlink() or not guard.is_file():
            continue
        try:
            versions.extend((app.name, version.name) for version in children(app))
        except FileNotFoundError:
            continue
    return sorted(versions)


def uninstall(directory, app_id, version):
    """Remove one version while keeping other versions, user data and the install lock."""
    managed_segment(version)
    with locked_app(directory, app_id) as (app_dir, app_fd):
        target = app_dir / version
        if not stat.S_ISDIR(os.stat(version, dir_fd=app_fd, follow_symlinks=False).st_mode):
            raise StoreError("目标不是商店安装的应用目录")
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal():
                continue
            try:
                executable = (process / "exe").readlink()
            except OSError:
                continue
            if executable.is_relative_to(target):
                raise StoreError("应用正在运行，请退出后再卸载")
        shutil.rmtree(version, dir_fd=app_fd)


def bounded_read(path, limit):
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise StoreError("目录或签名超出大小限制")
    return content


class CatalogExpired(StoreError):
    pass


def parse_catalog(catalog, signature, key, *, require_current=True):
    if len(catalog) > CATALOG_LIMIT or len(signature) != 64:
        raise StoreError("商店目录或签名大小无效")
    verify_ed25519(bounded_read(key, 4096), catalog, signature)
    record = json.loads(catalog)
    if record["schema"] != 1:
        raise StoreError("商店目录版本无效")
    if require_current and utc(record["expires_at"]) <= datetime.now(timezone.utc):
        raise CatalogExpired("商店目录已过期")
    apps = {}
    for app in record["apps"]:
        validate_spec(app)
        if app["id"] in apps or app["review"]["state"] != "approved":
            raise StoreError("商店目录含重复应用或未经审核的软件包")
        apps[app["id"]] = app
    return apps


def load_catalog(bundle, key):
    return parse_catalog(bounded_read(bundle / "catalog.json", CATALOG_LIMIT),
                         bounded_read(bundle / "catalog.sig", 64), key)


def publisher_packages():
    raw = bounded_read(Path(__file__).with_name("official-packages.json"), 64 * 1024)
    if hashlib.sha256(raw).hexdigest() != "814163096564cf9f6cae8c83b9ef2d6d256158fe18104a3ed59f8eddf8dfc5da":
        raise StoreError("官网附件清单校验失败")
    packages = {}
    vendors = curated()
    for app_id, attachment in json.loads(raw).items():
        vendor = vendors.get(app_id)
        if not vendor or vendor["policy"] != "signed_arm64_deb":
            continue
        app = dict(attachment, id=app_id, format="deb", architecture="aarch64",
                   title=vendor["title"], description=vendor["description"], package=vendor["package"])
        validate_spec(app)
        packages[app_id] = app
    return packages


def install_label(app, vendor):
    if app.get("source") == "kylin-partner":
        return "一键安装（麒麟合作源）"
    return "一键安装（官网）" if vendor else "一键安装"


def download_evidence(app):
    if app.get("source") == "kylin-partner":
        return "银河麒麟合作源 · 已核验 ARM64 签名索引与包 SHA-256"
    return "官网直装 · 校验厂商来源、SHA-256 和 ARM64 包信息"


def install_catalog(bundle, key):
    apps = publisher_packages()
    try:
        apps.update(load_catalog(bundle, key))
    except (CatalogExpired, FileNotFoundError):
        pass
    return apps


def publisher_asset(root, app_id):
    app = publisher_packages()[app_id]
    folder = root / "official-cache"
    folder.mkdir(mode=0o700, exist_ok=True)
    filename = app["sha256"] + ".deb"
    cached = folder / filename
    with (folder / (app_id + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not cached.is_file() or cached.stat().st_size > package_limit(app) or checksum(cached) != app["sha256"]:
            with tempfile.TemporaryDirectory(prefix=".fetch-", dir=folder) as tmp:
                asset = Path(tmp) / "asset.deb"
                acquire(app, Path(tmp), asset)
                asset.replace(cached)
    return {"filename": filename, "limit": package_limit(app), "sha256": app["sha256"]}


def release_offer(bundle, key, app_id):
    catalog = bounded_read(bundle / "catalog.json", CATALOG_LIMIT)
    signature = bounded_read(bundle / "catalog.sig", 64)
    try:
        app = parse_catalog(catalog, signature, key)[app_id]
    except CatalogExpired:
        return None
    filename = app["sha256"] + "." + package_type(app)
    return {"catalog": base64.b64encode(catalog).decode("ascii"),
            "signature": base64.b64encode(signature).decode("ascii"),
            "filename": filename, "limit": package_limit(app)}


def available_releases(root):
    sources = curated()
    ready = []
    for release in (root / "releases").glob("*"):
        if release.name not in sources:
            continue
        try:
            app = load_catalog(release, root / "trusted.pem")[release.name]
            filename = app["sha256"] + "." + package_type(app)
            package = (release / "packages" / filename).stat()
            if stat.S_ISREG(package.st_mode) and 0 < package.st_size <= package_limit(app):
                ready.append(release.name)
        except (OSError, ValueError, KeyError):
            continue
    return ready


def host_store_settings():
    return dict(item.split("=", 1) for item in Path("/proc/cmdline").read_text().split()
                if item.startswith("xk.store_") and "=" in item)


def offer_app(offer, key, app_id, *, require_current=True):
    return parse_catalog(base64.b64decode(offer["catalog"], validate=True),
                         base64.b64decode(offer["signature"], validate=True), key,
                         require_current=require_current)[app_id]


def host_install(app_id, key, destination):
    settings = host_store_settings()
    if not settings.get("xk.store_port") or not settings.get("xk.store_token"):
        raise StoreError("当前启动方式未连接宿主机审核服务")
    if app_id not in curated():
        raise StoreError("应用未在签名官网目录登记")
    with socket.create_connection(("10.0.2.2", int(settings["xk.store_port"])), timeout=15) as connection:
        connection.sendall(f"STORE_INSTALL {settings['xk.store_token']} {app_id}\n".encode("ascii"))
        with connection.makefile("rb") as stream:
            wire = stream.readline(OFFER_LIMIT + 1)
            if not wire.endswith(b"\n") or len(wire) > OFFER_LIMIT:
                raise StoreError("宿主机未返回有效的审核状态")
            reply = json.loads(wire)
            if reply.get("state") == "fetching":
                connection.settimeout(600)
                line = stream.readline(OFFER_LIMIT + 1)
                if not line.endswith(b"\n") or len(line) > OFFER_LIMIT:
                    raise StoreError("官网包下载中断")
                reply = json.loads(line)
                connection.settimeout(30)
            if reply.get("state") == "publisher":
                app = publisher_packages().get(app_id)
                if not app or reply.get("sha256") != app["sha256"]:
                    raise StoreError("宿主提供的官网版本与本机固定附件不符")
            elif reply.get("state") == "approved":
                app = offer_app(reply, key, app_id)
            else:
                raise StoreError(reply.get("message", "宿主机暂未提供已审核的安装包"))
            size = reply["size"]
            if type(size) is not int or not 0 < size <= package_limit(app):
                raise StoreError("软件包大小无效")
            with tempfile.TemporaryDirectory(prefix="xk-store-") as tmp:
                archive = Path(tmp) / ("asset." + package_type(app))
                with archive.open("wb") as target:
                    bounded_copy(stream, target, size)
                if archive.stat().st_size != size:
                    raise StoreError("软件包传输中断")
                binary = install(archive, destination, app)
                if reply["state"] == "approved":
                    save_approval(destination, app_id, reply)
    return app, binary


def save_approval(destination, app_id, reply):
    approvals = destination.parent / "approvals"
    approvals.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".approval-", dir=approvals) as tmp:
        receipt = Path(tmp) / "signed.json"
        receipt.write_text(json.dumps({name: reply[name] for name in ("catalog", "signature")}),
                           encoding="ascii")
        receipt.replace(approvals / (app_id + ".json"))


def installed_approvals(destination, key, installed):
    apps = {}
    for app_id in {app_id for app_id, _ in installed}:
        try:
            receipt = bounded_read(destination.parent / "approvals" / (app_id + ".json"), OFFER_LIMIT)
            app = offer_app(json.loads(receipt), key, app_id, require_current=False)
            if (app_id, app["version"]) in installed:
                apps[app_id] = app
        except (OSError, ValueError, KeyError):
            continue
    return apps


def run_install(app, bundle, destination):
    validate_spec(app)
    cached = bundle / "packages" / (app["sha256"] + "." + package_type(app))
    if cached.is_file():
        cached = cached.resolve(strict=True)
        # The immutable guest bundle can be verified and read in place.
        # User-writable caches still use the private staging copy in acquire().
        for path in (*reversed(cached.parents), cached):
            metadata = path.lstat()
            if metadata.st_uid != 0 or metadata.st_mode & 0o022 or stat.S_ISLNK(metadata.st_mode):
                break
        else:
            return install(cached, destination, app)
    with tempfile.TemporaryDirectory(prefix="xk-store-") as tmp:
        archive = Path(tmp) / ("asset." + package_type(app))
        acquire(app, bundle / "packages", archive)
        return install(archive, destination, app)


def install_selection(app_id, bundle, key, destination):
    app = install_catalog(bundle, key).get(app_id)
    if app is None:
        raise StoreError("尚无可验证的兼容附件")
    # A locally cached recompression applies only to the exact publisher asset
    # it was generated from. The normal install path still verifies its digest,
    # DEB identity and contents before publishing the installed version.
    if app_id == "wechat":
        pinned = publisher_packages()[app_id]
        if pinned["sha256"] == app["sha256"] and (digest := pinned.get("local_compat_sha256")):
            alternate = bundle / "packages" / (digest + ".deb")
            if alternate.is_file():
                return app, run_install(dict(app, sha256=digest), bundle, destination)
    cached = bundle / "packages" / (app["sha256"] + "." + package_type(app))
    if app_id in curated() and not cached.is_file() and host_store_settings().get("xk.store_port"):
        return host_install(app_id, key, destination)
    return app, run_install(app, bundle, destination)


def serve(bundle, key, destination, port):
    csrf = secrets.token_urlsafe(32)
    template = Path(__file__).with_name("index.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def render(self, notice="", code=200, query="", public=False, confirm=None):
            vendors = {}
            try:
                vendors = curated()
                entries = install_catalog(bundle, key)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                entries = {}
                if not notice:
                    notice, code = str(error), 503
            try:
                installed = installed_versions(destination)
            except OSError as error:
                installed, notice, code = [], str(error), 500
            vendor_rows, rows = [], []
            for app in cards(entries, vendors).values():
                vendor = vendors.get(app["id"])
                if query.casefold() not in keywords(app, vendor):
                    continue
                name = escape(app["title"])
                summary = escape(app["description"])
                app_id = escape(app["id"])
                icon, homepage = "", ""
                if vendor:
                    icon_path = Path(__file__).with_name("icons") / vendor.get("icon", "")
                    if icon_path.is_file():
                        icon = f"<img class='app-icon' src='/icons/{app_id}.png' alt=''>"
                    homepage = (f"<a class='official' href='{escape(vendor['homepage'], quote=True)}' "
                                "target='_blank' rel='noopener noreferrer'>官网 ↗</a>")
                detail = "<small>暂无可验证的 Linux ARM64 附件</small>" if vendor else ""
                action = ""
                if app["id"] in entries:
                    record = app.get("review")
                    proof = (f"{escape(record['scan_engine'])} 扫描通过 · KVM 试运行通过 · "
                             f"内核 {escape(record['kernel_sha256'][:12])}" if record else
                             download_evidence(app))
                    version = escape(app["version"])
                    detail = (f"<div class='version'>ARM64 · {version}</div>"
                              f"<small>{proof}</small>")
                    label = install_label(app, vendor)
                    button = ("<button disabled>已安装</button>"
                              if (app["id"], app["version"]) in installed else f"<button>{label}</button>")
                    action = (f"<form method='post' action='/install'><input type='hidden' name='token' value='{csrf}'>"
                              f"<input type='hidden' name='id' value='{app_id}'>{button}</form>")
                (vendor_rows if vendor else rows).append(
                    f"<article><div>{icon}<h2>{name}</h2><p>{summary}</p>{detail}</div>"
                    f"<div class='actions'>{homepage}{action}</div></article>"
                )
            notice = f'<p role="status" class="notice">{escape(notice)}</p>' if notice else ""
            controls = ("<form action='/' method='get'><input name='q' type='search' maxlength='100' "
                        f"placeholder='搜索应用或发布者' value='{escape(query, quote=True)}'>"
                        "<button>搜索本地目录</button> "
                        f"<button name='public' value='1' title='将当前关键词发送给 Flathub、GitHub 和 Gitee'>"
                        f"{public_catalog.SEARCH_LABEL}</button></form>"
                        f"<a href='{public_catalog.DIRECTORY}' target='_blank' rel='noopener noreferrer'>"
                        "浏览完整验证目录 ↗</a>")
            directory = self.public_results(query) if public else ""
            management = self.installed_section(installed, entries, vendors, confirm)
            data = (template.replace("{{NOTICE}}", notice)
                    .replace("{{APPS}}", controls + management + "".join(vendor_rows)
                             + directory + "".join(rows))
                    .encode("utf-8"))
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def installed_section(self, installed, entries, vendors, confirm):
            if not installed and not confirm:
                return ""
            output = ["<section><h2>已安装的应用</h2>"]
            if confirm and confirm not in installed:
                output.append("<p>此版本已卸载或不存在。</p>")
            for app_id, version in installed:
                title = entries.get(app_id, vendors.get(app_id, {})).get("title", app_id)
                name = f"{escape(title)} · {escape(version)}"
                if confirm == (app_id, version):
                    action = ("<form method='post' action='/uninstall'>"
                              f"<input type='hidden' name='token' value='{csrf}'>"
                              f"<input type='hidden' name='id' value='{escape(app_id, quote=True)}'>"
                              f"<input type='hidden' name='version' value='{escape(version, quote=True)}'>"
                              "<p>将删除这个版本的程序文件，保留应用的个人设置和数据。</p>"
                              "<a href='/'>取消</a> <button>确认卸载</button></form>")
                else:
                    params = escape(urlencode({"id": app_id, "version": version}), quote=True)
                    action = f"<a href='/uninstall?{params}'>卸载</a>"
                output.append(f"<article><div>{name}</div>{action}</article>")
            return "".join(output) + "</section>"

        def public_results(self, query):
            with ThreadPoolExecutor(max_workers=2) as pool:
                projects = pool.submit(lookup_repositories, query)
                found, issues = lookup_public(query)
                repositories, source_issues = projects.result()
            if repositories and issues == [public_catalog.NO_RESULTS]:
                issues = []
            found += repositories
            issues += source_issues
            output = ["<section aria-label='公开目录结果'>"]
            output.extend(f"<p role='status'>{escape(issue)}</p>" for issue in issues)
            for app in found:
                site = (f"<a href='{escape(app.website, quote=True)}' target='_blank' rel='noopener noreferrer'>"
                        "已验证官网 ↗</a>") if app.website else ""
                output.append(f"<article><div><h2>{escape(app.name)}</h2>"
                              f"<small>{escape(app.evidence)} · 安装包需经 XK 审核</small></div>"
                              f"<div class='actions'>{site}<a href='{escape(app.listing, quote=True)}' "
                              f"target='_blank' rel='noopener noreferrer'>{app.link_label}</a></div></article>")
            return "".join(output) + "</section>"

        def permitted_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.permitted_host():
                self.send_error(404)
                return
            parsed = urlsplit(self.path)
            icon = re.fullmatch(r"/icons/([a-z]+)\.png", parsed.path)
            if icon:
                folder = Path(__file__).with_name("icons")
                try:
                    filename = curated()[icon[1]]["icon"]
                    image = bounded_read(folder / filename, 256 * 1024)
                except (OSError, ValueError, KeyError):
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(image)))
                self.end_headers()
                self.wfile.write(image)
            elif parsed.path in ("/", "/uninstall"):
                try:
                    params = parse_qs(parsed.query, max_num_fields=2)
                    if parsed.path == "/":
                        query = params.get("q", [""])[0][:100].strip()
                        self.render(query=query, public=params.get("public") == ["1"])
                    else:
                        self.render(confirm=(params["id"][0], params["version"][0]))
                except (ValueError, KeyError):
                    self.send_error(400)
            else:
                self.send_error(404)

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if (not self.permitted_host() or self.path not in ("/install", "/uninstall")
                    or self.headers.get("Origin") != origin):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 1024:
                    raise StoreError("请求大小无效")
                form = parse_qs(self.rfile.read(length).decode("ascii"), max_num_fields=3)
                if not hmac.compare_digest(form.get("token", [""])[0], csrf):
                    self.send_error(403)
                    return
                app_id = form["id"][0]
                if self.path == "/uninstall":
                    version = form["version"][0]
                    uninstall(destination, app_id, version)
                    self.render(f"已卸载 {app_id} {version}")
                else:
                    app, binary = install_selection(app_id, bundle, key, destination)
                    self.render(f"已安装 {app['title']} · {binary}")
            except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
                self.render(str(error), 400)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "install", "uninstall"))
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--trusted-key", type=Path)
    parser.add_argument("--destination", type=Path, default=Path.home() / ".local/share/xk-store/apps")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--app")
    parser.add_argument("--version")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("以普通用户运行商店")
    if args.action == "uninstall":
        if not args.app or not args.version:
            parser.error("卸载需提供 --app 和 --version")
        try:
            uninstall(args.destination, args.app, args.version)
        except (OSError, ValueError) as error:
            parser.exit(1, f"卸载失败 · {error}\n")
        print(f"已卸载 {args.app} {args.version}")
        return
    if args.bundle is None or args.trusted_key is None:
        parser.error("安装和浏览需要 --bundle 和 --trusted-key")
    if args.action == "serve":
        serve(args.bundle, args.trusted_key, args.destination, args.port)
    else:
        _, binary = install_selection(args.app, args.bundle, args.trusted_key, args.destination)
        print(binary)


if __name__ == "__main__":
    main()
