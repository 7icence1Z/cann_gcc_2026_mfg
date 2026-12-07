# -*- coding: utf-8 -*-
"""Harvest every URL-ish literal from saved SPA JS modules (read-only).

Usage: python -X utf8 -B build/judgeapi/probe_js2.py [dir]

Prints, per file, all string/template literals that start with '/' (API paths
and routes) plus every `api(...)`-style call argument.
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = Path(sys.argv[1] if len(sys.argv) > 1 else "build/judgeapi/raw")
LIT = re.compile(r"""([`'"])((?:(?!\1)[^\\\n]|\\.){1,160})\1""")
CALL = re.compile(r"\b(?:api|apiFetch|request|http|get|post|del|put)\(\s*([`'\"])([^`'\"]{1,160})\1")

allp = {}
for f in sorted(d.glob("*.js")):
    s = f.read_text(encoding="utf-8", errors="replace")
    hits = set()
    for m in LIT.finditer(s):
        v = m.group(2)
        if v.startswith("/") and len(v) > 2:
            hits.add(v)
    for m in CALL.finditer(s):
        hits.add("<call> " + m.group(2))
    if not hits:
        continue
    print("\n### %s (%d B)" % (f.name, len(s)))
    for v in sorted(hits):
        print("   " + v)
        allp[v] = allp.get(v, 0) + 1

print("\n\n### unique API-ish paths across all modules (count)")
for v, c in sorted(allp.items(), key=lambda kv: (-kv[1], kv[0])):
    if "/api/" in v or v.startswith("/api") or v.startswith("<call>"):
        print("%4d  %s" % (c, v))
