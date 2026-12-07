# -*- coding: utf-8 -*-
import io, os, time, hashlib
p = 'ops/radius/v1975-all8-breakthrough/op_kernel/radius.cpp'
b = io.open(p, 'rb').read()
print('bytes', len(b), 'lines', b.count(b'\n'))
print('crlf', b.count(b'\r\n'), 'bare_cr', b.count(b'\r'))
print('md5', hashlib.md5(b).hexdigest())
print('mtime', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(p))))
s = b.decode('utf-8')
for m in ['[v1975 \u00b7 A1]', '[v1975 \u00b7 A2]', '[v1975 \u00b7 A3]', '[v1975 \u00b7 B]',
          '[v1975 \u00b7 C1]', '[v1975 \u00b7 C6]', '[v1975 \u00b7 D]',
          'RadiusUbDirect', 'RadiusRunSegVec<', 'RadiusRunSegVecF32']:
    print(m, s.count(m))
print('CORE-END line', s.split('\n').index(
    [l for l in s.split('\n') if '[CORE-END]' in l][0]) + 1)
