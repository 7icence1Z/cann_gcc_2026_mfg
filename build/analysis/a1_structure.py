# -*- coding: utf-8 -*-
"""A1: 摸清 official_tbest.json / tbest.json / monitors.json / summary.json 的结构。"""
import json, os, io

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a1_structure.txt")

def shape(o, depth=0, maxdepth=3, name="root"):
    pad = "  " * depth
    lines = []
    if isinstance(o, dict):
        lines.append(f"{pad}{name}: dict({len(o)}) keys={list(o.keys())[:14]}")
        if depth < maxdepth:
            for k in list(o.keys())[:6]:
                lines += shape(o[k], depth + 1, maxdepth, name=k)
    elif isinstance(o, list):
        lines.append(f"{pad}{name}: list({len(o)})")
        if o and depth < maxdepth:
            lines += shape(o[0], depth + 1, maxdepth, name=name + "[0]")
    else:
        s = repr(o)
        lines.append(f"{pad}{name}: {type(o).__name__} = {s[:110]}")
    return lines

buf = []
def P(*a):
    buf.append(" ".join(str(x) for x in a))

for fn in ["official_tbest.json", "tbest.json", "monitors.json", "summary.json"]:
    p = os.path.join(ROOT, "data", "hist", fn)
    P("=" * 100)
    P("FILE", fn, os.path.getsize(p), "bytes")
    P("=" * 100)
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        P("  LOAD FAIL:", e)
        continue
    buf.extend(shape(d, 0, 3))
    P("")

# ---- official_tbest: 找 radius ----
p = os.path.join(ROOT, "data", "hist", "official_tbest.json")
d = json.load(open(p, encoding="utf-8"))
P("=" * 100); P("official_tbest.json  meta"); P("=" * 100)
P("keys:", list(d.keys()))
P("contest:", d.get("contest"), "fetchedAt:", d.get("fetchedAt"))
ps = d["problems"]
P("n problems:", len(ps))
for x in ps:
    P(f"  aw#{x.get('problemNumber')} {x.get('problem'):22s} pid={x.get('problemId')} "
      f"snaps={x.get('snapshots')} rows={x.get('rows')} capturedAt={x.get('capturedAt')} "
      f"covered_h={x.get('covered_h')} labels={x.get('labels')}")
P("")
rad = [x for x in ps if x.get("problem") == "radius"]
if rad:
    r = rad[0]
    P("-" * 100); P("radius 详细字段"); P("-" * 100)
    for k, v in r.items():
        if isinstance(v, (list, dict)):
            P(f"  {k}: {type(v).__name__}({len(v)}) -> {json.dumps(v, ensure_ascii=False)[:400]}")
        else:
            P(f"  {k}: {v}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
