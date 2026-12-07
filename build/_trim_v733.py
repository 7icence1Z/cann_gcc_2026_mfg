# -*- coding: utf-8 -*-
"""压 v733 的注释（Δ 目标 ~+100 B）+ 建探针 v733x（armWorth = true）。"""
import io, os, shutil, hashlib

P = r"ops\radius\v733-qcells-win-all\op_kernel\radius.cpp"
txt = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in txt
old = ("        //   [v733] 窗口 8192→65536：`Group` 每调一次就扫一遍全部 n 点，而每格的查询只有 m/nc 条；\n"
       "        //   8192 只是 `u.rows`（8192 项累加器）的历史上限，并不约束张量（张量按 2048-slab 分配）。\n"
       "        //   c4 m≈22000 ⇒ 原 3 轮 = 240 遍点扫描；现 1 轮 = 80 遍。闸：a.m>65536 直接不进臂。\n")
new = ("        //   [v733] 窗口 8192→65536：`Group` 每调一次扫一遍全部 n 点；8192 只是 `u.rows` 的\n"
       "        //   历史上限（张量按 2048-slab 分配，与窗口无关）⇒ c4 的 3 轮 = 240 遍点扫描降到 80 遍。\n")
assert txt.count(old) == 1
io.open(P, "w", encoding="utf-8", newline="").write(txt.replace(old, new))
raw = io.open(P, "rb").read()
assert b"\r\n" not in raw
print("v733 md5 =", hashlib.md5(raw).hexdigest().upper(), " 字节 =", len(raw),
      "Δ=%+d" % (len(raw) - 160295))

# 探针
SRC, DST = r"ops\radius\v733-qcells-win-all", r"ops\radius\v733x-probe-win"
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)
p = os.path.join(DST, "op_kernel/radius.cpp")
t = io.open(p, encoding="utf-8", newline="").read()
old2 = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
        "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
new2 = "    bool armWorth = true;   // [v733x 探针] 强制进臂，只证语义\n"
assert t.count(old2) == 1
io.open(p, "w", encoding="utf-8", newline="").write(t.replace(old2, new2))
r = io.open(p, "rb").read()
assert b"\r\n" not in r
print("v733x md5 =", hashlib.md5(r).hexdigest().upper(), " 字节 =", len(r))
