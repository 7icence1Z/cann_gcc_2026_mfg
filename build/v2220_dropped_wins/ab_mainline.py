# -*- coding: utf-8 -*-
"""v2220 audit step 5 -- same-window normalised A/B against the mainline.

The judge window drifts several % per hour on the us cells, so a raw cross-shot
comparison invents wins.  Here the mainline itself is used as the clock: the four
submitted mainline shots

    v2188 (12:10) -> v2192 (13:58) -> v2202 (16:10) -> v2217 (19:23)

give, per cell, a piecewise-linear "mainline us(t)" curve.  Any other shot is then
scored as pct deviation from that curve *at its own timestamp*; inside the bracket
this removes first-order window drift, and outside it the row is marked EXT.

Only cells whose testcase_status == Pass are used (a WA/RE time is not a speed
data point, AGENTS 5.6).
"""
import io
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
P = json.load(io.open(os.path.join(OUT, "plat2.json"), encoding="utf-8"))
CELL = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]
MS = {2, 3, 4, 5}                     # c3..c6 are the ms cells
NOISE = [0.05, 0.18, None, None, None, None, 0.05, 0.05]   # us; None -> use 0.5 %

ANCH = ["v2188-c3-bulkarm", "v2192-ms-tail3del", "v2202-c5-cidfold", "v2217-c4c5-ignlane"]


def ts(s):
    # 2026-12-02T04:10:53.498Z -> minutes since 2026-12-01T00:00Z
    d, t = s.split("T")
    day = int(d[-2:])
    hh, mm, ss = t.rstrip("Z").split(":")
    return (day - 1) * 1440 + int(hh) * 60 + int(mm) + float(ss) / 60.0


shots = []
for sid, r in P.items():
    if len(r["ts"]) != 8:
        continue
    t = ts(r["create"])
    ok = all(r["stat"][i] == "Pass" and isinstance(r["ts"][i], (int, float)) for i in range(8))
    shots.append(dict(sid=sid, pkg=r["pkg"], t=t, create=r["create"], ts=r["ts"],
                      best=r["best"], ok=ok, stat=r["stat"]))
shots.sort(key=lambda s: s["t"])

anch = {}
for name in ANCH:
    c = [s for s in shots if s["pkg"] == name]
    c.sort(key=lambda s: s["t"])
    anch[name] = c[-1]

# mainline curve per cell: list of (t, us) from the anchors that Passed that cell
curve = []
for c in range(8):
    pts = [(anch[n]["t"], anch[n]["ts"][c]) for n in ANCH
           if isinstance(anch[n]["ts"][c], (int, float)) and anch[n]["stat"][c] == "Pass"]
    pts.sort()
    curve.append(pts)


def base(c, t):
    pts = curve[c]
    if not pts:
        return None, False
    if t <= pts[0][0]:
        return pts[0][1], t < pts[0][0]
    if t >= pts[-1][0]:
        return pts[-1][1], t > pts[-1][0]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0), False
    return None, True


rows = []
for s in shots:
    dev, ext = [], False
    for c in range(8):
        b, ex = base(c, s["t"])
        if s["stat"][c] != "Pass" or not isinstance(s["ts"][c], (int, float)) or b is None:
            dev.append(None)
            continue
        ext = ext or ex
        dev.append((s["ts"][c] - b) / b * 100.0)
    rows.append((s, dev, ext))

# only same-window rows are admissible evidence
print("%-26s %-6s %s" % ("pkg", "verdict", "pct vs interpolated mainline   (neg = faster)"))
print("-" * 118)
keep = []
for s, dev, ext in rows:
    if not s["ok"]:
        continue
    if any(x is not None and x < 0 for x in dev):
        keep.append((s, dev, ext))
keep.sort(key=lambda r: min(x for x in r[1] if x is not None))
for s, dev, ext in keep:
    tag = "EXT" if ext else "in "
    print("%-26s %s %s" % (s["pkg"][:26], tag,
                           " ".join("%+6.2f%%" % x if x is not None else "    -  " for x in dev)))

with io.open(os.path.join(OUT, "ab_vs_mainline.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("pkg\tsid\tcreate\text\t" + "\t".join("%s_pct" % c for c in CELL) + "\n")
    for s, dev, ext in rows:
        f.write("%s\t%s\t%s\t%d\t%s\n" % (
            s["pkg"], s["sid"], s["create"], 1 if ext else 0,
            "\t".join("%.2f" % x if x is not None else "" for x in dev)))
print("\nrows %d -> %s" % (len(rows), os.path.join(OUT, "ab_vs_mainline.tsv")))
