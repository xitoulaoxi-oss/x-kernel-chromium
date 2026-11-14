#!/usr/bin/env python3
"""Derive the slice-7 VM runner from the proven slice-6 runner."""
import pathlib

src = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github\build\20261111\run_aline_vm.py")
dst = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github\build\20261111\run_slice7_vm.py")
s = src.read_text(encoding="utf-8")
pairs = [
    ("xk-mapcount-slice-6.bin", "xk-mapcount-slice-7.bin"),
    ("xkroll6_test", "xkroll7_test"),
    ("rollall-test7.sh", "rollall-test8.sh"),
    ("ALL7_END", "ALL8_END"),
    ("RB6_", "RB7_"),
    ("SP6_", "SP7_"),
    ("SH6_", "SH7_"),
    ('"guest-a1"', '"guest-b1"'),
    ("candidate\": \"xk-mapcount-slice-6\"", "candidate\": \"xk-mapcount-slice-7\""),
    ("第一场 A 线 QEMU", "slice-7 A 线 QEMU"),
]
for a, b in pairs:
    if a not in s:
        print("WARN missing pattern", a)
    s = s.replace(a, b)
# add the new diagnostic node to the command list
needle = '        "cat /proc/self/xk-mapcount | head -1",\n'
if needle in s:
    s = s.replace(needle, needle + '        "cat /proc/self/xk-unmap-events | head -3",\n', 1)
dst.write_text(s, encoding="utf-8")
print("runner written", dst, "bytes", dst.stat().st_size)
