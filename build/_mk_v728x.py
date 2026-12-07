# -*- coding: utf-8 -*-
"""v728x-probe-nc64 = v728 之上把 armWorth 判据（跨两行）整体换成 true（唯一改动）。
价差门在 29 条用例上恒 false（最大 m=4097,n=16385 ⇒ 4097·0.109−1400−128 < 0），
所以直接跑 v728 的 29/29 只证明两条基线对拍，nc=64 的 width/cut/子格划分一行都没执行。"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v728-qcells-nc64"
DST = r"ops\radius\v728x-probe-nc64"
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

old = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
       "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
new = "    bool armWorth = true;   // [v728x 探针] 强制进臂，只证语义\n"
assert txt.count(old) == 1, "判据两行命中 %d 次" % txt.count(old)
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw))
