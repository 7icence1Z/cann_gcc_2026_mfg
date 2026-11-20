# -*- coding: utf-8 -*-
"""A4: 看 data/rank_*.json 与 problem package(zip) 的内容。"""
import json, os, zipfile, io

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a4_rank_pkg.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

p = os.path.join(ROOT, "data", "rank_6af1ca066bd0f9be379a6c84.json")
d = json.load(open(p, encoding="utf-8"))
P("=" * 100); P("data/rank_6af1ca066bd0f9be379a6c84.json  keys:", list(d.keys()) if isinstance(d, dict) else type(d))
if isinstance(d, dict):
    for k, v in d.items():
        if isinstance(v, list):
            P(f"  {k}: list({len(v)})")
            if v and isinstance(v[0], dict):
                P("    elem keys:", list(v[0].keys()))
                P("    elem[0]:", json.dumps(v[0], ensure_ascii=False)[:900])
        elif isinstance(v, dict):
            P(f"  {k}: dict keys={list(v.keys())[:15]}")
        else:
            P(f"  {k}: {v!r}")
P("")

# package zip
pz = os.path.join(ROOT, "build", "api", "p_api_problems_6af1ca066bd0f9be379a6c84_package.json")
raw = open(pz, "rb").read()
P("=" * 100); P("package zip size", len(raw), "magic", raw[:4])
try:
    z = zipfile.ZipFile(io.BytesIO(raw))
    for name in z.namelist():
        info = z.getinfo(name)
        P(f"  {name}  {info.file_size}B")
    P("")
    for name in z.namelist():
        if name.endswith("/"):
            continue
        data = z.read(name)
        try:
            txt = data.decode("utf-8")
        except Exception:
            P(f"--- {name}: binary {len(data)}B ---")
            continue
        P(f"--- {name} ({len(data)}B) ---")
        P(txt[:6000])
        P("")
except Exception as e:
    P("ZIP FAIL", e)

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
