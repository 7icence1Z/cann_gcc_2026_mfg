#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 v324 kernel 抽出 [CORE] 段，生成两份 PC 对拍用 .inc（只写 scratch/）：
  core.inc   = 原样（对照组 A0）
  core_p.inc = 把 RadiusPut 的两个标量 GM 写点换成 RADIUS_EMIT0/1 宏（对照组 A1 / 实验组 B）
这样"暂存写"与"直写"共用**同一行**扫描代码，不存在抄写漂移。
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v324-nospin', 'op_kernel', 'radius.cpp')
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

L0 = 'if (s >= a0 && s < b0) { o0[s] = vi; }'
L1 = 'if (s >= a1 && s < b1) { o1[s] = vj; }'
P0 = 'if (s >= a0 && s < b0) { RADIUS_EMIT0(s, vi); }'
P1 = 'if (s >= a1 && s < b1) { RADIUS_EMIT1(s, vj); }'
# 第三处：空槽补齐循环里的那次调用（预填变体要把它整段删掉）
LE = '        RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);'
PE = '        RADIUS_EMIT_EMPTY(slot + c);'

src = io.open(KERNEL, encoding='utf-8').read()
core = src.split(BEGIN, 1)[1].split(END, 1)[0]
io.open(os.path.join(HERE, 'core.inc'), 'w', encoding='utf-8', newline='\n').write(core)

assert core.count(L0) == 1, core.count(L0)
assert core.count(L1) == 1, core.count(L1)
assert core.count(LE) == 1, core.count(LE)
pat = core.replace(L0, P0).replace(L1, P1).replace(LE, PE)
io.open(os.path.join(HERE, 'core_p.inc'), 'w', encoding='utf-8', newline='\n').write(pat)
print('core.inc   = %d B' % len(core.encode('utf-8')))
print('core_p.inc = %d B  (2 处写点 + 1 处空槽补齐已打宏)' % len(pat.encode('utf-8')))
