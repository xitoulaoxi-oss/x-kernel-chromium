#!/usr/bin/env python3
"""Rough static sanity check for an uncompiled C probe (not a compiler)."""
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
code = []
i = 0
while i < len(s):
    if s[i] == '"':
        i += 1
        while i < len(s) and s[i] != '"':
            if s[i] == "\\":
                i += 1
            i += 1
        i += 1
    elif s.startswith("//", i):
        j = s.find("\n", i)
        i = len(s) if j < 0 else j + 1
    elif s.startswith("/*", i):
        j = s.find("*/", i)
        i = len(s) if j < 0 else j + 2
    else:
        code.append(s[i])
        i += 1
t = "".join(code)
out = {
    "path": str(p),
    "bytes": p.stat().st_size,
    "lines": s.count("\n") + 1,
    "brace_balance": t.count("{") - t.count("}"),
    "paren_balance": t.count("(") - t.count(")"),
    "placeholder_markers": s.count("placeholder") + s.count("(char[128])"),
    "status": "NOT_COMPILED_ROUGH_CHECK_ONLY",
}
out["rough_ok"] = (out["brace_balance"] == 0 and out["paren_balance"] == 0
                   and out["placeholder_markers"] == 0)
pathlib.Path(sys.argv[2]).write_text(
    __import__("json").dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(__import__("json").dumps(out, ensure_ascii=False))
