# -*- coding: utf-8 -*-
"""v379 第十三轮瘦身：给 `qlim` 腾出 146 B。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

R = [
    # qlim 的两行注释压成行尾半个不变式
    ('     """            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐\n'
     '            // [v379] 批宽上限：128*Q <= nvu <= ntab ⇒ 冲刷里 ixs[lane] = 4*lane 恒有效\n'
     '            const uint32_t qlim = (nvu >= (uint32_t)NB) ? 16u : (uint32_t)(nvu >> 7);""", \'10 批宽\')',
     '     """            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐\n'
     '            const uint32_t qlim = (nvu >= (uint32_t)NB) ? 16u : (uint32_t)(nvu >> 7);  // 128*Q <= nvu <= ntab""", \'10 批宽\')'),
    # UB 槽位注释
    ('    // [v379] 批打包平板；只在 DD == 2 实体化 ⇒ D=3 的 ubEnd 逐字节不变（无布局税）',
     '    // [v379] 批打包平板；只在 DD == 2 实体化（D=3 的 ubEnd 不变）'),
    # 收尾冲刷注释
    ('        if (pnseg > 0u) { RP_FLUSH(); }   // [v379] 必须早于空槽收尾（尾段从 qct 读起点）',
     '        if (pnseg > 0u) { RP_FLUSH(); }   // [v379] 必须早于空槽收尾（尾段读 qct）'),
]

for a, b in R:
    assert t.count(a) == 1, ('miss', a[:60])
    t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched %d' % len(R))
