# -*- coding: utf-8 -*-
"""v379 第十四轮瘦身：最后 34 B。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

R = [
    ('    uint32_t pnseg = 0u;   // [v379] 本批段数（跨块跨查询；冲刷归零）',
     '    uint32_t pnseg = 0u;   // [v379] 本批段数（冲刷归零）'),
    ('    // [v379] px0/px1 = 打包后的 (x-y)；pj = 下标*(DD*4)（同 `ix` 标度）；mta = 每段 {q,nbase,ofs}',
     '    // [v379] px0/px1 = 打包后的 (x-y)；pj = 下标*(DD*4)；mta = 每段 {q,nbase,ofs}'),
]
for a, b in R:
    assert t.count(a) == 1, ('miss', a[:50])
    t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched %d' % len(R))
