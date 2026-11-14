"""Wire the paint-timing metric into the sample and switch to the xkcdp16 client."""
import pathlib

R = pathlib.Path(__file__).parent / "renderer"
m = (R / "xk-main15.sh").read_text(encoding="utf-8").replace("xkcdp15", "xkcdp16")
(R / "xk-main16.sh").write_bytes(m.replace("\r\n", "\n").encode("utf-8"))

p = pathlib.Path(__file__).with_name("run_formal_vm.py")
s = p.read_text(encoding="utf-8")
for a, b in (("xk-main15.sh", "xk-main16.sh"), ("guest/xkcdp15", "guest/xkcdp16"),
             ('"xkcdp15"', '"xkcdp16"')):
    s = s.replace(a, b)

old = '''first_frame = frame_result.get("first_frame_s")
frame_is_evidence = bool(first_frame) and bool(facts) and bool(real)'''
assert s.count(old) == 1
new = '''first_frame = None
if facts.get("fcp_ms") and t0 and t0_host[0]:
    fcp_epoch = (float(facts["time_origin_ms"]) + float(facts["fcp_ms"])) / 1000.0
    first_frame = round((t0_host[0] - launch_t) + (fcp_epoch - float(t0[0][0])), 3)
frame_is_evidence = (first_frame is not None and bool(real)
                     and not frame_result.get("blank", True))'''
s = s.replace(old, new, 1)

old_reason = '''if first_frame is None:
    reasons.append("no painted screendump frame")'''
assert s.count(old_reason) == 1
s = s.replace(old_reason,
              '''if first_frame is None:
    reasons.append("no first-contentful-paint timing")
if frame_result.get("blank", True):
    reasons.append("final screendump is blank or missing")''', 1)

s = s.replace('''        "first_frame_colors": frame_result.get("colors"),''',
              '''        "first_frame_colors": frame_result.get("colors"),
        "first_paint_ms": float(facts.get("first_paint_ms") or 0) or None,''', 1)
s = s.replace('''                "cdp_facts": facts, "real_markers": real},''',
              '''                "cdp_facts": facts, "real_markers": real,
                "net_t0_host_offset_s": (round(t0_host[0] - launch_t, 3)
                                         if t0_host[0] else None)},''', 1)
p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
