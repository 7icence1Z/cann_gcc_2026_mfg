# -*- coding: utf-8 -*-
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
t = io.open('build/v2202_suite/run_suite.py', encoding='utf-8').read()
for name in ['INJ', 'DRVFIX']:
    m = re.search(r'^%s\s*=\s*\[' % name, t, re.M)
    if not m:
        print('no', name)
        continue
    j = t.index('\n]\n', m.start())
    print(t[m.start():j + 3])
    print('=' * 100)
