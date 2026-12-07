# -*- coding: utf-8 -*-
"""v2220 audit step 3b -- READ-ONLY platform fetch, now with per-cell tbest.

GET /api/submissions/<sid> returns result[i] = {time, best_time, testcase_status,
precision_ratio}.  Storing best_time lets us (a) recompute each shot's score in its
own window and (b) detect "same-window baseline" comparisons without guessing.

Writes build/v2220_dropped_wins/_scan/plat2.json: {sid: {pkg, status, ts:[8],
best:[8], stat:[8], create}}
"""
import io
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
CACHE = os.path.join(OUT, "plat2.json")

import cannjudge as cj

SID = re.compile(r"\b6b[0-9a-f]{22}\b")
PKG = re.compile(r"^v(\d{3,4})")

cache = json.load(io.open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}

target = {}
for ln in io.open(os.path.join(ROOT, "build", "shots_pending.tsv"), encoding="utf-8").read().splitlines():
    p = ln.split("\t")
    if len(p) < 2:
        continue
    m = PKG.match(p[0])
    if not m or not (1950 <= int(m.group(1)) <= 2218):
        continue
    for x in p:
        if SID.fullmatch(x):
            target.setdefault(x, p[0])
            break

todo = [s for s in target if s not in cache]
print("target %d cached %d todo %d" % (len(target), len(cache), len(todo)))
ok = err = 0
for i, sid in enumerate(sorted(todo), 1):
    try:
        r = cj.request("GET", "/api/submissions/" + sid)
        res = r.get("result") or []
        cache[sid] = dict(
            pkg=target[sid], status=r.get("status"),
            create=r.get("create_time"),
            ts=[c.get("time") for c in res],
            best=[c.get("best_time") for c in res],
            stat=[c.get("testcase_status") for c in res],
            prec=[c.get("precision_ratio") for c in res])
        ok += 1
        print("  %-26s %s %s" % (target[sid], sid,
                                 ["%.2f" % x if isinstance(x, (int, float)) else "-" for x in cache[sid]["ts"]]))
    except Exception as e:                                    # noqa: BLE001
        err += 1
        print("  FAIL %s: %r" % (sid, e))
        time.sleep(2)
    if i % 10 == 0:
        json.dump(cache, io.open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    time.sleep(0.3)

json.dump(cache, io.open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
print("OK %d FAIL %d cache %d" % (ok, err, len(cache)))
