# -*- coding: utf-8 -*-
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
t = io.open('build/v2202_suite/run_suite.py', encoding='utf-8').read()
for pat in [r'^import ', r'^from ', r'ab\s*=', r'SIM\s*=', r'DRV\s*=', r'GXX\s*=', r'ROOT\s*=']:
    for m in re.finditer(pat, t, re.M):
        print(t[m.start():m.start() + 200].split('\n')[0])
print('=' * 60)
m = re.search(r'def run_case|subprocess\.run\(\[exe', t)
for m in re.finditer(r'subprocess\.run\(\[exe', t):
    print(t[max(0, m.start() - 700):m.start() + 400])
    print('-' * 60)
