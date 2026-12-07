# -*- coding: utf-8 -*-
"""Dump every scalar of the contest object verbatim, so REPORT.md quotes nothing
that is not actually in the payload."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.loads(Path("build/judgeapi/raw/api_contests_6aed4926a5348dcef5dd8d0c.json").read_text(encoding="utf-8"))
for k in sorted(d.keys()):
    v = d[k]
    if isinstance(v, (dict, list)):
        print("%-34s %s[%d]" % (k, type(v).__name__, len(v)))
    else:
        print("%-34s %s" % (k, json.dumps(v, ensure_ascii=False)))
