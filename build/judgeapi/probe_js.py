# -*- coding: utf-8 -*-
"""Extract path-like string literals from the SPA bundle (read-only).

Usage: python -X utf8 -B build/judgeapi/probe_js.py <file.js> [pattern]
Prints every quoted literal that looks like an API path or a route.
"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = sys.argv[1]
pat = sys.argv[2] if len(sys.argv) > 2 else r"api|/|submission|problem|rank|testcase|contest|user|team|score"
s = open(p, encoding="utf-8", errors="replace").read()
print("chars=%d lines=%d  pattern=%s" % (len(s), s.count("\n") + 1, pat))
lits = {}
for m in re.finditer(r"""([`'"])((?:(?!\1)[^\\]|\\.){2,140})\1""", s):
    v = m.group(2)
    if re.search(pat, v, re.I):
        lits[v] = lits.get(v, 0) + 1
for v in sorted(lits):
    print("%4d  %s" % (lits[v], v))
