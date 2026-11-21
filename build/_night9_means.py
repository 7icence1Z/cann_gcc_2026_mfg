# -*- coding: utf-8 -*-
"""把 11-22 那 9 发全部按同一套 tbest 复算派生均分（给交接表用同一口径）。"""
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


def cells_of(v):
    """缓存里的逐格 µs（按 case 1..8 顺序）。"""
    out = []
    for c in v.get("cases", []):
        out.append(c.get("time_us"))
    return out


def mean_of(cs):
    s = 0.0
    for i, t in enumerate(cs):
        s += 100.0 / (1.0 + math.log(t / TB[i]) / math.log(1.5))
    return s / 8.0


SHOTS = [
    ("v511-f2cast", "6b01c0d2", "00:03:31"),
    ("v512-nb3008", "6b01c50d", "00:21:33"),
    ("v513-armprobe", "6b01c9e2", "00:42:10"),
    ("v514-wburst", "6b01d838", "01:43:20"),
    ("v518-f2merge2x", "6b01dcef", "02:03:27"),
    ("v519-ubref", "6b01e70d", "02:46:37"),
    ("v520-tab2x", "6b01f529", "03:46:49"),
    ("v528-nodup", "6b01ff8c", "04:31:07"),
    ("v530-allhit511", "6b020e2e", "05:33:33"),
]
rows = []
for name, sid, when in SHOTS:
    v = get(sid)
    if not v:
        print(name, "NO CACHE")
        continue
    cs = cells_of(v)
    if len(cs) != 8 or None in cs:
        print(name, "incomplete", cs)
        continue
    rows.append((name, when, mean_of(cs), ["%.3f" % x for x in cs]))

for name, when, m, cs in rows:
    print("%-16s %s  %.3f  [%s]" % (name, when, m, ", ".join(cs)))
print()
print("max = %.3f" % max(r[2] for r in rows))
