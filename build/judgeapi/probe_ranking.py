# -*- coding: utf-8 -*-
"""Analyse a saved /api/problems/<pid>/ranking payload (read-only, local).

Usage: python -X utf8 -B build/judgeapi/probe_ranking.py [<ranking.json>]

Prints:
  * every key of `testcases[i]` and `rows[i]` / `rows[i].result[j]`
  * the per-testcase tbest vector
  * per-testcase distribution of row times (min / rank1 / our row / how many rows
    reported a time at all)  -> answers "how far is the leader from tbest"
  * the rows sorted by score, with per-cell us
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
F = Path(sys.argv[1] if len(sys.argv) > 1 else
         "build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json")
d = json.loads(F.read_text(encoding="utf-8"))
rows = d.get("rows") or []
tcs = d.get("testcases") or []
print("file        = %s" % F)
print("total=%s pages=%s current=%s size=%s rows=%d total_testcase_count=%s visible_tc(n/a)=%s"
      % (d.get("total"), d.get("pages"), d.get("current"), d.get("size"), len(rows),
         d.get("total_testcase_count"), len(tcs)))

print("\n## testcases[i] keys")
for i, t in enumerate(tcs, 1):
    print("  tc%-2d %s" % (i, json.dumps(t, ensure_ascii=False, sort_keys=True)))

print("\n## rows[i] keys (first row)")
if rows:
    print("  " + ", ".join(sorted(rows[0].keys())))
    rr = rows[0].get("result") or []
    if rr:
        print("  result[j] keys: " + ", ".join(sorted(rr[0].keys())))

TB = [float(t.get("tbest") or 0) for t in tcs]
print("\n## tbest vector (from testcases[i].tbest)")
print("  " + "  ".join("%.3f" % v for v in TB))

# per-cell collection
n = len(tcs)
cols = [[] for _ in range(n)]
for r in rows:
    for j, c in enumerate(r.get("result") or []):
        if j >= n:
            continue
        t = c.get("time")
        if isinstance(t, (int, float)) and t > 0:
            cols[j].append((float(t), r))

print("\n## per-cell time distribution over the %d ranking rows" % len(rows))
print("  %-4s %10s %10s %10s %10s %6s %10s" %
      ("cell", "tbest", "min(row)", "rank1", "median", "n", "min/tbest"))
for j in range(n):
    v = sorted(x[0] for x in cols[j])
    if not v:
        print("  c%-3d %10.3f %10s" % (j + 1, TB[j], "-"))
        continue
    med = v[len(v) // 2]
    print("  c%-3d %10.3f %10.3f %10.3f %10.3f %6d %10.3f"
          % (j + 1, TB[j], v[0], v[0], med, len(v), (v[0] / TB[j]) if TB[j] else 0))

print("\n## top-15 rows by score, per-cell us")
hdr = "  %3s %-22s %8s %6s " % ("#", "team/user", "score", "n")
hdr += " ".join("%8s" % ("c%d" % (j + 1)) for j in range(n))
print(hdr)
for r in rows[:15]:
    nm = ((r.get("team") or {}).get("team_name")
          or (r.get("user") or {}).get("nickname") or "")
    cells = []
    for j in range(n):
        t = None
        rr = r.get("result") or []
        if j < len(rr):
            t = rr[j].get("time")
        cells.append("%8.3f" % float(t) if isinstance(t, (int, float)) and t > 0 else "%8s" % "-")
    print("  %3s %-22s %8s %6d %s"
          % (r.get("rank"), nm[:22], r.get("score"), len(r.get("result") or []), " ".join(cells)))

print("\n## testcase_status vocabulary seen")
vocab = {}
for r in rows:
    for c in r.get("result") or []:
        vocab[c.get("testcase_status")] = vocab.get(c.get("testcase_status"), 0) + 1
print("  " + json.dumps(vocab, ensure_ascii=False))
print("\n## row.status vocabulary")
vocab = {}
for r in rows:
    vocab[r.get("status")] = vocab.get(r.get("status"), 0) + 1
print("  " + json.dumps(vocab, ensure_ascii=False))
print("\n## distinct result[j].type")
vocab = {}
for r in rows:
    for c in r.get("result") or []:
        vocab[c.get("type")] = vocab.get(c.get("type"), 0) + 1
print("  " + json.dumps(vocab, ensure_ascii=False))
