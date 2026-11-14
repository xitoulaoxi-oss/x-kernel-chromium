FRAME_DIR = OUT / "frames"
FRAME_DIR.mkdir(exist_ok=True)
FRAME_INTERVAL = 1.0
series = []
shots = []


def _sig(st):
    return (st["colors"], round(st["dominant_fraction"], 3),
            tuple(tuple(c) for c, _ in st["top_colors"]))


def _jaccard(a, b):
    sa = {tuple(c) for c, _ in a}
    sb = {tuple(c) for c, _ in b}
    return len(sa & sb) / max(1, len(sa | sb))


def qmp_watch():
    """Screendump about once a second and keep pixel statistics for each frame.

    The framebuffer is written to one rolling path and copied only when the
    image signature changes, so no bulk deletion is needed and the evidence
    keeps exactly the frames where something moved.  One-second spacing puts
    the quantisation of the first-frame metric below its own spread.
    """
    i = 0
    prev = None
    while not stop_evt.is_set() and time.time() - launch_t < 300:
        try:
            s = socket.create_connection(("127.0.0.1", QMP_PORT), timeout=3)
            s.settimeout(5)
            f = s.makefile("rwb", buffering=0)
            f.readline()
            f.write(b'{"execute":"qmp_capabilities"}\n')
            f.readline()
            png = FRAME_DIR / "last.png"
            payload = json.dumps({"execute": "screendump",
                                  "arguments": {"filename": str(png), "format": "png"}})
            f.write((payload + "\n").encode())
            for _ in range(10):
                line = f.readline()
                if not line:
                    break
                if b'"return"' in line or b'"error"' in line:
                    break
            s.close()
            deadline = time.time() + 3
            while time.time() < deadline and not png.is_file():
                time.sleep(0.05)
            if png.is_file():
                r = subprocess.run(PY_CMD + [str(REPO / "host/screen_stats.py"), str(png)],
                                   capture_output=True, text=True, timeout=60)
                if r.returncode != 0:
                    series.append({"i": i, "t": round(time.time() - launch_t, 3),
                                   "error": (r.stderr or r.stdout).strip()[:200]})
                else:
                    st = json.loads(r.stdout)
                    sig = _sig(st)
                    name = "last.png"
                    if sig != prev:
                        name = f"shot-{i:04d}.png"
                        (FRAME_DIR / name).write_bytes(png.read_bytes())
                        shots.append(name)
                        prev = sig
                    st.update({"i": i, "t": round(time.time() - launch_t, 3),
                               "png": name})
                    series.append(st)
        except Exception as exc:
            series.append({"i": i, "t": round(time.time() - launch_t, 3),
                           "error": str(exc)[:200]})
        i += 1
        stop_evt.wait(FRAME_INTERVAL)


def analyse_frames():
    """Find the first frame that already shows the final page.

    The reference is the last non-blank frame of the session: by then the
    driver has finished and the page is the only thing on screen.  The first
    frame whose top-8 colour set matches that reference (Jaccard >= 0.75) and
    whose dominant-colour fraction is within 0.05 is the first complete paint
    of the official page.  Matching against the end state rather than an
    absolute colour count keeps the rule independent of this page's palette.
    """
    (OUT / "frame-series.jsonl").write_text(
        "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in series),
        encoding="utf-8")
    ok = [f for f in series if "colors" in f and not f.get("blank", True)]
    if not ok:
        return {"frames": len(series), "interval_s": FRAME_INTERVAL}
    ref = ok[-1]
    matched = None
    for f in ok:
        if (f["colors"] >= max(8, int(0.8 * ref["colors"]))
                and _jaccard(f["top_colors"], ref["top_colors"]) >= 0.75
                and abs(f["dominant_fraction"] - ref["dominant_fraction"]) <= 0.05):
            matched = f
            break
    gaps = [b["t"] - a["t"] for a, b in zip(ok, ok[1:])]
    return {
        "first_frame_s": matched["t"] if matched else None,
        "colors": matched["colors"] if matched else None,
        "frame": matched["png"] if matched else None,
        "first_nonblank_s": ok[0]["t"],
        "reference": {"t": ref["t"], "colors": ref["colors"], "png": ref["png"]},
        "frames": len(series), "shots": len(shots), "interval_s": FRAME_INTERVAL,
        "median_gap_s": round(statistics.median(gaps), 3) if gaps else None,
        "criterion": "top8 Jaccard>=0.75 vs final frame, dominant fraction +-0.05",
    }


