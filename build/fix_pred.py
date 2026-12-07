# -*- coding: utf-8 -*-
# 修正区间谓词：下界用 Mins(min(v-lo,0))，上界用 Maxs(max(v-hi,0))。
#   两者相加 == 0  <=>  v in [lo, hi]（一负一正，只有同时为 0 才和为 0，且浮点精确）。
#   原来下界也用 Maxs => 判据退化成 (v <= lo)，P2 常驻池错格/溢出、P3 查询错配。
import io
import re

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def fix(m):
    dst, src, lim, cnt = m.group(1), m.group(2), m.group(3), m.group(4)
    if lim.endswith('0'):                       # px0 / py0 / qx0 / qy0 / bx0 / by0 = 下界
        return 'Adds(%s, %s, -%s, %s); Mins(%s, %s, 0.0f, %s);' % (
            dst, src, lim, cnt, dst, dst, cnt)
    return m.group(0)


s2, n = re.subn(r'Adds\((\w+), (\w+), -(\w+), (\w+)\); Maxs\(\1, \1, 0\.0f, \4\);', fix, s)
print('谓词行数 %d' % n)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('%d -> %d B' % (len(s.encode()), len(s2.encode())))
