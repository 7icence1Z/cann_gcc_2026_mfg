# -*- coding: utf-8 -*-
"""v2551-c6tail: from v2523-c4dbl, delete the two per-query UB scalar reads that
c6 provably never consumes (its two consumers are both gated off when nm0 >= nu).

Nothing else changes: no lane count, no barrier count, no UB layout, no new buffer.
"""
import os
import shutil
import sys

SRC = r"ops\radius\v2523-c4dbl"
DST = r"ops\radius\v2551-c6tail"
KER = os.path.join(DST, "op_kernel", "radius.cpp")

assert DST.endswith("v2551-c6tail")
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

with open(os.path.join(SRC, "op_kernel", "radius.cpp"), "r",
          encoding="utf-8", newline="") as f:
    src = f.read()
assert "\r\n" not in src and "\r" not in src
lines_before = src.count("\n")

OLD = (
    "            const float yy0 = yi.GetValue((uint32_t)(qq * DD));\n"
    "            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));\n"
)
NEW = (
    "            //   ===== [v2551 · 唯一变量] 省掉 c6 一次性都不用的 2 次 UB 标量读 =====\n"
    "            //   `yy0/yy1` 只有两个消费者：L3359/L3363 的 `rg` 快路（门 `nm0 == 0`）与\n"
    "            //   L3404/L3408 的 `u0` 慢路（门 `nm0 < nu && h0 < kk32`）。两者都不成立时\n"
    "            //   它们是**纯浪费**。c6 档 `nm0 = 4`（阶梯已扫满 4 个 512 块 = nu）⇒ 两门\n"
    "            //   全假 ⇒ 每查询白读 2 次 UB（价 7.4 cycle/次）。守卫条件与两个门的并集\n"
    "            //   逐字对应，因此语义严格等价（不读的值原本就无人使用）。\n"
    "            const bool needYY = (nm0 == 0) || ((nm0 < nu) && (h0 < kk32));\n"
    "            float yy0 = 0.0f;\n"
    "            float yy1 = 0.0f;\n"
    "            if (needYY) {\n"
    "                yy0 = yi.GetValue((uint32_t)(qq * DD));\n"
    "                yy1 = yi.GetValue((uint32_t)(qq * DD + 1));\n"
    "            }\n"
)
assert src.count(OLD) == 1, "anchor not unique: %d" % src.count(OLD)
src = src.replace(OLD, NEW)

assert "\r" not in src
assert not [c for c in src if ord(c) < 0x20 and c not in "\n\t"]
assert "\ufffd" not in src

with open(KER, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)

print("lines %d -> %d  bytes -> %d" % (lines_before, src.count("\n"),
                                       len(src.encode("utf-8"))))
