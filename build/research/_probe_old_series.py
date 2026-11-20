#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 data/hist/tbest.json 缓存（只读）还原 radius 的 tbest 时间线（2026-11-09..11-16）。"""
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = os.path.join(ROOT, "data", "hist", "tbest.json")
mid = "b5e16059-73cf-494b-bfa6-17a87472d9ea"


def fmt(ms):
    return time.strftime("%m-%d %H:%M", time.localtime(ms / 1000))


d = json.load(open(P, encoding="utf-8"))
snaps = d["history"][mid]["snaps"]
snaps.sort(key=lambda s: s["capturedAt"])
print("cached snaps=%d  span %s .. %s" % (len(snaps), fmt(snaps[0]["capturedAt"]), fmt(snaps[-1]["capturedAt"])))
labels = [x["l"] for x in snaps[-1]["tc"]]
print("labels", labels)
cur = {}
for j, lb in enumerate(labels):
    prev = None
    drops = []
    first = None
    for s in snaps:
        tc = s["tc"]
        v = tc[j].get("v") if j < len(tc) else None
        if not v:
            continue
        if first is None:
            first = (s["capturedAt"], v)
        if prev is None:
            prev = v
            continue
        if v < prev - 1e-9:
            drops.append((s["capturedAt"], prev, v))
            prev = v
    cur[lb] = prev
    print()
    print("%s  first_seen %s = %.3f   final %.3f   drops=%d" % (
        lb, fmt(first[0]) if first else "-", first[1] if first else -1, prev or -1, len(drops)))
    for ts, a, b in drops:
        print("     %s  %.3f -> %.3f  (%.2fx)" % (fmt(ts), a, b, a / b))
print()
print("final tbest:", {k: round(v, 3) for k, v in cur.items() if v})
