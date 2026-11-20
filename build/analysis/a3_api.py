# -*- coding: utf-8 -*-
"""A3: 摸清 build/api 下 submission 详情 / ranking / me_overview 的结构。"""
import json, os, glob

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a3_api.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

def load(p):
    return json.load(open(p, encoding="utf-8"))

def shape(o, depth=0, maxdepth=3, name="root", maxkeys=8):
    pad = "  " * depth
    L = []
    if isinstance(o, dict):
        L.append(f"{pad}{name}: dict({len(o)}) keys={list(o.keys())[:maxkeys]}")
        if depth < maxdepth:
            for k in list(o.keys())[:maxkeys]:
                L += shape(o[k], depth + 1, maxdepth, k, maxkeys)
    elif isinstance(o, list):
        L.append(f"{pad}{name}: list({len(o)})")
        if o and depth < maxdepth:
            L += shape(o[0], depth + 1, maxdepth, name + "[0]", maxkeys)
    else:
        L.append(f"{pad}{name}: {type(o).__name__} = {repr(o)[:100]}")
    return L

FILES = [
    "p_api_submissions_6afae52e6bd0f9be37422ce2.json",
    "p_api_submissions_user_6ad62e95193e507d8e3d7dd7.json",
    "p_api_problems_6af1ca066bd0f9be379a6c84_ranking.json",
    "p_api_me_overview.json",
    "p_api_problems_6af1ca066bd0f9be379a6c84_testcases.json",
    "p_api_problems_6af1ca066bd0f9be379a6c84_package.json",
    "p_api_problems_6af1ca066bd0f9be379a6c84_case.json",
    "p_api_testcases_6af1ca066bd0f9be379a6c89.json",
]
OK = {}
for fn in FILES:
    p = os.path.join(ROOT, "build", "api", fn)
    P("=" * 110); P("FILE", fn, os.path.getsize(p)); P("=" * 110)
    try:
        d = load(p)
    except Exception as e:
        head = open(p, "rb").read(200)
        P("  LOAD FAIL:", type(e).__name__, str(e)[:120])
        P("  head:", head)
        P("")
        continue
    OK[fn] = d
    buf.extend(shape(d, 0, 3))
    P("")

# ranking 深挖
p = os.path.join(ROOT, "build", "api", "p_api_problems_6af1ca066bd0f9be379a6c84_ranking.json")
d = load(p)
P("=" * 110); P("ranking.json 完整顶层"); P("=" * 110)
P(json.dumps(d, ensure_ascii=False)[:1500])
P("")
def walk(o, path="", depth=0):
    if depth > 4: return
    if isinstance(o, dict):
        for k, v in o.items():
            walk(v, path + "/" + str(k), depth + 1)
    elif isinstance(o, list):
        P(f"{path}: list({len(o)})")
        if o:
            walk(o[0], path + "[0]", depth + 1)
    else:
        P(f"{path}: {type(o).__name__} {repr(o)[:80]}")
walk(d, "rank")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
