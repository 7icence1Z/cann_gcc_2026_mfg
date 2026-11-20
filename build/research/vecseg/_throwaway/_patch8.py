# -*- coding: utf-8 -*-
"""给 xcheck.py 加分组统计输出（SHIM.md 要引用计数）"""
import io

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()

old = """    print('')
    print('用例 %d 条，对拍组 %d 组，失败 %d 组' % (len(cases), len(groups), len(fails)))"""
new = """    print('')
    tally = {}
    for g in groups:
        tally[g] = tally.get(g, 0) + 1
    print('逐组统计（组名 = 该组用哪一列当参考）：')
    for g in sorted(tally):
        print('   %-18s %3d 组' % (g, tally[g]))
    print('')
    print('用例 %d 条，对拍组 %d 组，失败 %d 组' % (len(cases), len(groups), len(fails)))"""
assert old in s
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
