# -*- coding: utf-8 -*-
# 补丁 8：把 nb 打进 [XB] SUM 行（解析器只认 SUM 行），并让 --verbose 之外的默认输出也带 nb。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8').read()

old = ('        fprintf(stderr, "[XB] SUM enter=%lld nq=%lld sum_len=%lld max_len=%lld '
       'sum_hits=%lld trunc=%lld single=%lld\\n",\n'
       '                e, nq, sl, mx, nh, tr, sg);')
new = ('        fprintf(stderr, "[XB] SUM enter=%lld nq=%lld sum_len=%lld max_len=%lld '
       'sum_hits=%lld trunc=%lld single=%lld nb=%lld\\n",\n'
       '                e, nq, sl, mx, nh, tr, sg, g_x_nb[0]);')
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
