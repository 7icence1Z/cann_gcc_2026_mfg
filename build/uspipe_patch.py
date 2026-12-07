# -*- coding: utf-8 -*-
"""v2360-uspipe 补丁生成器：把 `RadiusSmallDirect` 的 D=3 解交错 Gather×3 换成 GatherMask×3。
唯一变量（精确到行）：血统 v2335-us4-fma 的 op_kernel/radius.cpp
  A. L2392 之后插入掩码落点 oM3（死区 oIXF 内，uEnd 不变）
  B. 张量声明区插入 LocalTensor<uint32_t> m3
  C. L2478-2481 造表种子：删 ixs.SetValue，加 3 平面 × 24 字周期 3 掩码种子
  D. L2503 删 ixs 倍长；L2506 之后加掩码倍长 24→48→96→192
  E. L2554-2556 Gather×3 → GatherMask×3
  F. 入场门加 D=3 的 3*n <= 4096 守卫（fail-closed，四格 n<=448 不受影响）
"""
import sys, io, hashlib, os

SRC = 'ops/radius/v2335-us4-fma/op_kernel/radius.cpp'
DST = 'ops/radius/v2360-uspipe/op_kernel/radius.cpp'

text = io.open(SRC, encoding='utf-8', newline='').read()
assert '\r' not in text, 'source must be LF-only'

def rep(old, new, cnt=1):
    global text
    n = text.count(old)
    assert n == cnt, 'anchor count %d != %d for %r' % (n, cnt, old[:60])
    text = text.replace(old, new, cnt)

# ---------- A. 掩码落点 ----------
old = "    constexpr uint32_t oIXB  = oIXF + 8192u;\n"
new = ("    constexpr uint32_t oIXB  = oIXF + 8192u;\n"
       "    //   ===== [v2360 · 唯一变量] D=3 解交错 `Gather`×3 -> `GatherMask`×3 的周期 3 掩码落点 =====\n"
       "    //   `oIXF`/`oIXB` 在 `RadiusSmallDirect` 体内**零引用**（只用于算 `oYDC`）=> 16 KB 死区\n"
       "    //   3 平面 x 192 字 = 2304 B，32 B 对齐，不抬 `uEnd`。\n"
       "    constexpr uint32_t oM3   = oIXF + 384u;\n"
       "    static_assert((oM3 & 31u) == 0u, \"v2360: oM3 必须 32 B 对齐\");\n"
       "    static_assert(oM3 + 3u * 768u <= oIXB + 8192u, \"v2360: 掩码不得越过 oYDC\");\n")
rep(old, new)

# ---------- B. 张量 ----------
old = "    LocalTensor<float>    ixf  (TPosition::VECCALC, oIXI,  NB);\n"
assert text.count(old) == 1, text.count(old)
new = (old +
       "    //   [v2360] 周期 3 掩码位流：p 平面占 [p*192, p*192+192) 字，bit j set <=> (j % 3 == p)\n"
       "    LocalTensor<uint32_t> m3(TPosition::VECCALC, oM3, 576u);\n")
rep(old, new)

# ---------- C. 种子 ----------
old = ("    const int32_t st = (int32_t)(DD * 4);\n"
       "    for (int32_t j = 0; j < 8; ++j) {\n"
       "        if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }\n"
       "        ixf.SetValue((uint32_t)j, (float)j);\n"
       "    }\n")
new = ("    const int32_t st = (int32_t)(DD * 4);\n"
       "    (void)st;                                            // [v2360] ixs 已死，st 仅供残留引用\n"
       "    for (int32_t j = 0; j < 8; ++j) {\n"
       "        ixf.SetValue((uint32_t)j, (float)j);\n"
       "    }\n"
       "    //   [v2360] 周期 3 掩码种子：24 字（24 % 3 == 0 且 24*4 = 96 B = 3 个 32 B）=> 可整块倍长\n"
       "    //   mw[k] 为 bit 序列 (32k + b) % 3 == 0 的词；平面 p 用 mw[(k + p) % 3]\n"
       "    if constexpr (DD == 3) {\n"
       "        const uint32_t mw[3] = {0x49249249u, 0x92492492u, 0x24924924u};\n"
       "        for (int32_t p = 0; p < 3; ++p) {\n"
       "            for (int32_t k = 0; k < 24; ++k) {\n"
       "                m3.SetValue((uint32_t)(p * 192 + k), mw[(uint32_t)((k + p) % 3)]);\n"
       "            }\n"
       "        }\n"
       "    }\n")
rep(old, new)

# ---------- D. 倍长 ----------
old = "        if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }\n"
rep(old, "")

old = "    SetFlag<HardEvent::MTE2_V>(0);\n    WaitFlag<HardEvent::MTE2_V>(0);\n"
new = ("    //   [v2360] 掩码倍长 24 -> 48 -> 96 -> 192 字（步长全是 8 字的整数倍 => 32 B 落盘）\n"
       "    if constexpr (DD == 3) {\n"
       "        LocalTensor<int32_t> mi = m3.template ReinterpretCast<int32_t>();\n"
       "        for (int32_t p = 0; p < 3; ++p) {\n"
       "            const uint32_t base = (uint32_t)(p * 192);\n"
       "            for (uint32_t w = 24u; w < 192u; w <<= 1) {\n"
       "                Adds(mi[base + w], mi[base], (int32_t)0, (int32_t)w);\n"
       "                PipeBarrier<PIPE_V>();\n"
       "            }\n"
       "        }\n"
       "    }\n"
       + old)
rep(old, new)

# ---------- E. Gather -> GatherMask ----------
old = ("        Gather(c0, raw, ix, 0u, nvu);\n"
       "        Gather(c1, raw, ix, 4u, nvu);\n"
       "        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n"
       "        PipeBarrier<PIPE_V>();\n")
new = ("        //   [v2360] D=3 解交错换成 3 遍 GatherMask：掩码位流即「位置 === p (mod 3)」，\n"
       "        //   源 lane 数 3*nvu，压缩后正好 nvu 个 = 该平面。Gather 1.19 cycle/lane\n"
       "        //   (FACTS 49.1) vs GatherMask 32 element/cycle (FACTS 39)。\n"
       "        const uint32_t nd3 = nvu * (uint32_t)DD;\n"
       "        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();\n"
       "        uint64_t sv3 = 0;\n"
       "        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI,\n"
       "                   m3.template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);\n"
       "        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,\n"
       "                   m3[192].template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);\n"
       "        if (DD == 3) {\n"
       "            GatherMask(c2.template ReinterpretCast<int32_t>(), rawI,\n"
       "                       m3[384].template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);\n"
       "        }\n"
       "        PipeBarrier<PIPE_V>();\n")
rep(old, new)

# ---------- F. 撤销：不加 3*n 守卫 ----------
#   实验（2026-12-04）：n>1365（bn20 场景，nd3 最大 6144）下，正确掩码的 outsum 与血统**逐位相同**
#   ⇒ `GatherMask` 的元素数是"迭代次数"的来源，不是硬上限（`FACTS §49.2` 一手页：每次迭代 256 B、
#   用户自定义掩码连续消耗）⇒ 不需要 fail-closed 守卫，也不许因守卫把包变成 no-op（`v1290` 的坑）。


assert '\r' not in text
out = io.open(DST, 'w', encoding='utf-8', newline='\n')
out.write(text)
out.close()
raw = io.open(DST, 'rb').read()
assert b'\r' not in raw, 'CRLF leaked'
print('[ok] wrote %s  %d B  md5=%s' % (DST, len(raw), hashlib.md5(raw).hexdigest()))
ctrl = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
print('[ok] ctrl chars:', ctrl)
