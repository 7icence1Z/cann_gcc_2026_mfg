# -*- coding: utf-8 -*-
"""v2220 audit step 3 -- READ-ONLY platform fetch of per-cell readings.

Uses tools/cannjudge.py's own `request()` (GET /api/submissions/<sid>); it does NOT
submit, does NOT touch the quota, and writes only into build/v2220_dropped_wins/_scan/.

Caches everything in plat_cache.json: {sid: {pkg, status, cells:[8], fetched}}.
"""
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
CACHE = os.path.join(OUT, "plat_cache.json")

import re
import cannjudge as cj

SID = re.compile(r"\b6b[0-9a-f]{22}\b")
PKG = re.compile(r"^v(\d{3,4})")

cache = {}
if os.path.exists(CACHE):
    cache = json.load(io.open(CACHE, encoding="utf-8"))

target = {}
for ln in io.open(os.path.join(ROOT, "build", "shots_pending.tsv"), encoding="utf-8").read().splitlines():
    p = ln.split("\t")
    if len(p) < 2:
        continue
    name = p[0]
    m = PKG.match(name)
    if not m or not (1950 <= int(m.group(1)) <= 2218):
        continue
    for x in p:
        if SID.fullmatch(x):
            target.setdefault(x, name)
            break

todo = [s for s in target if s not in cache]
print("target sids %d ; cached %d ; todo %d" % (len(target), len(cache), len(todo)))

ok = err = 0
for i, sid in enumerate(sorted(todo), 1):
    try:
        r = cj.request("GET", "/api/submissions/" + sid)
        cases = r.get("cases") or r.get("data", {}).get("cases") or []
        if not cases and isinstance(r.get("data"), dict):
            cases = r["data"].get("cases") or []
        cells, stat = [], []
        for c in cases:
            cells.append(c.get("time_us"))
            stat.append(c.get("status"))
        cache[sid] = dict(pkg=target[sid], status=r.get("status") or r.get("verdict"),
                          cells=cells, cstat=stat,
                          fetched=time.strftime("%Y-%m-%dT%H:%M:%S"))
        ok += 1
        print("  %-28s %s %s" % (target[sid], sid, cells))
    except Exception as e:                                    # noqa: BLE001
        err += 1
        print("  FAIL %s %s: %r" % (target[sid], sid, e))
        time.sleep(2.0)
    if i % 10 == 0:
        json.dump(cache, io.open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    time.sleep(0.35)

json.dump(cache, io.open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("OK %d / FAIL %d / cache %d -> %s" % (ok, err, len(cache), CACHE))
