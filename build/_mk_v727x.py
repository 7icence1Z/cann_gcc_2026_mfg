# -*- coding: utf-8 -*-
"""探针（**永不发射**）：v727 改的是 `RadiusCellRows` 里的掩码合并，而价差门让臂在 29 用例上一条都不进
⇒ 直接跑 `_suite_vec.py v727-cellmask64` 得到 29/29 是**空证**（那几行根本没执行）。
把门强制为 true，让臂在 fullk8-d2-n4097 / fullk64-d3-n1025 / ign-d2-n1025 / ign-d3-n1025-f16 四条上真跑，
A 列（标量链）与 B 列（新 64 位掩码合并）逐字节对拍 ⇒ 直接验证「64 位字低半=cut(2w)、高半=cut(2w+1)」的位序假设。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v727-cellmask64"
DST = r"ops\radius\v727x-probe-mask64"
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
