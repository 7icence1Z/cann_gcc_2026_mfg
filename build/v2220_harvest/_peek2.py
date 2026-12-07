# -*- coding: utf-8 -*-
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
t = io.open('build/v2202_suite/run_suite.py', encoding='utf-8').read()
for pat in [r'extract_core', r"parts = \[", r"'#ifnde"]:
    m = re.search(pat, t)
    if not m:
        print('MISS', pat)
        continue
    print('### %s' % pat)
    print(t[max(0, m.start() - 1200):m.start() + 1800])
    print('=' * 100)
