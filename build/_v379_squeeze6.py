# -*- coding: utf-8 -*-
"""v379 第六轮瘦身：只压注释，凑出最后 ~200 B。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

R = []
R.append((
    '    // [v379] 批打包平板；只在 DD == 2 实体化 ⇒ D=3 的 ubEnd 逐字节不变（无布局税）',
    '    // [v379] 批打包平板；只在 DD == 2 实体化 ⇒ D=3 的 ubEnd 逐字节不变（无布局税）'))
R.append((
    '    // [v379] px0/px1 = 打包后的 (x-y)；pj = 块内下标*(DD*4)（同 `ix` 标度）；mta = 每段 {q,nbase,ofs}',
    '    // [v379] px0/px1 = 打包后的 (x-y)；pj = 下标*(DD*4)（同 `ix` 标度）；mta = 每段 {q,nbase,ofs}'))
R.append((
    '    // [v379] 表值由 e 改为 4e（同一循环，零新增造表开销）：基链读点改成 `>> 2`，语义不变；\n'
    '    //   打包路径直接拿它当 `Gather` 的**字节偏移**（指向 fp32 的 c0 平面）⇒ 不必另造一张表。',
    '    // [v379] 值改 4e（同一循环，零新增开销）：基链改读 `>> 2`；打包路径直接当 `Gather` 的字节偏移用。'))

for a, b in R:
    assert t.count(a) == 1, ('miss', a[:50])
    t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched %d' % len(R))
