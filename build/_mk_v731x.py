# -*- coding: utf-8 -*-
"""v731x-probe-ncfromm = v731 之上两处改动，**只为把路径压满**（本包永不发射）：
  ① `armWorth` 跨两行判据 → true（否则价差门在 29 条用例上恒 false，臂一行都不跑）；
  ② `nc` 的推导（`int nc = 16; while…`）+ 静态宽度表 → 固定 `nc = 4`、width `{2,2,1}`/`{4,1,1}`。

为什么②必要：29 条用例 m ≤ 4097 ⇒ v731 的规则一律给 nc=16 ⇒ 每格 ~256 条查询，`nq ≤ 256`，
`nq > 512` 的多块循环（块 512 ⇒ 1024 条要切两块）**永远跑不到**。改成 4 格 ⇒ 每格 ~1024 条 ⇒ 真切成两块，
多块循环 + 步长 `d*512` + `counts` 满容量都被执行。A 列是逐查询标量链，与格数无关，A==B 仍是硬验证。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v731-qcells-ncfromm"
DST = r"ops\radius\v731x-probe-ncfromm"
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
     "    bool armWorth = true;   // [v731x 探针] 强制进臂，只证语义\n"),
    ("    int nc = 16;\n"
     "    while ((int64_t)nc * 512 < a.m && nc < 128) { nc *= 2; }\n"
     "    int lg = 0;\n"
     "    for (int t = nc; t > 16; t >>= 1) { ++lg; }\n",
     "    int nc = 4;   // [v731x 探针] 每格 ~1024 条查询 ⇒ 逼出 512 块的多块循环\n"
     "    int lg = 0;\n"),
    ("    const int *wt = WT[DD == 3 ? 1 : 0][lg];\n",
     "    static const int WT4[2][3] = {{4,1,1},{2,2,1}};\n"
     "    const int *wt = WT4[DD == 3 ? 1 : 0];\n"),
]
for old, new in edits:
    assert txt.count(old) == 1, "锚点命中 %d 次：%r" % (txt.count(old), old[:50])
    txt = txt.replace(old, new)

# lg 已无用但保留（置 0），避免未用变量告警
txt = txt.replace("    int lg = 0;\n", "    (void)0;\n", 1)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw))
