"""Run a scanned artifact in the current ARM64 x-kernel image on Kylin."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

from store import package_type


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(args):
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    digest = sha(args.archive)
    if scan["state"] != "clean" or scan["sha256"] != digest or spec["sha256"] != digest:
        raise ValueError("KVM 只接收已通过扫描且哈希一致的文件")
    lab = args.lab.resolve()
    sys.path.insert(0, str(lab / "scripts"))
    from run_niri import QMP
    from verify_stage1 import serial_command, serial_text, wait_for

    kernel_name = "kernel/xk-niri-virgl-hidpi.bin"
    disk_name = "disk/xk-niri-stage3-aarch64.img"
    expected = {name: digest for digest, name in
                (line.split() for line in (lab / "runs/stage3-image.sha256").read_text().splitlines())}
    disk, kernel = lab / disk_name, lab / kernel_name
    if (sha(disk), sha(kernel)) != (expected[disk_name], expected[kernel_name]):
        raise ValueError("基础镜像或内核校验失败")

    out = args.out.resolve()
    out.mkdir()
    inputs = out / "contents"
    inputs.mkdir()
    for name in ("store.py", "catalog_signature.py", "official.py", "official-curated.json",
                 "official-curated.sig", "official-curated.pub.pem", "flathub-verified.json",
                 "flathub-verified.sig", "public_catalog.py", "official-packages.json", "repository_catalog.py",
                 "apt_catalog.py", "index.html", "guest_check.py", "desktop.py"):
        shutil.copyfile(Path(__file__).with_name(name), inputs / name)
    icons = Path(__file__).with_name("icons")
    if icons.is_dir():
        shutil.copytree(icons, inputs / "icons")
    shutil.copyfile(args.spec, inputs / "spec.json")
    mode = "trial"
    if args.bundle:
        if args.key is None:
            raise ValueError("--bundle requires --key")
        mode = "storefront"
        shutil.copytree(args.bundle, inputs / "bundle")
        shutil.copyfile(args.key, inputs / "trusted.pem")
    else:
        shutil.copyfile(args.archive, inputs / ("asset." + package_type(spec)))
    if args.desktop and mode != "storefront":
        raise ValueError("--desktop requires the signed storefront bundle")
    if args.native_click and (not args.desktop or not all(
            0 <= value < limit for value, limit in zip(args.native_click, (1280, 720)))):
        raise ValueError("--native-click requires --desktop and a point in the 1280×720 guest")
    fixture = out / "input.img"
    archive_bytes = sum(path.stat().st_size for path in inputs.rglob("*") if path.is_file())
    with fixture.open("wb") as stream:
        stream.truncate(max(160 * 1024 * 1024, archive_bytes + 64 * 1024 * 1024))
    subprocess.run(["mkfs.ext4", "-q", "-F", "-d", str(inputs), str(fixture)], check=True)

    cmd = [
        args.qemu, "-M", "virt,gic-version=host", "-cpu", "host", "-accel", "kvm",
        "-smp", "4", "-m", "4G", "-nodefaults", "-snapshot", "-no-reboot", "-nic", "none",
        "-kernel", str(kernel), "-append", "loglevel=error",
        "-drive", "if=none,id=root,format=raw,file=" + str(disk),
        "-device", "virtio-blk-pci,drive=root",
        "-drive", "if=none,id=data,format=raw,readonly=on,snapshot=off,file=" + str(fixture),
        "-device", "virtio-blk-pci,drive=data", "-device", "virtio-gpu-pci",
        "-display", "none", "-monitor", "none", "-qmp", "unix:" + str(out / "qmp.sock") + ",server=on,wait=off",
        "-chardev", "socket,id=serial,path=" + str(out / "serial.sock") +
        ",server=on,wait=off,logfile=" + str(out / "serial.log"), "-serial", "chardev:serial",
    ]
    env = os.environ.copy()
    graphical = args.desktop or package_type(spec) == "deb"
    if graphical:
        qemu_folder = lab / "host-qemu"
        cmd[0] = str(qemu_folder / "qemu-build/qemu-system-aarch64")
        cmd[cmd.index("virtio-gpu-pci")] = "virtio-gpu-gl-pci,xres=1280,yres=720"
        cmd[cmd.index("-display") + 1] = "egl-headless,gl=es,rendernode=/dev/dri/renderD128"
        env["LD_LIBRARY_PATH"] = ":".join(
            [str(qemu_folder / name / "lib/aarch64-linux-gnu") for name in ("virgl-prefix", "glib-prefix")]
            + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else [])
        )
    if args.native_click:
        cmd.extend(["-device", "virtio-tablet-pci"])
    (out / "qemu.json").write_text(json.dumps(cmd, indent=2) + "\n")
    with (out / "qemu.log").open("w") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=log, env=env)
        try:
            wait_for(lambda: (out / "qmp.sock").is_socket(), 15, proc, "QMP startup")
            with QMP(out / "qmp.sock") as qmp:
                if not qmp.call("query-kvm")["enabled"] or qmp.call("query-rx-filter"):
                    raise RuntimeError("KVM 或断网检查失败")
                if not any(row["device"] == "data" and row["inserted"]["ro"]
                           for row in qmp.call("query-block")):
                    raise RuntimeError("输入盘必须是只读设备")
                wait_for(lambda: re.search(r"root@[^#\n]+# ", serial_text(out)), 60, proc, "guest boot")
                guest_command = f"python3 -B /mnt/xk-store/guest_check.py /mnt/xk-store {mode}"
                if graphical:
                    guest_command = ("sh -c 'timeout 35 sh -c \"until test -s /run/user/1100/stage1.env; "
                                     "do sleep 1; done\" && . /run/user/1100/stage1.env && exec " +
                                     guest_command + "'")
                payload = serial_command(
                    out, proc, "echo XK_STAGE_BEGIN; mkdir -p /mnt/xk-store && "
                    "mount -t ext4 -o ro /dev/vdb /mnt/xk-store && "
                    "install -d -m700 -o stage1 -g stage1 /home/stage1/xk-store-check && "
                    "printf safe >/tmp/xk-store-canary && chmod 600 /tmp/xk-store-canary && "
                    "setpriv --reuid=stage1 --regid=stage1 --clear-groups " +
                    guest_command +
                    " && test \"$(cat /tmp/xk-store-canary)\" = safe && echo XK_CANARY_OK; "
                    "echo XK_STAGE_END",
                    "XK_STAGE_BEGIN", "XK_STAGE_END", 220 if graphical else 50)
                (out / "guest.log").write_text(payload + "\n", encoding="utf-8")
                proof = next((json.loads(line[len("XK_STORE_GUEST_OK "):])
                              for line in payload.splitlines() if line.startswith("XK_STORE_GUEST_OK ")), None)
                if not proof:
                    raise RuntimeError(payload)
                if "XK_CANARY_OK" not in payload.splitlines():
                    raise RuntimeError("受保护的测试标记有变化")
                if args.desktop:
                    launch = r"""
