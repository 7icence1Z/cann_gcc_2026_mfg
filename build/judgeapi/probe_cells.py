# -*- coding: utf-8 -*-
"""Per-cell competitive picture from a saved ranking payload (local only).

Usage: python -X utf8 -B build/judgeapi/probe_cells.py [<ranking.json>] [--me TEAM]

For each of the 8 testcases prints:
  tbest, the fastest time actually visible in the 90 ranking rows, who holds it
  and when that submission was made, our own cell time and our multiple of tbest,
  our rank among the rows that reported a time, and the top-3 rows for that cell.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
args = sys.argv[1:]
F = Path("build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json")
if args and not args[0].startswith("--"):
    F = Path(args[0])
ME = "说的道理"
if "--me" in args:
    ME = args[args.index("--me") + 1]

d = json.loads(F.read_text(encoding="utf-8"))
rows = d["rows"]
TB = [float(t["tbest"]) for t in d["testcases"]]
n = len(TB)


def nm(r):
    return ((r.get("team") or {}).get("team_name")
            or (r.get("user") or {}).get("nickname") or "?")


def cells(r):
    out = []
    for j in range(n):
        rr = r.get("result") or []
        t = rr[j].get("time") if j < len(rr) else None
        out.append(float(t) if isinstance(t, (int, float)) and t > 0 else None)
    return out


mine = next((r for r in rows if nm(r) == ME), None)
print("ranking file : %s" % F.name)
print("rows         : %d   total=%s  fetched %s" % (len(rows), d.get("total"), d.get("current")))
print("me           : %s  rank=%s score=%s" % (ME, mine and mine.get("rank"), mine and mine.get("score")))

print("\n## per-cell")
print("  cell  %9s %9s %-14s %-11s %9s %8s %5s %8s" %
      ("tbest", "minRow", "holder", "holder_sub_at", "mine", "x/tbest", "rank", "median"))
for j in range(n):
    cand = [(c[j], r) for r in rows if (c := cells(r))[j] is not None]
    cand.sort(key=lambda x: x[0])
    best_t, best_r = cand[0]
    med = sorted(t for t, _ in cand)[len(cand) // 2]
    mt = cells(mine)[j] if mine else None
    rank = next((i + 1 for i, (t, r) in enumerate(cand) if nm(r) == ME), None)
    sub_at = ((best_r.get("submission") or {}).get("create_time") or "")[:19]
    print("  c%-3d %9.3f %9.3f %-14s %-11s %9s %8s %5s %8.1f"
          % (j + 1, TB[j], best_t, nm(best_r)[:14], sub_at,
             ("%.3f" % mt) if mt else "-",
             ("%.3f" % (mt / TB[j])) if mt else "-",
             rank or "-", med))

print("\n## top-3 rows per cell (time us)")
for j in range(n):
    cand = [(c[j], r) for r in rows if (c := cells(r))[j] is not None]
    cand.sort(key=lambda x: x[0])
    s = "  c%-3d tbest=%9.3f | " % (j + 1, TB[j])
    s += "  ".join("%s %.3f" % (nm(r)[:10], t) for t, r in cand[:3])
    print(s)

print("\n## how many rows report a time per cell")
print("  " + "  ".join("c%d:%d" % (j + 1, sum(1 for r in rows if cells(r)[j] is not None))
                       for j in range(n)))

print("\n## age of the row that holds each cell's fastest visible time (hours before snapshot)")
snap = max(float(0) for _ in ()) if False else None
import datetime
times = [r.get("submission", {}).get("create_time") for r in rows if r.get("submission")]
if times:
    tmax = max(datetime.datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S") for t in times if t)
    for j in range(n):
        cand = [(c[j], r) for r in rows if (c := cells(r))[j] is not None]
        if not cand:
            continue
        cand.sort(key=lambda x: x[0])
        r = cand[0][1]
        ts = (r.get("submission") or {}).get("create_time")
        try:
            age = (tmax - datetime.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")).total_seconds() / 3600.0
        except Exception:
            age = None
        print("  c%-3d holder=%-16s set_at=%s  age=%.1f h" %
              (j + 1, nm(r)[:16], ts, age if age is not None else -1))
print("  (age measured against the newest submission time visible in this ranking snapshot)")
