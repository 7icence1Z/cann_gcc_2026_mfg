# -*- coding: utf-8 -*-
"""探针（**永不发射**）：v726 的价差门在 29 用例上恒为 false（最大 m=4097、n=16385 ⇒ 判据 −1082），
于是 29/29 变成"臂根本没跑过也对拍"的空证。把门强制为 true，让臂重新在
fullk8-d2-n4097 / fullk64-d3-n1025 / ign-d2-n1025 / ign-d3-n1025-f16 四条用例上跑一遍，
确认 v726 里那 260 行臂与 v722/v723 逐字节同源、语义未被改动。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v726-qcells-costgate"
DST = r"ops\radius\v726x-probe-arm"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt
a = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
     "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;")
b = "    bool armWorth = true;   // [探针] 强制进臂"
assert txt.count(a) == 1
txt = txt.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("探针 md5 =", hashlib.md5(raw).hexdigest().upper(), " 字节 =", len(raw))
