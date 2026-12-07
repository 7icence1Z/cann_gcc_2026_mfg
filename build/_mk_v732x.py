# -*- coding: utf-8 -*-
"""v732x-probe-nc80 = v732 之上只改一处：`armWorth` 跨两行判据 → true（强制进臂）。
否则价差门在 29 条用例上恒 false，80 格的新 ticket 公式与新宽度表 {5,4,4}/{16,5,1} 一行都不跑。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v732-qcells-nc80"
DST = r"ops\radius\v732x-probe-nc80"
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
new = "    bool armWorth = true;   // [v732x 探针] 强制进臂，只证语义\n"
assert txt.count(old) == 1
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw))
