# -*- coding: utf-8 -*-
"""v2306 A/B：v2304（父）vs v2306（postS 关）在 c3 形状上逐格机制计数。
用法：python -B build\\v2306_c3ab.py
"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
src = os.path.join(ROOT, 'build', 'v2306_c3qn.py')
s = io.open(src, encoding='utf-8').read()
s = s.replace("PACKS = [('P', 'v2285-c3-c6-combo')]",
              "PACKS = [('4', 'v2304-c6-batchcast'), ('6', 'v2306-c3-fast')]")
s = s.replace("'build', 'v2306_out'", "'build', 'v2306_ab_out'")
s = s.replace('v2306_c3qn.py', 'v2306_c3ab.py')
assert "'6', 'v2306-c3-fast'" in s and 'v2306_ab_out' in s
dst = os.path.join(ROOT, 'build', 'v2306_c3ab.py')
io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', dst)
