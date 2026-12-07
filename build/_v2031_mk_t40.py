# -*- coding: utf-8 -*-
"""把 build/v2028_csr_plana/test_csr40.py 适配到 v2031-big-leap（只改包名 / 输出目录）。"""
import io

src = 'build/v2028_csr_plana/test_csr40.py'
dst = 'build/v2031_big_leap/test_csr40.py'
s = io.open(src, encoding='utf-8').read()
before = s
s = s.replace("PKG = 'v2028-csr-plana'", "PKG = 'v2031-big-leap'")
s = s.replace('PKG = "v2028-csr-plana"', "PKG = 'v2031-big-leap'")
s = s.replace("v2028_csr_plana", "v2031_big_leap")
s = s.replace("v2028-csr-plana", "v2031-big-leap")
assert s != before
io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
# 报告关键行，确认替换点
lines = [l for l in s.split('\n') if 'PKG' in l or 'OUTD' in l or '_csr40' in l]
io.open('build/_v2031_t40head.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
print('ok', len(s))
