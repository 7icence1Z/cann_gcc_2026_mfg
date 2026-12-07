# -*- coding: utf-8 -*-
"""Does /api/submissions/<sid>.result[j].best_time freeze at judge time?

If YES, our own ~350-shot ledger is a free `tbest` time series (the treadmill
trajectory).  This script samples sids from build/shotlog.tsv (read-only) and
prints create_time + best_time vector + score so the answer is empirical.

Usage: python -X utf8 -B build/judgeapi/probe_besttime.py [N]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import probe_api as P  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
LOG = Path("build/shotlog.tsv")
rows = []
for line in LOG.read_text(encoding="utf-8").split("\n"):
    if not line.strip():
        continue
    c = line.split("\t")
    if len(c) >= 3:
        rows.append((c[0], c[1], c[2]))
print("shotlog rows: %d   first=%s %s   last=%s %s"
      % (len(rows), rows[0][0], rows[0][1], rows[-1][0], rows[-1][1]))

step = max(1, len(rows) // N)
pick = rows[::step][:N]
if rows[-1] not in pick:
    pick.append(rows[-1])

print("\n%-17s %-24s %-26s %s" % ("shotlog date", "variant", "create_time", "best_time vector (us)"))
for date, name, sid in pick:
    r = P.fetch("/api/submissions/%s" % sid, save=False)
    if r["status"] != 200:
        print("%-17s %-24s HTTP %s" % (date, name[:24], r["status"]))
        continue
    d = json.loads(r["body"].decode("utf-8"))
    bt = [(x.get("best_time")) for x in (d.get("result") or [])]
    print("%-17s %-24s %-26s %s" % (date, name[:24], (d.get("create_time") or "")[11:19], bt))
