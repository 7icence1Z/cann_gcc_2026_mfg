# -*- coding: utf-8 -*-
"""建 v728-qcells-nc64 = v727 之上把空间格数 128 → 64（每维 width 减半）。

依据（全是判题机读数，不是模型）：
  · v725 把 c4 抬到 **256 格** ⇒ c4 `1134.773 → 1456.725`（**+22%**，窗口还更坏 5%）
  · v728 把 128 格再往下降 ⇒ 同一根旋钮的反方向。点扫描次数 ∝ 格数（每格对全量 n 点做一遍盒筛），
    而精确阶段的工作量 ∝ 查询数 × 每查询候选数（格越大候选越多）⇒ 两者对冲，**最优格数只能实测**。
  · 当年 `cells* = sqrt(6m)` 的模型给的 175/363 已被 v725 否掉（256 更差）⇒ 真最优点在 128 以下。

本包唯一变量：`const int nc = 128;` → `const int nc = 64;`（连带 width 表按 2 重新分配，每维仍 ≤ 16）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v727-cellmask64"
DST = r"ops\radius\v728-qcells-nc64"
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

old = ("    //   [v726] 格数固定 128：v725（`6b048ac0…`）把 c4 抬到 256 格后 c4 **1134.773 → 1456.725 µs**\n"
       "    //   （窗口还更坏 5%）⇒ 「盒扫 ∝ cells·n 翻倍」压过「点对 ∝ 6mn/cells 减半」⇒ 128 是这一档的顶点。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
       "    const int nc = 128;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=8; width[1]=4; width[2]=4; }\n"
       "    else         { width[0]=16; width[1]=8; width[2]=1; }")
new = ("    //   [v728 · 本包唯一变量] 格数 **128 → 64**。v725（`6b048ac0…`）把 c4 抬到 256 格后\n"
       "    //   c4 `1134.773 → 1456.725`（+22%）⇒ 同一根旋钮的经验梯度指向**更少**：点扫描次数 ∝ 格数\n"
       "    //   （每格对全量 n 点做一遍盒筛），而精确阶段 ∝ 查询数 × 每查询候选数（格越大候选越多）。\n"
       "    //   当年 `cells* = sqrt(6m)` 给的 175/363 已被 v725 否掉 ⇒ 最优点只能实测。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
       "    const int nc = 64;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=4; width[1]=4; width[2]=4; }\n"
       "    else         { width[0]=8; width[1]=8; width[2]=1; }")
assert txt.count(old) == 1, "格数锚点命中 %d 次" % txt.count(old)
txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v727 = 159945, Δ=%+d)" % (len(raw) - 159945))
for tok, want in [("const int nc = 64;", 1), ("const int nc = 128;", 0),
                  ("width[1]=4; width[2]=4; }", 1), ("width[1]=8; width[2]=1; }", 1)]:
    print("  %-30s %d (期望 %d)" % (tok, txt.count(tok), want))
