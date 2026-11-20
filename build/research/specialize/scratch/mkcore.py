#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从基线 kernel 抽出 CORE 段，生成独立 PC 对拍用的 core.inc（只写 scratch/）。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v324-nospin', 'op_kernel', 'radius.cpp')
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

src = io.open(KERNEL, encoding='utf-8').read()
core = src.split(BEGIN, 1)[1].split(END, 1)[0]
out = os.path.join(HERE, 'core.inc')
io.open(out, 'w', encoding='utf-8', newline='\n').write(core)
print('core.inc bytes =', len(core.encode('utf-8')))
