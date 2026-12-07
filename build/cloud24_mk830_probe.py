# -*- coding: utf-8 -*-
"""只读探针：把 v810 里要替换的那段逐字打印成 repr，确认缩进/空行与生成器里的字面量一致。
用法: python -X utf8 -B build/cloud24_mk830_probe.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v810-rowdma2-nof2', 'op_kernel', 'radius.cpp')

with io.open(SRC, encoding='utf-8', newline='') as f:
    text = f.read()

a = text.index('        CompareScalar(u.mask,u.dist,a.r2')
b = text.index('    for (int q=0; q<nq; ++q) {\n        int64_t slot=')
seg = text[a:b]
print('--- repr of segment (%d bytes) ---' % len(seg))
print(repr(seg))
print('--- CR count in whole file: %d ---' % text.count('\r'))
