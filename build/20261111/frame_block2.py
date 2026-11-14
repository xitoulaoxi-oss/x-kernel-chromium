FRAME_DIR = OUT / "frames"
FRAME_DIR.mkdir(exist_ok=True)


def screendump_once(name="final.png"):
    """One screendump, used as pixel proof that the page really painted.

    Continuous framebuffer reads are not used: on this guest they starve the
    network service and stop the navigation from ever committing.
    """
    png = FRAME_DIR / name
    try:
        s = socket.create_connection(("127.0.0.1", QMP_PORT), timeout=3)
        s.settimeout(5)
        f = s.makefile("rwb", buffering=0)
        f.readline()
        f.write(b'{"execute":"qmp_capabilities"}\n')
        f.readline()
        payload = json.dumps({"execute": "screendump",
                              "arguments": {"filename": str(png), "format": "png"}})
        f.write((payload + "\n").encode())
        for _ in range(10):
            line = f.readline()
            if not line or b'"return"' in line or b'"error"' in line:
                break
        s.close()
        deadline = time.time() + 5
        while time.time() < deadline and not png.is_file():
            time.sleep(0.05)
        if not png.is_file():
            return {"error": "screendump produced no file"}
        r = subprocess.run(PY_CMD + [str(REPO / "host/screen_stats.py"), str(png)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return {"error": (r.stderr or r.stdout).strip()[:200]}
        st = json.loads(r.stdout)
        st["file"] = name
        return st
    except Exception as exc:
        return {"error": repr(exc)[:200]}


