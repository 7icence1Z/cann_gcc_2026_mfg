# -*- coding: utf-8 -*-
"""Which ranking query params actually work: limit vs size vs page."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
for p in sorted(Path("build/judgeapi/raw").glob("*ranking*.json")):
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = d.get("rows") or []
    print("  %-62s total=%-3s pages=%-2s current=%-2s size=%-4s rows=%-3d first_rank=%s"
          % (p.name[-62:], d.get("total"), d.get("pages"), d.get("current"),
             d.get("size"), len(rows), rows[0].get("rank") if rows else "-"))
