# -*- coding: utf-8 -*-
"""v1820 ARM 第二轮定点修补（幂等）：
  F1 二级压实读到的 C 尾部必须是毒偏移（否则拿上一桶的旧偏移 ⇒ 重复点 ⇒ 挤掉真命中）
  F2 点平面整条尾巴 [n, nsl) 一次毒化（保证 4·n 这个哨兵所指处一定是毒值）
  F3 采样 bbox 向外扩 10%（32 点采样必然低估真实范围 ⇒ 边缘桶被灌爆 ⇒ ovf）
  F4 cap1 由 n/16+160 改为 n/10（1.6× 平均桶载）
"""
import io
import sys

P = r'build\v1820_arm_patch.py'
REP = [
    # --- F4：桶容量 ---
    ("    const int64_t cap1 = (((n + NB1 - 1) / NB1) + 160 + 7) / 8 * 8;",
     "    const int64_t cap1 = ((n / 10) + 8 + 7) / 8 * 8;           // ≈1.6× 平均桶载 n/16"),
    # --- F3：采样范围外扩 10%（在退化保护之前做，退化保护仍然兜底）---
    ("    if (!(xmaxS > xminS)) { xmaxS = xminS + 1.0f; }        // 退化范围（全同值）⇒ 给非零宽度",
     "    {   // 32 点采样必然低估真实范围：以样本中点为心外扩到 1.10 倍，让真实点全落在桶内\n"
     "        const float c0s = 0.5f * (xminS + xmaxS);\n"
     "        const float w0s = xmaxS - xminS;\n"
     "        if (w0s > 0.0f) {\n"
     "            xminS = c0s - 0.55f * w0s;\n"
     "            xmaxS = c0s + 0.55f * w0s;\n"
     "        }\n"
     "    }\n"
     "    if (!(xmaxS > xminS)) { xmaxS = xminS + 1.0f; }        // 退化范围（全同值）⇒ 给非零宽度"),
    # --- F2：整条尾巴一次毒化 ---
    ("    // ===== 循环 2：一级分桶（16 桶 × 固定 cs 步长，桶内落位由标量计数器给）=====",
     "    Duplicate(Ax[n], POISON, (uint32_t)(nsl - n));   // 尾巴整段毒化：4·n 处必是毒值（F2）\n"
     "    Duplicate(Bx[n], POISON, (uint32_t)(nsl - n));\n"
     "    PipeBarrier<PIPE_V>();\n\n"
     "    // ===== 循环 2：一级分桶（16 桶 × 固定 cs 步长，桶内落位由标量计数器给）====="),
    # --- F1：二级压实前把 C 的尾部 64 槽写成本桶用不到的毒偏移 ---
    ("        int32_t sub[NB2];\n"
     "        for (int32_t j = 0; j < (int32_t)NB2; ++j) { sub[j] = 0; }",
     "        // C 的有效段只到 cnt1[b]；cal 会读到 ≥cnt1[b] 的 63 个槽 ⇒ 先写毒偏移（4·n 处是毒坐标），\n"
     "        // 否则读到的是上一桶的旧偏移 ⇒ 同一个点被放两次（重复点会挤掉真命中）。\n"
     "        {\n"
     "            const int32_t sent = (int32_t)(4 * n);\n"
     "            Duplicate(C[b * (int32_t)cs + mb], sent, (uint32_t)64);\n"
     "            PipeBarrier<PIPE_V>();\n"
     "        }\n"
     "        int32_t sub[NB2];\n"
     "        for (int32_t j = 0; j < (int32_t)NB2; ++j) { sub[j] = 0; }"),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'F1 毒偏移' in s or 'sent = (int32_t)(4 * n)' in s:
        print('already fixed')
        return 0
    for a, b in REP:
        n = s.count(a)
        if n != 1:
            print('anchor count %d for %r' % (n, a[:70]))
            return 1
        s = s.replace(a, b, 1)
    if b'\r\n' in s.encode('utf-8'):
        print('CRLF leaked')
        return 1
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
