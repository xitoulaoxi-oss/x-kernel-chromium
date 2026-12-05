"""Start one private XWayland display when a legacy application needs X11."""

import fcntl
import os
from pathlib import Path
import struct
import subprocess
import time


DISPLAY = ":98"


def session(compat, environment):
    runtime = Path(environment["XDG_RUNTIME_DIR"])
    auth = runtime / "xk-full-x11.auth"
    lib = str(compat / "usr/lib/aarch64-linux-gnu")
    server_env = dict(environment, LD_LIBRARY_PATH=lib)
    client_env = dict(server_env, DISPLAY=DISPLAY, XAUTHORITY=str(auth), XDG_SESSION_TYPE="x11")
    client_env.pop("WAYLAND_DISPLAY", None)
    programs = compat / "usr/bin"

    def ready():
        try:
            return subprocess.run(
                [str(programs / "xwininfo"), "-root"], env=client_env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1,
            ).returncode == 0
        except subprocess.TimeoutExpired:
            return False

    with (runtime / "xk-full-x11.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ready():
            return client_env
        fields = (b"", DISPLAY[1:].encode("ascii"), b"MIT-MAGIC-COOKIE-1", os.urandom(16))
        with os.fdopen(os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as stream:
            stream.write(struct.pack("!H", 65535))
            for field in fields:
                stream.write(struct.pack("!H", len(field)))
                stream.write(field)
        log = runtime / "xk-full-x11.log"
        with log.open("ab") as output:
            server = subprocess.Popen(
                [str(programs / "Xwayland"), DISPLAY, "-auth", str(auth), "-nolisten", "tcp",
                 "-shm", "-geometry", "1600x900"],
                env=server_env, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                cwd=runtime,
            )
            for _ in range(24):
                if server.poll() is not None:
                    break
                if ready():
                    config = runtime / "xk-full-jwm.xml"
                    config.write_text('<JWM><FocusModel>click</FocusModel></JWM>\n', encoding="utf-8")
                    subprocess.Popen(
                        [str(programs / "jwm"), "-f", str(config)], env=client_env,
                        stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                        cwd=runtime,
                    )
                    return client_env
                time.sleep(0.25)
            if server.poll() is None:
                server.terminate()
            raise RuntimeError(f"XWayland did not become ready. See {log}")
