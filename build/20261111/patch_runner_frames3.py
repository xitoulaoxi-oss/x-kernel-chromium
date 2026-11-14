"""Third-stage patch: PPM screendump, sampling gated on NET_T0."""
import pathlib

p = pathlib.Path(__file__).with_name("run_formal_vm.py")
s = p.read_text(encoding="utf-8")

# gate event next to the other globals
assert s.count("stop_evt = threading.Event()") == 1
s = s.replace("stop_evt = threading.Event()",
              "stop_evt = threading.Event()\nt0_seen = threading.Event()", 1)

# wait for NET_T0 before the first screendump
assert s.count("    i = 0\n    prev = None\n    while not stop_evt.is_set()") == 1
s = s.replace("    i = 0\n    prev = None\n    while not stop_evt.is_set()",
              "    # Chromium only starts after NET_T0, so nothing before it can be the page;\n"
              "    # skipping the boot phase removes needless load from the emulated guest.\n"
              "    if not t0_seen.wait(280):\n"
              "        return\n"
              "    i = 0\n    prev = None\n    while not stop_evt.is_set()", 1)

# PPM instead of PNG: no compression work inside QEMU's main loop
s = s.replace('png = FRAME_DIR / "last.png"', 'png = FRAME_DIR / "last.ppm"', 1)
s = s.replace('"arguments": {"filename": str(png), "format": "png"}',
              '"arguments": {"filename": str(png), "format": "ppm"}', 1)
s = s.replace('name = "last.png"', 'name = "last.ppm"', 1)
s = s.replace('name = f"shot-{i:04d}.png"', 'name = f"shot-{i:04d}.ppm"', 1)

# raise the flag when the guest prints its anchor
old_pump = ('                if chunk:\n'
            '                    console.extend(chunk)\n')
assert s.count(old_pump) == 1
s = s.replace(old_pump,
              old_pump +
              '                    if b"NET_T0 " in console:\n'
              '                        t0_seen.set()\n', 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
