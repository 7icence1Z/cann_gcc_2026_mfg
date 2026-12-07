# -*- coding: utf-8 -*-
"""[v2302] 瘦身前危险检查：arm 内是否有续行反斜杠 / 预处理指令 / 块注释。"""
import io

P = 'ops/radius/v2302-flat-idx-dynnb/op_kernel/radius.cpp'
lines = io.open(P, 'rb').read().split(b'\n')
A0, A1 = 5630, 6125
bad = 0
for i in range(A0, min(A1, len(lines))):
    L = lines[i]
    s = L.rstrip()
    if s.endswith(b'\\'):
        print('CONT %d %r' % (i + 1, L[:120]))
        bad += 1
    if L.strip().startswith(b'#'):
        print('PP   %d %r' % (i + 1, L[:120]))
for i, L in enumerate(lines):
    if b'/*' in L or b'*/' in L:
        print('BLK  %d %r' % (i + 1, L[:120]))
        bad += 1
print('danger =', bad)
