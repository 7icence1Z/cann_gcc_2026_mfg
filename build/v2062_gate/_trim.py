#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2062 内核 helper 的注释瘦身（只删注释，不动一行代码语义）。"""
import io

P = "ops/radius/v2062-csr-prefix/op_kernel/radius.cpp"
t = io.open(P, encoding="utf-8", newline="").read()
before = len(t.encode("utf-8"))

PAIRS = [
    ("// [v2062] 阶段 3 的两条 O(C) 标量前缀循环 -> Hillis-Steele 偏移视图向量前缀和。\n"
     "//   `src`/`pre` 都是**精确整数**浮点（入场门已收 `n <= 2^23`）⇒ `Cast(CAST_ROUND)` 与出厂 `(int32_t)(x+0.5f)` 逐位相同。\n"
     "//   `s = 1,2,4` 落点非 32 B 对齐 ⇒ `Gather` 平移（哨兵 `A[c8] = 0`）；`s >= 8` 天然对齐，但必须乒乓防原地重叠。\n",
     "// [v2062] 阶段 3 的两条 O(C) 标量前缀循环 -> Hillis-Steele 偏移视图坐标扫描（`s=1,2,4` 走 `Gather`，`s>=8` 乒乓）。\n"
     "//   `src`/`pre` 是精确整数浮点（入场门收 `n <= 2^23`）⇒ `Cast(CAST_ROUND)` 与出厂 `(int32_t)(x+0.5f)` 逐位相同。\n"),
    ("    LocalTensor<float> A = u.ppx, B = u.ppy, E = u.ppz;                    // 乒乓 + 中转\n",
     "    LocalTensor<float> A = u.ppx, B = u.ppy, E = u.ppz;   // 乒乓 + 中转\n"),
    ("    Duplicate(A, 0.0f, n8 + 8u);                        // 含哨兵 A[c8] = 0\n",
     "    Duplicate(A, 0.0f, n8 + 8u);\n"),
    ("    for (int32_t sp = 8; sp < c8; sp <<= 1) {           // 倍长造坡道\n",
     "    for (int32_t sp = 8; sp < c8; sp <<= 1) {   // 倍长造坡道\n"),
    ("    for (int32_t s = 1; s <= 4; s <<= 1) {              // 段内 8 lane\n",
     "    for (int32_t s = 1; s <= 4; s <<= 1) {   // 段内 8 lane\n"),
    ("    for (int32_t s = 8; s < c8; s <<= 1) {              // 段间：乒乓\n",
     "    for (int32_t s = 8; s < c8; s <<= 1) {   // 段间：乒乓\n"),
    ("    Sub(E, A, src, n8);                                 // 含项 -> 不含项\n",
     "    Sub(E, A, src, n8);\n"),
    ("    PipeBarrier<PIPE_ALL>();                            // S 写坡道 -> V 读\n",
     "    PipeBarrier<PIPE_ALL>();   // S 写坡道 -> V 读\n"),
    ("        PipeBarrier<PIPE_ALL>();                        // S 改下标 -> V `Gather`\n",
     "        PipeBarrier<PIPE_ALL>();   // S 改下标 -> V `Gather`\n"),
    ("    PipeBarrier<PIPE_ALL>();                            // V 写 A -> S 读表尾\n",
     "    PipeBarrier<PIPE_ALL>();   // V 写 A -> S 读表尾\n"),
]
for old, new in PAIRS:
    assert old in t, "锚点没找到: %r" % (old[:60],)
    t = t.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="").write(t)
print("kernel %d -> %d (delta %+d)" % (before, len(t.encode("utf-8")),
                                       len(t.encode("utf-8")) - before))
