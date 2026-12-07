# -*- coding: utf-8 -*-
"""w1/w2 见证探针：回答「RadiusRunSegs 到底调了几次、两段区间重不重叠、哪个臂认领」。

w1（区间见证，不做真活）
  在 `RadiusRunSegs` 入口，每个核把自己那段写进 row0 的 [bid*8, bid*8+8)：
    [0]=s0.q0 [1]=s0.q1 [2]=s0.a0 [3]=s0.b0 [4]=s1.q0 [5]=s1.q1 [6]=s1.b1 [7]=a.n
  然后 return（真活全不做 ⇒ 没有别的写覆盖这些槽）。

w2（臂归属见证，不做真活）
  进 `RadiusGridScan` 第一行：o0[600+bid] += 1，然后 **return false**（掉到门控臂）；
  进 `RadiusVecGateScanHalf` 第一行：o0[700+bid] += 1，然后 return。
  ⇒ 每个核读到的两个计数就是「稠密臂被进过几次」与「fp16 门控臂被进过几次」。
  两个函数都在 `RadiusRunRange` 里、调用链在 Process 内 ⇒ GetBlockIdx() 可用。
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = "ops/radius/v592-bdknob/op_kernel/radius.cpp"
OUT = "build/_v549ab/probes"
src = io.open(BASE, encoding="utf-8").read()
os.makedirs(OUT, exist_ok=True)

A_SEGS = (
    "__aicore__ inline void RadiusRunSegs(const RadiusCoreArgs &a,\n"
    "                                     const RadiusSeg &s0, const RadiusSeg &s1) {\n"
)
I_SEGS = A_SEGS + (
    "    // [W1 · 见证] 每核只写自己 8 槽，然后不干真活 ⇒ 槽不会被覆盖。\n"
    "    {\n"
    "        const int64_t wb = static_cast<int64_t>(GetBlockIdx());\n"
    "        __gm__ int64_t *w = a.o0 + wb * 8;\n"
    "        w[0] = s0.q0; w[1] = s0.q1; w[2] = s0.a0; w[3] = s0.b0;\n"
    "        w[4] = s1.q0; w[5] = s1.q1; w[6] = s1.b1; w[7] = a.n;\n"
    "    }\n"
    "    return;\n"
)
assert src.count(A_SEGS) == 1, src.count(A_SEGS)

A_GRID = (
    "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
    "    // ===== [v431"
)
I_GRID = (
    "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
    "    // [W2 · 见证] 稠密臂被进过几次（每核独立槽），然后掉回门控臂。\n"
    "    {\n"
    "        const int64_t wb = static_cast<int64_t>(GetBlockIdx());\n"
    "        __gm__ int64_t *w = a.o0 + 600 + wb;\n"
    "        w[0] = w[0] + 1;\n"
    "    }\n"
    "    return false;\n"
    "    // ===== [v431"
)
assert src.count(A_GRID) == 1, src.count(A_GRID)

A_HALF = (
    "__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
    "                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
)
I_HALF = A_HALF + (
    "    // [W2 · 见证] fp16 门控臂被进过几次，然后立刻返回（不做真活）。\n"
    "    {\n"
    "        const int64_t wb = static_cast<int64_t>(GetBlockIdx());\n"
    "        __gm__ int64_t *w = a.o0 + 700 + wb;\n"
    "        w[0] = w[0] + 1;\n"
    "    }\n"
    "    return;\n"
)
assert src.count(A_HALF) == 1, src.count(A_HALF)

w1 = src.replace(A_SEGS, I_SEGS)
w2 = src.replace(A_GRID, I_GRID).replace(A_HALF, I_HALF)

import difflib

for name, text in (("w1", w1), ("w2", w2)):
    io.open(os.path.join(OUT, name + ".cpp"), "w", encoding="utf-8", newline="").write(text)
    d = [l for l in difflib.unified_diff(src.split("\n"), text.split("\n"), "base", name, n=0, lineterm="")]
    add = sum(1 for l in d if l.startswith("+") and not l.startswith("+++"))
    rm = sum(1 for l in d if l.startswith("-") and not l.startswith("---"))
    print("%s  %d B  md5=%s  +%d/-%d lines"
          % (name, len(text.encode("utf-8")),
             hashlib.md5(text.encode("utf-8")).hexdigest().upper(), add, rm))
