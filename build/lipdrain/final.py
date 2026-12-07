# -*- coding: utf-8 -*-
"""lipdrain/final —— 交付前最后一次体检（文本洁净 + 包内文件清单 + 父包 md5）。"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ME = os.path.join(ROOT, 'ops', 'radius', 'v2594-lipdrain')
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub')

print('--- 包内文件（相对路径 / 字节）---')
tot4 = 0
for dp, dn, fn in os.walk(ME):
    for f in sorted(fn):
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, ME).replace('\\', '/')
        b = open(p, 'rb').read()
        print('  %-40s %8d  crlf=%d' % (rel, len(b), b.count(b'\r\n')))
        if rel != 'NOTES.md':
            tot4 += len(b)
print('  4 个上传文件合计 = %d  (限 399360, 余 %d)' % (tot4, 399360 - tot4))

for name in ['NOTES.md', 'op_kernel/radius.cpp']:
    p = os.path.join(ME, name)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    ctl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('\n--- %s ---\n  bytes=%d  crlf=%d  ctrl=%d  lines=%d'
          % (name, len(b), b.count(b'\r\n'), len(ctl), t.count('\n') + 1))
    print('  L1: %s' % t.split('\n')[0])

pk = os.path.join(PAR, 'op_kernel/radius.cpp')
print('\n--- 父包（必须一个字节没动）---\n  %d B  md5=%s  %d 位'
      % (os.path.getsize(pk), hashlib.md5(open(pk, 'rb').read()).hexdigest(),
         len(hashlib.md5(open(pk, 'rb').read()).hexdigest())))
print('  本包 kernel md5=%s' % hashlib.md5(open(os.path.join(ME, 'op_kernel/radius.cpp'), 'rb').read()).hexdigest())
