# -*- coding: utf-8 -*-
"""把 v728 的注释压短，让整包相对 v727 的字节增量接近 0（§0.7.5「加代码是税」，只许纯常量/纯删除）。"""
import io, hashlib

p = r"ops\radius\v728-qcells-nc64\op_kernel\radius.cpp"
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

old = ("    //   [v728 · 本包唯一变量] 格数 **128 → 64**。v725（`6b048ac0…`）把 c4 抬到 256 格后\n"
       "    //   c4 `1134.773 → 1456.725`（+22%）⇒ 同一根旋钮的经验梯度指向**更少**：点扫描次数 ∝ 格数\n"
       "    //   （每格对全量 n 点做一遍盒筛），而精确阶段 ∝ 查询数 × 每查询候选数（格越大候选越多）。\n"
       "    //   当年 `cells* = sqrt(6m)` 给的 175/363 已被 v725 否掉 ⇒ 最优点只能实测。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n")
new = ("    //   [v728] 格数 128→64：v725 抬到 256 格时 c4 +22%（`6b048ac0…`）⇒ 旋钮梯度指向更少。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n")
assert txt.count(old) == 1
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v727 = 159945, Δ=%+d)" % (len(raw) - 159945))
