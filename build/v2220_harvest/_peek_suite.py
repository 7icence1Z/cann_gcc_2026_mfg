# -*- coding: utf-8 -*-
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
t = io.open('build/v2202_suite/run_suite.py', encoding='utf-8').read()
for m in re.finditer(r'def [a-z_]*(pkg|dir|tu)[a-z_]*\(', t):
    print(t[m.start():m.start() + 900])
    print('=' * 100)
for m in re.finditer(r"RADIUS_PKG|pkgdir|pkg_dir|'ops'", t):
    s = max(0, m.start() - 300)
    print(t[s:m.end() + 300])
    print('-' * 100)
