#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针：抓 radius 的 monitor 全量历史快照，逐格还原 tbest 下降时间线。

来源 https://cann.aw4w.com/api/monitors/<id>/history（第三方只读观测站，2 分钟采样）。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cann.aw4w.com/api"
RADIUS_MON = "b5e16059-73cf-494b-bfa6-17a87472d9ea"
UA = {"User-Agent": "Mozilla/5.0 (compatible; cann-lab-hist/1.0)"}
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "research", "_tmp_hist", "radius_snaps.json")


def get(u, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(u, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("GET %s failed: %s" % (u, last))


def fetch(max_pages=80):
    seen, snaps, cursor, pages = set(), [], None, 0
    while pages < max_pages:
        u = "%s/monitors/%s/history" % (BASE, RADIUS_MON) + ("?cursor=%s" % cursor if cursor else "")
        h = get(u)
        pages += 1
        new = 0
        for s in h.get("snapshots", []):
            if s["id"] not in seen:
                seen.add(s["id"])
                snaps.append(s)
                new += 1
        cursor = h.get("nextCursor")
        print("  page %2d: +%-3d total=%-4d cursor=%s" % (pages, new, len(snaps), str(cursor)[:12]), file=sys.stderr)
        if not cursor or new == 0:
            break
    snaps.sort(key=lambda s: s["capturedAt"])
    return snaps


def fmt(ms):
    return time.strftime("%m-%d %H:%M", time.localtime(ms / 1000))


def main():
    snaps = fetch()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"monitorId": RADIUS_MON, "fetchedAt": int(time.time() * 1000), "snapshots": snaps},
                  f, ensure_ascii=False)
    print("\nsnapshots=%d  span %s .. %s" % (len(snaps), fmt(snaps[0]["capturedAt"]), fmt(snaps[-1]["capturedAt"])))
    tcs = snaps[-1]["testcases"]
    labels = [t.get("label") or ("TP%d" % (i + 1)) for i, t in enumerate(tcs)]
    print("cells:", labels)
    print()
    print("%-4s %-10s %-11s %-11s %-8s %-9s" % ("cell", "now_tbest", "set_at", "prev_best", "age_h", "n_drops"))
    for j, lb in enumerate(labels):
        prev = None
        drops = []          # (ts, old, new)
        for s in snaps:
            t = s["testcases"][j] if j < len(s["testcases"]) else {}
            v = t.get("tbest")
            if not v:
                continue
            if prev is None:
                prev = v
                continue
            if v < prev - 1e-9:
                drops.append((s["capturedAt"], prev, v))
                prev = v
        cur = prev
        now = snaps[-1]["capturedAt"]
        if drops:
            ts, old, new = drops[-1]
            age = (now - ts) / 3600000.0
            print("%-4s %-10.3f %-11s %-11s %-8.2f %-9d" % (lb, cur, fmt(ts), "%.3f" % old, age, len(drops)))
        else:
            print("%-4s %-10s %-11s %-11s %-8s %-9d" % (lb, cur, "-", "-", "-", 0))
    print()
    print("all drops (last 20 per cell):")
    for j, lb in enumerate(labels):
        prev, drops = None, []
        for s in snaps:
            t = s["testcases"][j] if j < len(s["testcases"]) else {}
            v = t.get("tbest")
            if not v:
                continue
            if prev is None:
                prev = v
                continue
            if v < prev - 1e-9:
                drops.append((s["capturedAt"], prev, v))
                prev = v
        print(" ", lb, "drops=%d" % len(drops))
        for ts, a, b in drops[-20:]:
            print("      %s  %.3f -> %.3f  (%.3fx)" % (fmt(ts), a, b, a / b))


if __name__ == "__main__":
    main()
