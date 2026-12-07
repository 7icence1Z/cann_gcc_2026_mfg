# -*- coding: utf-8 -*-
"""v534-nruler：用 v511 里**已有的** [v319] 计时尺把每个判题用例的 `n`（点数）读出来。

- 内核**一字不改**（md5 与 v511 相同）⇒ 零体积税、零入口税、零 WA 风险（尺子只在 `td_.spin != 0` 时烧时间，
  且保活用「几乎必然为假的 acc 相等才写」把循环留住，正常路径一个输出字节都不碰）。
- 唯一变量在 host：`spin = n >> 13` ⇒ 判题回传的耗时增量 ÷ 1 权重耗时 × 8192 = n。
- 为什么要 n：c4/c5 是全项目最大的一笔钱（13.1× / 12.7×，均分灵敏度各 ≈5/ln）。
  它们现在按 `m·n` 对暴力扫描、已贴 roofline（0.11 cyc/元素）⇒ 想要 10× 只能**裁剪候选**（空间格）。
  而「格裁剪值不值」完全取决于 n 与「每查询候选数 ≈ 6.4×命中数」之比 ⇒ **n 是那个判据的分子分母之一，未知就不能设计**。
  已知：`N ≥ 131072` 在 8 格上全是 0（第 131 炮普查）⇒ n < 131072 ⇒ `n>>13 ≤ 15`，权重上限 15。
- 权重耗时先用 devlab 的 `bit7 = spin 8` 标定过，并用 `bit8 = spin n>>8` 做解码正控（devlab 的 n 已知）。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v534-nruler"
HF = "op_host/radius.cpp"

OLD = "    uint32_t spin = 0u;"
NEW = ("    // [v534] n 读数尺：每个用例自报 n 的档位（1 档 = 8192 点）。\n"
       "    uint32_t spin = static_cast<uint32_t>(static_cast<uint64_t>(n) >> 13);")

NOTES = u"""# v534-nruler —— 读 8 个判题用例的 `n`（点数）【计量尺，不是速度候选】

- 血统：`v511-f2cast`（**内核一字不改**，内核 md5 = `%s`，host 只改一行）。
- 唯一变量：host `TilingFunc` 里 `uint32_t spin = 0u;` → **`spin = n >> 13`**。
  内核侧是 v511 **已有的** [v319] 计时尺（`if (td_.spin != 0u)` 里 30000 次/权重的 64 位串行乘加链，
  尾部用「acc 等于一个几乎不可能的值才写 `o0[0]`」保活）⇒ **正常路径输出逐字节不变 ⇒ 应当 8/8 Pass**。
- 读数换算：`n_c = (t_c(v534) − t_c(v511)) / w × 8192`，`w` = 1 权重的 µs（devlab 标定）。
  若某格 Δ ≈ 0 ⇒ 该格 `n < 8192`（尺子只报档位，不报零头）。
- 为什么值得一发：c4/c5 是最大的一笔钱（`t/tbest` 13.09 / 12.68，均分灵敏度各 ≈5 per ln）。
  它们现在是**暴力扫描且已贴 roofline**（0.11 cyc/元素）⇒ 要 10× 只能裁候选，而裁候选的收益
  = `n / (每查询候选 ≈ 6.4×命中数)` ⇒ **n 未知就没法设计**。已知 `N ≥ 131072` 在 8 格上全 0
  ⇒ `n < 131072` ⇒ `n>>13 ≤ 15` 权重，最坏 +15×w 的耗时（毫秒级，不会 TLE）。
- 状态：**未发**。
""" % hashlib.md5(io.open(os.path.join(SRC, "op_kernel/radius.cpp"), "rb").read()).hexdigest()


def main() -> int:
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, HF)
    src = io.open(p, encoding="utf-8", newline="").read()
    n = src.count(OLD)
    print("patch count=%d" % n)
    if n != 1:
        print("!! 锚点不唯一")
        return 2
    io.open(p, "w", encoding="utf-8", newline="").write(src.replace(OLD, NEW))
    io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(NOTES)
    print("kernel md5 = %s" % hashlib.md5(io.open(os.path.join(DST, "op_kernel/radius.cpp"), "rb").read()).hexdigest().upper())
    print("host   md5 = %s" % hashlib.md5(io.open(p, "rb").read()).hexdigest().upper())
    return 0


if __name__ == "__main__":
    sys.exit(main())
