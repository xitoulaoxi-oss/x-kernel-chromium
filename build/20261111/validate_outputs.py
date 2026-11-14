#!/usr/bin/env python3
"""Validate every JSON/JSONL emitted for the 2026-11-11 round."""
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
bad = []
for p in sorted(root.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        bad.append((str(p), str(exc)))
for p in sorted(root.rglob("*.jsonl")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        try:
            json.loads(line)
        except Exception as exc:
            bad.append(("%s:%d" % (p, i), str(exc)))
print("json_bad=", bad)
print("files=", len([p for p in root.rglob("*") if p.is_file()]))
for name in ("continue-20261111-t01", "continue-20261111-t02", "continue-20261111-t03"):
    d = root / name
    print(name, "files=", len([p for p in d.rglob("*") if p.is_file()]))
