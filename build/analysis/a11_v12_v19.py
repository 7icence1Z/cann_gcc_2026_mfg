# -*- coding: utf-8 -*-
"""A11: v12 vs v19 逐文件对比（v19 的 kernel md5 == v12，但真机读数不同）。"""
import os, hashlib, difflib

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a11_v12_v19.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

def rd(p):
    return open(p, encoding="utf-8").read().replace("\r\n", "\n")

FILES = ["op_host/radius.cpp", "op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "CMakeLists.txt", "op_host/CMakeLists.txt",
         "op_kernel/CMakeLists.txt"]
A, B = "v12", "v19"
P("=" * 100)
P(f"{A} vs {B}：上传的 4 个文件 + CMake")
P("=" * 100)
for f in FILES:
    pa, pb = os.path.join(ROOT, "ops", "radius", A, f), os.path.join(ROOT, "ops", "radius", B, f)
    if not (os.path.exists(pa) and os.path.exists(pb)):
        P(f"  {f:34s} 缺失")
        continue
    a, b = rd(pa), rd(pb)
    ha, hb = hashlib.md5(a.encode()).hexdigest(), hashlib.md5(b.encode()).hexdigest()
    same = "SAME" if ha == hb else "DIFF"
    P(f"  {f:34s} A={len(a):6d}B {ha[:12]}  B={len(b):6d}B {hb[:12]}  {same}")

P("")
P("=" * 100)
P("差异内容（只列 diff，最多 40 行/文件）")
P("=" * 100)
for f in FILES:
    pa, pb = os.path.join(ROOT, "ops", "radius", A, f), os.path.join(ROOT, "ops", "radius", B, f)
    if not (os.path.exists(pa) and os.path.exists(pb)):
        continue
    a, b = rd(pa).splitlines(keepends=True), rd(pb).splitlines(keepends=True)
    d = list(difflib.unified_diff(a, b, fromfile=f"{A}/{f}", tofile=f"{B}/{f}", n=2))
    if not d:
        continue
    P("")
    P("--- " + f + " ---")
    for line in d[:40]:
        buf.append(line.rstrip("\n"))
    if len(d) > 40:
        P(f"    ...(共 {len(d)} 行 diff，略)")

P("")
P("=" * 100)
P("提交体里内嵌的源码 vs 仓库 v19/v12（验证『上传的就是这两份之一』）")
P("=" * 100)
import json
d = json.load(open(os.path.join(ROOT, "build", "api", "p_api_submissions_6afae52e6bd0f9be37422ce2.json"), encoding="utf-8"))
for field, rel in [("kernel_cpp", "op_kernel/radius.cpp"), ("host_cpp", "op_host/radius.cpp"),
                   ("tiling_h", "op_kernel/radius_tiling.h"), ("tiling_key_cpp", "op_kernel/tiling_key_radius.h")]:
    s = (d.get(field) or "").replace("\r\n", "\n")
    hs = hashlib.md5(s.encode()).hexdigest()
    for v in ("v12", "v19"):
        p = os.path.join(ROOT, "ops", "radius", v, rel)
        if not os.path.exists(p):
            continue
        r = rd(p)
        P(f"  {field:16s} sub={len(s):6d}B {hs[:12]}  {v}={len(r):6d}B "
          f"{hashlib.md5(r.encode()).hexdigest()[:12]}  {'MATCH' if hs == hashlib.md5(r.encode()).hexdigest() else ''}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
