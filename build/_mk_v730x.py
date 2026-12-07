# -*- coding: utf-8 -*-
"""v730x-probe-chunk512 = v730 之上两处改动，**只为把 512 块路径真的压出来**（本包永不发射）：
  ① `armWorth` 跨两行判据 → true（否则价差门在 29 条用例上恒 false，臂一行都不跑）；
  ② `const int nc = 64` → `nc = 4`（width `{4,1,1}`）。

为什么②是必须的：29 条用例里最大的 m 只有 4097，64 格 ⇒ 每格 ~64 条查询，`nq ≤ 64` ⇒ 永远进不了
`nq > 128` 的分支，也就验不出「块 128→512」改得对不对。改成 4 格 ⇒ 每格 ~1024 条 ⇒ 自动切成两块
（1024 = 512 + 512）⇒ **多块循环 + 步长 d*512 全部被真跑**。A 列是逐查询标量链（与本包无关），
所以 A==B 仍然是对臂语义的硬验证，且与真实格数无关。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v730-qcells-chunk512"
DST = r"ops\radius\v730x-probe-chunk512"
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

edits = [
    ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
     "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n",
     "    bool armWorth = true;   // [v730x 探针] 强制进臂，只证语义\n"),
    ("    const int nc = 64;\n"
     "    int width[3];\n"
     "    if (DD == 3) { width[0]=4; width[1]=4; width[2]=4; }\n"
     "    else         { width[0]=8; width[1]=8; width[2]=1; }",
     "    const int nc = 4;   // [v730x 探针] 每格 ~1024 条查询 ⇒ 逼出 512 块的多块循环\n"
     "    int width[3];\n"
     "    if (DD == 3) { width[0]=2; width[1]=2; width[2]=1; }\n"
     "    else         { width[0]=4; width[1]=1; width[2]=1; }"),
]
for old, new in edits:
    assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
    txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw))
print("nc =", [ln.strip() for ln in txt.split("\n") if "const int nc" in ln])