i=0; while [ ! -s /run/user/1100/stage1.env ] && [ "$i" -lt 40 ]; do sleep 1; i=$((i+1)); done;
setpriv --reuid=stage1 --regid=stage1 --clear-groups env HOME=/home/stage1 GDK_BACKEND=wayland sh -c '. /run/user/1100/stage1.env; python3 -B /mnt/xk-store/desktop.py --bundle /mnt/xk-store/bundle --trusted-key /mnt/xk-store/trusted.pem' >/tmp/xk-store-window.log 2>&1 &
i=0; while [ "$i" -lt 30 ]; do
if setpriv --reuid=stage1 --regid=stage1 --clear-groups sh -c '. /run/user/1100/stage1.env; niri msg --json windows' | grep -q xk-store; then echo XK_WINDOW_OK; break; fi;
sleep 1; i=$((i+1)); done;
cat /tmp/xk-store-window.log;
""".strip().replace("\n", " ")
                    window = serial_command(out, proc, "echo XK_UI_BEGIN; " + launch +
                                            " echo XK_UI_END", "XK_UI_BEGIN", "XK_UI_END", 75)
                    (out / "window.log").write_text(window + "\n", encoding="utf-8")
                    if "XK_WINDOW_OK" not in window.splitlines():
                        raise RuntimeError(window)
                    time.sleep(3)
                    qmp.screenshot(out / "desktop.png")
                    if args.native_click:
                        x, y = args.native_click
                        pointer = (round(x * 32767 / 1279), round(y * 32767 / 719))
                        qmp.pointer(*pointer, click=True)
                        binary = "/home/stage1/.local/share/xk-store/apps/" + "/".join(
                            [spec["id"], spec["version"], spec["entry"]])
                        installed = serial_command(
                            out, proc, "echo XK_NATIVE_BEGIN; "
                            "timeout 130 sh -c 'while ! test -x \"$1\"; do sleep 1; done' sh " +
                            shlex.quote(binary) + " && echo XK_NATIVE_INSTALL_OK; echo XK_NATIVE_END",
                            "XK_NATIVE_BEGIN", "XK_NATIVE_END", 145)
                        (out / "native-install.log").write_text(installed + "\n", encoding="utf-8")
                        if "XK_NATIVE_INSTALL_OK" not in installed.splitlines():
                            raise RuntimeError("GTK button did not install the selected package")
                        time.sleep(2)
                        qmp.screenshot(out / "installed.png")
                        if proof.get("app_id"):
                            qmp.pointer(*pointer, click=True)
                            marker = '"app_id":' + json.dumps(proof["app_id"])
                            opened = serial_command(
                                out, proc, "echo XK_APP_BEGIN; . /run/user/1100/stage1.env; "
                                "timeout 45 sh -c 'until niri msg --json windows | grep -Fq \"$1\"; "
                                "do sleep 1; done' sh " + shlex.quote(marker) +
                                " && echo XK_NATIVE_APP_OK; echo XK_APP_END",
                                "XK_APP_BEGIN", "XK_APP_END", 55)
                            (out / "native-launch.log").write_text(opened + "\n", encoding="utf-8")
                            if "XK_NATIVE_APP_OK" not in opened.splitlines():
                                raise RuntimeError("GTK launch did not map the verified application window")
                            qmp.screenshot(out / "application.png")
                qmp.call("quit")
            if proc.wait(timeout=12) != 0:
                raise RuntimeError("QEMU 退出异常")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=8)
    if sha(disk) != expected[disk_name]:
        raise RuntimeError("基础盘发生变化")
    receipt = {
        "state": "passed", "sha256": digest, "kernel_sha256": expected[kernel_name],
        "base_disk_sha256": expected[disk_name], "network_disabled": True,
        "base_disk_verified": True, "guest_uid": 1100, "mode": mode,
        "desktop_frame": args.desktop, "app_window": proof.get("app_id"),
        "native_click": bool(args.native_click),
        "tested_at": datetime.now(timezone.utc).isoformat(),
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("spec", "archive", "scan", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--lab", type=Path, required=True)
    parser.add_argument("--qemu", default="/usr/local/bin/qemu-system-aarch64")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--native-click", nargs=2, type=int, metavar=("X", "Y"))
    run(parser.parse_args())
