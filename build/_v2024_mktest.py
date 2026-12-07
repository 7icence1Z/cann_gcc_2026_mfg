# -*- coding: utf-8 -*-
"""把 build/v2022_c2direct/test_c2_bx.py 复制成 v2024 专用副本（不改冻结区原文件）：
   PKG   : v2022-c2direct -> v2024-c2direct-clean
   PARENT: v2019-c2logn-us4clean -> v2022-c2direct   （P 列改指本包的父包 ⇒ PB==0 证明回退对 c2 惰性）
   同时复制 drvE.cpp（入口级驱动）。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, 'build', 'v2022_c2direct')
D = os.path.join(ROOT, 'build', 'v2024_c2direct_clean')
os.makedirs(D, exist_ok=True)

shutil.copyfile(os.path.join(S, 'drvE.cpp'), os.path.join(D, 'drvE.cpp'))

t = io.open(os.path.join(S, 'test_c2_bx.py'), encoding='utf-8', newline='').read()
assert t.count("PKG = 'v2022-c2direct'") == 1
assert t.count("PARENT = 'v2019-c2logn-us4clean'") == 1
t = t.replace("PKG = 'v2022-c2direct'", "PKG = 'v2024-c2direct-clean'")
t = t.replace("PARENT = 'v2019-c2logn-us4clean'", "PARENT = 'v2022-c2direct'")
t = t.replace('build\\\\v2022_c2direct\\\\test_c2_bx.py',
              'build\\\\v2024_c2direct_clean\\\\test_c2_bx.py')
t = t.replace('build/v2022_c2direct/test_c2_bx.py',
              'build/v2024_c2direct_clean/test_c2_bx.py')
io.open(os.path.join(D, 'test_c2_bx.py'), 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(os.path.join(D, 'test_c2_bx.py'), 'rb').read()
print('written %d B, CRLF %d' % (len(raw), raw.count(b'\r\n')))
for ln, l in enumerate(t.split('\n'), 1):
    if 'PKG =' in l or 'PARENT =' in l or 'OUTD =' in l:
        print(ln, l)
