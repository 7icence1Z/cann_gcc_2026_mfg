# -*- coding: utf-8 -*-
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
data = json.loads((ROOT / "build" / "shots_cache.json").read_text(encoding="utf-8"))
c1 = []
for sid, rec in data.items():
    cases = rec.get("cases") or []
    if not cases:
        continue
    c = cases[0]
    p = c.get("prec")
    if p is None or c.get("status") == "Skipped":
        continue
    if abs(p - 1.0) < 1e-12:
        continue
    c1.append((rec.get("variant"), c.get("status"), p))
c1.sort(key=lambda r: r[2])
print("non-1.0 case1 rows:", len(c1))
for d in (4800, 2400, 1600, 800, 3200, 9600):
    bad = [v for v, s, p in c1 if abs(p * d - round(p * d)) > 1e-6]
    print("D=%5d  bad=%d %s" % (d, len(bad), bad))
for v, s, p in c1:
    print("%-20s %-14s %.10f  x4800=%s" % (v, s, p, p * 4800))
