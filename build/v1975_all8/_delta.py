# -*- coding: utf-8 -*-
"""Watch the patched kernel: diff v1972 -> now, and diff that against my own
snapshot build/_d1975.txt so any third-party edit shows up line by line."""
import io, subprocess, difflib, sys

A = 'ops/radius/v1972-us4-turbo/op_kernel/radius.cpp'
B = 'ops/radius/v1975-all8-breakthrough/op_kernel/radius.cpp'
r = subprocess.run(['git', 'diff', '--no-index', '--unified=2', A, B],
                   capture_output=True)
now = r.stdout.decode('utf-8', 'replace')
io.open('build/v1975_all8/_d_now.txt', 'w', encoding='utf-8', newline='\n').write(now)

old = io.open('build/_d1975.txt', encoding='utf-8', newline='').read()
ol = old.split('\n')
nl = now.split('\n')
print('snapshot lines', len(ol), 'now lines', len(nl))
d = list(difflib.unified_diff(ol, nl, 'snapshot', 'now', n=1, lineterm=''))
if not d:
    print('IDENTICAL to my snapshot')
else:
    print('DELTA vs my snapshot: %d diff lines' % len(d))
    for l in d:
        print(l)
