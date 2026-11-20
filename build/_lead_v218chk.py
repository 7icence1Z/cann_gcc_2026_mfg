# -*- coding: utf-8 -*-
import hashlib
import os
import subprocess

pairs = [('ops/radius/v218-wrapscan/op_kernel/radius.cpp', 'ops/radius/v115-suffixlocal/op_kernel/radius.cpp')]
for p, base in pairs:
    b = open(p, 'rb').read()
    print(p)
    print('  md5   ', hashlib.md5(b).hexdigest())
    print('  bytes ', len(b), ' lines', b.count(b'\n'), ' CRLF', b.count(b'\r\n'))
    ctrl = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    print('  ctrl  ', len(ctrl))

print()
print('=== unified diff vs v115 ===')
d = subprocess.run(['git', 'diff', '--no-index', '-U3', '--',
                    'ops/radius/v115-suffixlocal/op_kernel/radius.cpp',
                    'ops/radius/v218-wrapscan/op_kernel/radius.cpp'],
                   capture_output=True, text=True, errors='replace')
print(d.stdout)
