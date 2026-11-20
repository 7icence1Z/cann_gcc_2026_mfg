#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local scan of data/hist/tbest.json: per-team per-case timings for the Radius problem.

Writes build/solhunt/raw/local_radius_teams.tsv and prints a summary.
Read-only w.r.t. everything except build/solhunt/.
"""
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "data", "hist", "tbest.json")
OUT = os.path.join(ROOT, "build", "solhunt", "raw")


def main():
    with io.open(SRC, encoding="utf-8") as f:
        d = json.load(f)
    mons = d["monitors"]
    hist = d["history"]

    # locate radius monitor
    mid = None
    for k, m in (mons.items() if isinstance(mons, dict) else []):
        if str(m.get("problem", "")).lower() == "radius":
            mid = k
            print("RADIUS monitor id:", k)
            print("keys:", sorted(m.keys()))
            for kk in ("problem", "problemNumber", "title", "id", "contest"):
                print(" ", kk, "=", repr(m.get(kk)))
    if mid is None:
        # monitors may be a list
        print("monitors type:", type(mons))
        print(json.dumps(mons, ensure_ascii=False)[:2000])
        return 2

    snaps = hist[mid]["snaps"]
    print("snaps:", len(snaps))
    s0 = snaps[0]
    print("snapshot keys:", sorted(s0.keys()))
    tcs = s0["testcases"]
    print("testcases:", [(t.get("label"), t.get("id"), t.get("tbest")) for t in tcs])
    rows = s0.get("rows", [])
    print("rows:", len(rows), "row keys:", sorted(rows[0].keys()) if rows else None)

    # status histogram
    from collections import Counter
    print("status counts:", Counter(r.get("status") for r in rows))

    # collect best (min) time per (team, case) across all snapshots; also status set
    best = {}
    stat = {}
    cases = [t["id"] for t in tcs]
    labels = [t.get("label") for t in tcs]
    first_seen = {}
    for s in snaps:
        ca = s.get("capturedAt")
        for r in s.get("rows", []):
            name = r.get("name")
            for cid in cases:
                v = (r.get("times") or {}).get(cid)
                if v is None:
                    continue
                k = (name, cid)
                if k not in best or v < best[k]:
                    best[k] = v
                if k not in first_seen:
                    first_seen[k] = ca
            for cid in cases:
                st = r.get("status")
                stat.setdefault(name, set()).add(st)

    # write tsv
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "local_radius_teams.tsv")
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("team\t" + "\t".join(str(l) for l in labels) + "\tn_cases\n")
        for name in sorted({k[0] for k in best}):
            vals = [best.get((name, cid)) for cid in cases]
            f.write(str(name) + "\t" + "\t".join("" if v is None else ("%.3f" % v) for v in vals)
                    + "\t" + str(sum(1 for v in vals if v is not None)) + "\n")
    print("wrote", p)

    # summary: teams with case2/3/4 timings
    print("\n== teams with >=3 timed cases ==")
    for name in sorted({k[0] for k in best}):
        vals = [best.get((name, cid)) for cid in cases]
        n = sum(1 for v in vals if v is not None)
        if n >= 3:
            print("%-40s" % str(name)[:40], "n=%d" % n,
                  " | ".join("" if v is None else "%.3f" % v for v in vals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
