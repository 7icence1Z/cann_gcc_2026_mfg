import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
tu = r'build\research\2dtile\_c3split\_tu_v2464-c3split.cpp'
p = subprocess.run(['g++', '-O2', '-std=c++17', '-w', '-DRADIUS_SPLIT_PROBE',
                    '-fsyntax-only', tu], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
err = (p.stderr or '') + (p.stdout or '')
names = set()
for m in re.finditer(r"error: '([A-Za-z0-9_]+)' was not declared", err):
    names.add(m.group(1))
for m in re.finditer(r"no arguments to '([A-Za-z0-9_]+)'", err):
    names.add(m.group(1))
print('MISSING:', sorted(names))
print('n_err', err.count('error:'))
for ln in err.split('\n'):
    if 'was not declared' in ln or 'no arguments to' in ln:
        print(ln.strip()[:150])
