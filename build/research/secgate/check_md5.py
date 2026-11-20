# -*- coding: utf-8 -*-
import hashlib
import io
import os

d = 'ops/radius/v333-secgate'
L = io.open(os.path.join(d, 'NOTES.md'), encoding='utf-8').read().split('\n')
tab = {}
for s in L:
    if s.startswith('| `') and s.count('|') >= 7 and 'md5' not in s:
        p = [x.strip() for x in s.strip('|').split('|')]
        name = p[0].strip('`')
        if '.' in name or '/' in name:
            tab[name] = p

files = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
ok = True
for f in files:
    b = open(os.path.join(d, f), 'rb').read()
    m = hashlib.md5(b).hexdigest().upper()
    p = tab.get(f)
    m328 = p[3].strip('`') if p else ''
    m333 = p[4].strip('`') if p else ''
    good = bool(p) and p[1] == str(len(b)) and p[2] == str(len(b)) and m333 == m
    print(('OK  ' if good else 'BAD '), f, len(b), m, '|', m328, '->', m333)
    ok = ok and good
print('ALL MATCH', ok)
