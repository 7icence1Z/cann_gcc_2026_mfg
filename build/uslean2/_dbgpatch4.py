# -*- coding: utf-8 -*-
"""建 zz-dbgf = v2478-c6row32 的插桩副本：统计 rowB 批量装配的真实执行次数。
插入点（v2478 源）：
  ① 段首预填 `if (rowB) {` 之后  -> [RB0] anv/cnq/cnslot/nblk
  ② 段末装配 `if (rowB) {` 之后  -> [RB1] 一次向量 Cast 落成整段
只打印，不改任何语义。
"""
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2478-c6row32')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-dbgf')
KER = os.path.join('op_kernel', 'radius.cpp')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, KER)
s = io.open(p, encoding='utf-8', newline='').read()

A1 = ('            const uint32_t anv = (uint32_t)cnslot;\n'
      '            if (rowB) {\n')
N1 = ('            const uint32_t anv = (uint32_t)cnslot;\n'
      '            if (rowB) {\n'
      '                std::fprintf(stderr, "[RB0] anv=%u cnq=%d cnslot=%d nblk=%u\\n",\n'
      '                             (unsigned)anv, (int)cnq, (int)cnslot, (unsigned)nblk);\n')
A2 = ('            if (rowB) {\n'
      '                // [v2478 · 本包唯一变量] 整段一次 Cast 收尾')
N2 = ('            if (rowB) {\n'
      '                std::fprintf(stderr, "[RB1] one-cast anv=%d cnq=%d\\n", (int)anv, (int)cnq);\n'
      '                // [v2478 · 本包唯一变量] 整段一次 Cast 收尾')

for old, new, tag in ((A1, N1, 'RB0'), (A2, N2, 'RB1')):
    n = s.count(old)
    if n != 1:
        raise SystemExit('锚点 %s 命中 %d 次，停' % (tag, n))
    s = s.replace(old, new)

if '#include <cstdio>' not in s:
    s = '#include <cstdio>\n' + s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('zz-dbgf 建好：%d B（v2478 = %d B）' % (len(s.encode('utf-8')), os.path.getsize(os.path.join(SRC, KER))))
