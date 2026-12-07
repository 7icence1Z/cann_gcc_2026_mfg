# -*- coding: utf-8 -*-
"""核对 v2221-s4pack-c4dma 里 v2228 新族要用的锚点是否唯一（不改任何文件）。"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
PK = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
KP = os.path.join(PK, 'op_kernel', 'radius.cpp')

print('包存在: %s' % os.path.isdir(PK))
tot = 0
for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
            'op_host/radius.cpp', 'op_kernel/radius.cpp']:
    p = os.path.join(PK, rel)
    if os.path.exists(p):
        b = io.open(p, 'rb').read()
        tot += len(b)
        print('  %-30s %7d B  md5=%s' % (rel, len(b), hashlib.md5(b).hexdigest()))
    else:
        print('  %-30s MISSING' % rel)
print('4 文件合计 = %d B   （红线 < 390000）' % tot)
t = io.open(KP, encoding='utf-8', newline='').read()
print('kernel 字符=%d 行=%d CRLF=%d' % (len(t), t.count('\n'), t.count('\r\n')))

ANCH = [
    'struct RadiusCoreArgs {',
    '// ============ [v2023] `RadiusGlobalCSR`',
    'template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>',
    'if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{}))',
    'if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{}))',
    'struct RadiusCsrNoSync',
    'RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);',
    'ReduceMax',
    'GatherMask(tmp1, ixi',
    'RadiusSmallDirect',
]
for s in ANCH:
    print('  count=%3d  %r' % (t.count(s), s[:92]))
