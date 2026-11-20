# -*- coding: utf-8 -*-
"""A2b: 原始 dump 一个 radius snapshot 看看结构。"""
import json, os

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a2b_snap.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

d = json.load(open(os.path.join(ROOT, "data", "hist", "tbest.json"), encoding="utf-8"))
hist = d["history"]; mons = d["monitors"]
RAD = "b5e16059-73cf-494b-bfa6-17a87472d9ea"
snaps = hist[RAD]["snaps"]
P("n snaps:", len(snaps))
s = snaps[0]
P("keys:", sorted(s.keys()))
P("RAW snapshot[0] (first 6000 chars):")
P(json.dumps(s, ensure_ascii=False, indent=1)[:6000])
P("")
P("RAW snapshot[-1] (first 3000 chars):")
P(json.dumps(snaps[-1], ensure_ascii=False, indent=1)[:3000])
open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
