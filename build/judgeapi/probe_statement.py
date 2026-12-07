# -*- coding: utf-8 -*-
"""Print the `desc` (problem statement) of a saved problem JSON, and diff it
against data/statements.md to see whether the platform serves extra text.

Usage: python -X utf8 -B build/judgeapi/probe_statement.py [<problem.json>]
"""
import difflib
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
F = Path(sys.argv[1] if len(sys.argv) > 1 else
         "build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84.json")
d = json.loads(F.read_text(encoding="utf-8"))
desc = d.get("desc") or ""
print("== %s :: %s   desc len=%d ==" % (d.get("name"), d.get("title"), len(desc)))
print(desc)
sm = Path("data/statements.md")
if sm.exists():
    raw = sm.read_text(encoding="utf-8", errors="replace")
    print("\n== containment check vs data/statements.md ==")
    # normalise both to single spaces to test "is the API text already in the repo copy"
    norm = lambda s: " ".join(s.replace("\r", " ").split())
    nd, nr = norm(desc), norm(raw)
    print("  API desc length(norm)   = %d" % len(nd))
    print("  repo statements.md(norm)= %d" % len(nr))
    print("  API desc fully contained in repo file? %s" % (nd in nr))
    if nd not in nr:
        # find the longest common block to locate where they diverge
        sm2 = difflib.SequenceMatcher(None, nd, nr, autojunk=False)
        m = sm2.find_longest_match(0, len(nd), 0, len(nr))
        print("  first difference at API offset %d" % m.a if m.a else "  (differs at start)")
        print("  API  ...%s..." % nd[max(0, m.a - 60):m.a + 120])
    lines = [L for L in desc.split("\n") if L.strip()]
    print("  API desc non-empty lines = %d" % len(lines))
