# -*- coding: utf-8 -*-
"""v2220 audit step 4 -- per-cell record / A-class detector.

Reads _scan/plat2.json (109 shots, each with time[8] and the tbest[8] *as of that
submission*) and answers three questions:

  Q1  For every cell c1..c8: what is the all-time low inside v1950..v2217, which
      package holds it, and does v2217 already hold it?
  Q2  Which packages beat v2217 on >=1 cell but were never merged / were reverted?
  Q3  What is each shot's own-window score (mean of 8 cell scores) so "overall
      score too low" can be checked per shot rather than from prose?

Writes _scan/records.md and _scan/shots_scored.tsv
"""
import io
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
P = json.load(io.open(os.path.join(OUT, "plat2.json"), encoding="utf-8"))
LN15 = math.log(1.5)

# mainline ancestry of v2217 (from NOTES 链 lines)
MAIN = ["v2217-c4c5-ignlane", "v2202-c5-cidfold", "v2192-ms-tail3del",
        "v2188-c3-bulkarm", "v2177-s5-tail3del", "v2136-c2-thin-unlock",
        "v2125-us4-c8unlock-div32", "v2116-t29-combo", "v2102-c3-csr-unlock"]


def score(t, tb):
    if not t or not tb or t <= 0:
        return None
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


shots = []
for sid, r in P.items():
    ts, best, stat = r["ts"], r["best"], r["stat"]
    if len(ts) != 8:
        continue
    sc = [score(t, b) for t, b in zip(ts, best)]
    ok = [s for s in sc if s is not None]
    shots.append(dict(sid=sid, pkg=r["pkg"], create=r["create"] or "",
                      ts=ts, best=best, stat=stat, sc=sc,
                      mean=sum(ok) / len(ok) if ok else None,
                      npass=sum(1 for s in stat if s == "Pass")))
shots.sort(key=lambda s: s["create"])

with io.open(os.path.join(OUT, "shots_scored.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("create\tpkg\tsid\tnpass\tmean\tscore_c1..c8\tus_c1..c8\n")
    for s in shots:
        f.write("%s\t%s\t%s\t%d\t%s\t%s\t%s\n" % (
            s["create"], s["pkg"], s["sid"], s["npass"],
            "%.2f" % s["mean"] if s["mean"] else "-",
            " ".join("%.1f" % x if x else "-" for x in s["sc"]),
            " ".join("%.2f" % x if isinstance(x, (int, float)) else "-" for x in s["ts"])))

# ---- Q1 per-cell records ---------------------------------------------------
lines = ["# per-cell all-time low in v1950..v2217 (own-window score in brackets)", ""]
lines.append("| cell | best us | package | when | v2217 us | v2217 better? |")
lines.append("|---|---:|---|---|---:|:--|")
v2217 = next(s for s in shots if s["pkg"] == "v2217-c4c5-ignlane")
for c in range(8):
    cand = [s for s in shots if isinstance(s["ts"][c], (int, float))]
    w = min(cand, key=lambda s: s["ts"][c])
    mine = v2217["ts"][c]
    lines.append("| c%d | %.3f | `%s` | %s | %.3f | %s |" % (
        c + 1, w["ts"][c], w["pkg"], w["create"][:16], mine,
        "HOLDS" if abs(w["ts"][c] - mine) < 1e-9 else
        ("**%+.3f behind**" % (mine - w["ts"][c]))))

lines += ["", "## top-3 per cell", ""]
for c in range(8):
    cand = sorted([s for s in shots if isinstance(s["ts"][c], (int, float))],
                  key=lambda s: s["ts"][c])[:3]
    lines.append("**c%d** " % (c + 1) + " / ".join(
        "%.3f `%s`" % (s["ts"][c], s["pkg"]) for s in cand))

# ---- Q2 beat v2217 on some cell, not in mainline ---------------------------
lines += ["", "## packages beating v2217 on >=1 cell (and not in its ancestry)", "",
          "| package | cells beaten (v2217 - pkg) | overall mean | in ancestry |",
          "|---|---|---:|:--|"]
for s in shots:
    if s["pkg"] in MAIN or s["pkg"] == v2217["pkg"]:
        continue
    wins = []
    for c in range(8):
        a, b = s["ts"][c], v2217["ts"][c]
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a < b - 1e-9:
            wins.append("c%d %+.3f" % (c + 1, b - a))
    if wins:
        lines.append("| `%s` | %s | %s | no |" % (
            s["pkg"], ", ".join(wins),
            "%.2f" % s["mean"] if s["mean"] else "-"))

with io.open(os.path.join(OUT, "records.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")

print("\n".join(lines[:40]))
print("...")
print("shots", len(shots), "->", os.path.join(OUT, "records.md"))
