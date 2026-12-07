# -*- coding: utf-8 -*-
"""Print every `api(...)` call site from the saved SPA modules (read-only).

Usage: python -X utf8 -B build/judgeapi/probe_js3.py [dir] [needle]

Extracts the first line of each api(...) call argument so the full endpoint
surface of the web UI is visible in one place.
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = Path(sys.argv[1] if len(sys.argv) > 1 else "build/judgeapi/raw")
needle = sys.argv[2] if len(sys.argv) > 2 else ""
CALL = re.compile(r"\bapi\w*\(\s*`[^`]{1,200}`|'\s*/api[^']{0,200}'", re.S)
for f in sorted(d.glob("*.js")):
    s = f.read_text(encoding="utf-8", errors="replace")
    hits = []
    for m in re.finditer(r"\bapi(?:Json|Data)?\(", s):
        i = m.end()
        j = s.find(")", i)
        arg = s[i:min(j if j > 0 else i + 200, i + 220)].replace("\n", " ")
        arg = re.sub(r"\s+", " ", arg).strip()
        hits.append((m.group(0)[:-1], arg))
    if not hits:
        continue
    lines = []
    for fn, arg in hits:
        if needle and needle.lower() not in arg.lower():
            continue
        lines.append("  %-8s %s" % (fn, arg))
    if lines:
        print("\n### %s" % f.name)
        for L in lines:
            print(L)
