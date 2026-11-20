#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch cann.aw4w.com monitor history for the Radius problem and dump per-team/per-case timings.

Writes only under build/solhunt/raw/.
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cann.aw4w.com/api"
CONTEST = "gcc_2026_mfg"
UA = "Mozilla/5.0 (compatible; cann-lab-hist/1.0)"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "build", "solhunt", "raw")


def get_json(url, retries=3, timeout=60):
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (i + 1))
    raise SystemExit("GET %s failed: %r" % (url, last))


def main():
    os.makedirs(RAW, exist_ok=True)
    mons_path = os.path.join(RAW, "monitors.json")
    if os.path.exists(mons_path):
        with io.open(mons_path, encoding="utf-8") as f:
            mon = json.load(f)["monitors"]
    else:
        mon = get_json(BASE + "/monitors")["monitors"]
    cand = [m for m in mon if str(m.get("problem", "")).lower() == "radius"]
    print("radius monitors:", [(c.get("id"), c.get("contest"), c.get("title")) for c in cand])
    m = [c for c in cand if c.get("contest") == CONTEST][0]
    mid = m["id"]
    print("using", mid)

    pages = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    seen, snaps, cursor = set(), [], None
    for pg in range(pages):
        u = BASE + "/monitors/%s/history" % mid + (("?cursor=" + str(cursor)) if cursor else "")
        h = get_json(u)
        got = h.get("snapshots", [])
        for s in got:
            if s["id"] not in seen:
                seen.add(s["id"])
                snaps.append(s)
        cursor = h.get("nextCursor")
        print("page", pg, "got", len(got), "total", len(snaps), "next", cursor)
        if not cursor or not got:
            break
    snaps.sort(key=lambda s: s["capturedAt"], reverse=True)
    out = os.path.join(RAW, "radius_history.json")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"monitor": m, "snapshots": snaps}, f, ensure_ascii=False)
    print("wrote", out, len(snaps))

    s0 = snaps[0]
    tcs = s0.get("testcases") or []
    labels = [t.get("label") or ("TP%d" % (i + 1)) for i, t in enumerate(tcs)]
    ids = [t["id"] for t in tcs]
    print("testcases:", list(zip(labels, ids, [t.get("tbest") for t in tcs])))
    rows = s0.get("rows", [])
    print("rows:", len(rows))

    best, order, statuses = {}, [], {}
    for s in snaps:
        for r in s.get("rows", []):
            name = r.get("name")
            if name not in statuses:
                statuses[name] = {}
                order.append(name)
            statuses[name][s["capturedAt"]] = r.get("status")
            for cid in ids:
                v = (r.get("times") or {}).get(cid)
                if v is None:
                    continue
                k = (name, cid)
                if k not in best or v < best[k]:
                    best[k] = v

    p = os.path.join(RAW, "radius_teams.tsv")
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("team\t" + "\t".join(labels) + "\tn_timed\n")
        for name in order:
            vals = [best.get((name, cid)) for cid in ids]
            f.write(str(name) + "\t" + "\t".join("" if v is None else ("%.3f" % v) for v in vals)
                    + "\t%d\n" % sum(1 for v in vals if v is not None))
    print("wrote", p)

    print("\n== per-team (best observed) ==")
    for name in order:
        vals = [best.get((name, cid)) for cid in ids]
        n = sum(1 for v in vals if v is not None)
        print("%-44s n=%d  " % (str(name)[:44], n)
              + " | ".join("%9s" % ("" if v is None else "%.3f" % v) for v in vals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
