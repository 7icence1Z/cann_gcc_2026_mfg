# -*- coding: utf-8 -*-
"""诊断：v2571 的 CORE 段里有哪些插桩锚点（只读，不写任何产物）。"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
P = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub', 'op_kernel', 'radius.cpp')
src = io.open(P, encoding='utf-8').read()
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'
print('BEGIN at', src.find(BEGIN), ' END at', src.find(END), ' total', len(src))
core = src.split(BEGIN, 1)[1].split(END, 1)[0]
print('core len', len(core), ' lines', core.count('\n'))
PATS = [
    'RadiusSortPoolG<DD>',
    'spOK && (!useHalo)',
    'const int32_t w = nb * as;',
    'GatherMask(ddI[(uint32_t)(tq * as)]',
    'Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
    'for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {',
    'RadiusUbDirect',
    'RadiusGlobalCSR',
]
for p in PATS:
    print('%3d  %s' % (core.count(p), p))
A = 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
print('A count', core.count(A))
for ln in core.split('\n'):
    if 'spOK' in ln:
        print('LINE repr:', repr(ln))
i = core.find('RadiusSortPoolG<DD>')
if i >= 0:
    print('--- context ---')
    print(core[max(0, i - 260):i + 260])
