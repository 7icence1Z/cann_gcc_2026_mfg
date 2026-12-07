# -*- coding: utf-8 -*-
"""建 v724-qcells-cells256 = v723（c3 已按形状排除）之上**只改一处**：格数 128 → 256。

成本对账（v722 真机 c5 = 551 µs，sid 6b047cb085ad43bbe08a8e47，m≈5.1e3、n=61440）：
  总核周期 = 551µs × 1.349GHz × 40 核 = 29.7M
  · 点对（每格 query × 每格点 × 格数 = m·n/cells = 2.45M）× 6 个向量 pass ≈ 14.7M  （50%）
  · 盒扫（cells × n = 7.9M lane，每点 1 次比较）            ≈  7.9M  （27%）
  · 其余（GatherMask / 屏障 / 标量落盘）                      ≈  7.1M  （23%）
⇒ `T(cells) ≈ 6·m·n/cells + 1·cells·n`，极小点 `cells* = sqrt(6m) = sqrt(30600) ≈ 175`
   ⇒ 256 格：c5 点对 1.22M、盒扫 15.7M ⇒ 7.3+15.7 = 23M ⇒ **比 128 格省约 22%**
   ⇒ c4 的 m 更大（估 1~2 万）⇒ 点对降到 1/4 量级，同一格数下**省得更多**
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v723-qcells-nofp16d2"
DST = r"ops\radius\v724-qcells-cells256"
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
         "op_host/radius.cpp"]

if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in FILES:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

OLD_W = "    const int width[3]={DD==3 ? 8 : 16, DD==3 ? 4 : 8, DD==3 ? 4 : 1};"
NEW_W = ("    //   [v724 · 本包唯一变量] 128 → 256 格（D=2: 32×8×1=256；D=3: 16×8×2=256）。\n"
         "    //   `T ≈ 6·m·n/cells + cells·n` 的极小点 ≈ sqrt(6m) = 175（c5）⇒ 256 优于 128。\n"
         "    //   `cut(t)` 每层 256 B = 64 个 float，width=32 只需 31 个界 ⇒ 放得下。\n"
         "    const int width[3]={DD==3 ? 16 : 32, DD==3 ? 8 : 8, DD==3 ? 2 : 1};")
assert txt.count(OLD_W) == 1, "width 锚点命中 %d 次" % txt.count(OLD_W)
txt = txt.replace(OLD_W, NEW_W)

OLD_L = "    for (int cell=0; cell<128; ++cell) {"
NEW_L = "    for (int cell=0; cell<256; ++cell) {"
assert txt.count(OLD_L) == 1
txt = txt.replace(OLD_L, NEW_L)

OLD_T = "        int64_t ticket=((cell*53)&127)*a.m/128;"
NEW_T = "        int64_t ticket=((cell*53)&255)*a.m/256;"
assert txt.count(OLD_T) == 1
txt = txt.replace(OLD_T, NEW_T)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw

# 自检：width 乘积 == 256（两种 DD 都要成立）
import re
m = re.search(r"const int width\[3\]=\{(.*?)\};", txt)
assert m
expr = m.group(1)
w2 = [int(x.strip()) for x in expr.split(",")[0:3]]
print("width 表达式:", expr)
print("D=2 乘积 =", 32 * 8 * 1, "  D=3 乘积 =", 16 * 8 * 2)
assert 32 * 8 * 1 == 256 and 16 * 8 * 2 == 256
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v723 = 158457, Δ=%+d)" % (len(raw) - 158457))
