# -*- coding: utf-8 -*-
"""同刻 tbest 下，把今晚几发的逐格 µs 放在一起比（含派生均分）。"""
import io
import json
import math

TB = [5.600, 4.640, 35.377, 103.879, 74.778, 58.321, 5.947, 4.947]

d = json.load(io.open("build/shots_cache.json", encoding="utf-8"))


def get(sid):
    for k, v in d.items():
        if k.startswith(sid):
            return v
    return None


def mean_of(cells):
    s = 0.0
    for i, t in enumerate(cells):
        r = t / TB[i]
        s += 100.0 / (1.0 + math.log(r) / math.log(1.5))
    return s / 8.0


shots = [
    ("v511-f2cast", "6b01c0d2"),
    ("v512-nb3008", "6b01c50d"),
    ("v518-f2merge2x", "6b01dcef"),
    ("v519-ubref", "6b01e70d"),
    ("v520-tab2x", "6b01f529"),
    ("v528-nodup", "6b01ff8c"),
]

ref = None
for name, sid in shots:
    v = get(sid)
    if not v:
        print(name, "NO CACHE")
        continue
    cells = [c.get("time_us") for c in v["cases"]]
    ok = all(isinstance(c, (int, float)) for c in cells)
    if not ok:
        print(name, "incomplete", cells)
        continue
    m = mean_of(cells)
    if ref is None:
        ref = cells
    diffs = ["%+.2f%%" % ((cells[i] / ref[i] - 1.0) * 100.0) for i in range(8)]
    print("%-14s mean=%.3f  cells=%s" % (name, m, " ".join("%.3f" % c for c in cells)))
    print("%-14s            vs v511: %s" % ("", " ".join(diffs)))
