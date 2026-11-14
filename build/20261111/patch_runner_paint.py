"""Switch the runner to a paint-timing first frame plus one proof screenshot."""
import pathlib

p = pathlib.Path(__file__).with_name("run_formal_vm.py")
s = p.read_text(encoding="utf-8")

start = s.index("FRAME_DIR = OUT")
end = s.index('try:\n    stdout = (OUT / "qemu.stdout.log").open("wb")')
block = pathlib.Path(__file__).with_name("frame_block2.py").read_text(encoding="utf-8")
s = s[:start] + block + s[end:]

# host-side timestamp of the guest's NET_T0 anchor
old_t0 = ('                    if b"NET_T0 " in console:\n'
          '                        t0_seen.set()')
assert s.count(old_t0) == 1
s = s.replace(old_t0,
              '                    if b"NET_T0 " in console and not t0_seen.is_set():\n'
              '                        t0_host[0] = time.time()\n'
              '                        t0_seen.set()', 1)
s = s.replace("frame_result = {}", "frame_result = {}\nt0_host = [None]")

# take the proof screenshot before QEMU is stopped
assert s.count('    (OUT / "driver-finished.txt").write_text(') == 1
s = s.replace('    (OUT / "driver-finished.txt").write_text(',
              '    frame_result.update(screendump_once("final.png"))\n'
              '    (OUT / "driver-finished.txt").write_text(', 1)

# drop the post-run frame analysis
old = '''try:
    frame_result.update(analyse_frames())
except Exception as exc:  # frame analysis must never cost the sample itself
    frame_result["analysis_error"] = repr(exc)[:300]'''
assert s.count(old) == 1
s = s.replace(old, "", 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
