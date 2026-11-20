# -*- coding: utf-8 -*-
"""[v229] 修字：把注释里的错字「照拄」改成「照抄」，保持 LF-only。"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KP = os.path.join(ROOT, 'ops', 'radius', 'v229-pystart', 'op_kernel', 'radius.cpp')

with open(KP, 'rb') as fh:
    data = fh.read()
bad = '照拄'.encode('utf-8')
good = '照抄'.encode('utf-8')
assert data.count(bad) == 1, '错字出现 %d 次' % data.count(bad)
out = data.replace(bad, good)
assert b'\r' not in out
ctrl = [c for c in out if c < 0x20 and c not in (0x0a, 0x09)]
assert not ctrl
with open(KP, 'wb') as fh:
    fh.write(out)
print('OK  %d B  LF=%d  CR=%d' % (len(out), out.count(b'\n'), out.count(b'\r')))
