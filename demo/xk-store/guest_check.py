"""Run a reviewed package inside the disposable x-kernel guest."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import os
import shutil
import time

from store import StoreError, install, load_catalog, package_type, read_json


def install_from_ui(inputs, tmp, spec):
    key = inputs / "trusted.pem"
    bundle = inputs / "bundle"
    bad = tmp / "altered"
    bad.mkdir()
    (bad / "catalog.json").write_bytes((bundle / "catalog.json").read_bytes() + b" ")
    shutil.copyfile(bundle / "catalog.sig", bad / "catalog.sig")
    try:
        load_catalog(bad, key)
    except StoreError:
        pass
    else:
        raise RuntimeError("改写后的目录通过了签名校验")
    destination = tmp / "apps"
    cmd = [sys.executable, "-B", str(inputs / "store.py"), "serve", "--bundle", str(bundle),
           "--trusted-key", str(key), "--destination", str(destination), "--port", "0"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as server:
        try:
            base = server.stdout.readline().strip()
            with urlopen(base, timeout=10) as response:
                html = response.read(65536).decode("utf-8")
            token = re.search(r"name='token' value='([^']+)'", html)[1]
            form = urlencode({"id": spec["id"], "token": token}).encode()
            origin = base.rstrip("/")
            request = Request(base + "install", data=form, headers={"Origin": origin})
            with urlopen(request, timeout=150 if package_type(spec) == "deb" else 15) as response:
                assert "已安装".encode() in response.read(65536)
        finally:
            server.terminate()
            server.wait(timeout=5)
    return destination / spec["id"] / spec["version"] / spec["entry"]


def start_window(binary, tmp):
    env = dict(os.environ, HOME=str(tmp), XDG_CONFIG_HOME=str(tmp / "config"),
               XDG_DATA_HOME=str(tmp / "data"), XDG_CACHE_HOME=str(tmp / "cache"))
    log = tmp / "application.log"
    with log.open("w+") as output:
        with subprocess.Popen([str(binary)], cwd=binary.parent, stdout=output, stderr=output, env=env) as app:
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and app.poll() is None:
                    current = subprocess.check_output(["niri", "msg", "--json", "windows"], text=True, timeout=5)
                    windows = json.loads(current)
                    for window in windows:
                        pid = window.get("pid")
                        if pid == app.pid:
                            return window.get("app_id") or binary.name
                    time.sleep(0.5)
                output.seek(0)
                raise RuntimeError(f"应用未出现桌面窗口，退出码 {app.poll()}\n" +
                                   output.read(4096))
            finally:
                if app.poll() is None:
                    app.terminate()
                    try:
                        app.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        app.kill()


def main(inputs, mode):
    assert os.getuid() == 1100
    spec = read_json(inputs / "spec.json")
    with TemporaryDirectory(dir="/home/stage1/xk-store-check") as folder:
        tmp = Path(folder)
        try:
            with Path("/tmp/xk-store-canary").open("wb") as sentinel:
                sentinel.write(b"probe")
        except PermissionError:
            pass
        else:
            raise RuntimeError("普通用户可写受保护的测试文件")
        if mode == "storefront":
            binary = install_from_ui(inputs, tmp, spec)
        else:
            binary = install(inputs / ("asset." + package_type(spec)), tmp / "apps", spec)
        print("XK_STORE_INSTALLED " + str(binary.relative_to(tmp)), flush=True)
        app_id = None
        if package_type(spec) == "deb":
            app_id = start_window(binary, tmp)
        else:
            result = subprocess.run([str(binary)], cwd=binary.parent, timeout=10,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env={"HOME": str(tmp), "PATH": "/usr/bin:/bin", "LANG": "C"})
            if result.returncode != 0:
                raise RuntimeError(f"应用启动测试退出码 {result.returncode}")
    print("XK_STORE_GUEST_OK " + json.dumps({"uid": os.getuid(), "mode": mode, "app_id": app_id}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
