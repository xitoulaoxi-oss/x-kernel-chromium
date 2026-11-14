"""Second-stage patch: rolling screendump (no bulk delete) + statistics import."""
import pathlib

p = pathlib.Path(__file__).with_name("run_formal_vm.py")
s = p.read_text(encoding="utf-8")

s = s.replace("import socket\nimport subprocess\n", "import socket\nimport statistics\nimport subprocess\n", 1)
assert "import statistics" in s

start = s.index("FRAME_DIR = OUT")
end = s.index('try:\n    stdout = (OUT / "qemu.stdout.log").open("wb")')
block = pathlib.Path(__file__).with_name("frame_block.py").read_text(encoding="utf-8")
s = s[:start] + block + s[end:]

old = "frame_result.update(analyse_frames())"
assert s.count(old) == 1
s = s.replace(old, '''try:
    frame_result.update(analyse_frames())
except Exception as exc:  # frame analysis must never cost the sample itself
    frame_result["analysis_error"] = repr(exc)[:300]''', 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
