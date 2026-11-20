# -*- coding: utf-8 -*-
"""用 dot 分支自己的 prepare_variants.py 重建 A..E，核对 sha256，再把 B/C 装成我们的变体包。"""
import hashlib
import os
import shutil
import subprocess
import sys

REPO = r'D:\cann_gcc_2026_mfg'
DOT = os.path.join(os.environ['TEMP'], 'dotbatch', 'x', 'handoff', 'gpt', 'radius-device-batch-20261120')
PREP = os.path.join(os.environ['TEMP'], 'dotbatch', 'prep')

if os.path.isdir(PREP):
    shutil.rmtree(PREP)

r = subprocess.run([sys.executable, '-B', os.path.join(DOT, 'prepare_variants.py'),
                    os.path.join(REPO, 'ops', 'radius', 'v373-ntab'), PREP],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('prepare rc=%d' % r.returncode)
print((r.stdout or '')[-1500:])
print((r.stderr or '')[-1500:])
if r.returncode != 0:
    raise SystemExit('prepare failed')

want = {}
with open(os.path.join(DOT, 'evidence', 'prepared-sha256.txt'), encoding='utf-8') as f:
    for line in f:
        p = line.split()
        if len(p) == 2:
            want[p[0]] = p[1]

print('\n== sha256 对账 ==')
for name, exp in want.items():
    k = os.path.join(PREP, name, 'op_kernel', 'radius.cpp')
    got = hashlib.sha256(open(k, 'rb').read()).hexdigest() if os.path.isfile(k) else 'MISSING'
    print('%-22s %s  %s' % (name, 'OK ' if got == exp else 'MISMATCH', got[:16]))

print('\n== 装成我们的包 ==')
for name, pkg in (('B-dense-prefix', 'v386-dotprefix'), ('C-store-guard', 'v387-dotguard')):
    src = os.path.join(PREP, name)
    dst = os.path.join(REPO, 'ops', 'radius', pkg)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    m = hashlib.md5(open(os.path.join(dst, 'op_kernel', 'radius.cpp'), 'rb').read()).hexdigest().upper()
    print('%s <- %s  md5=%s' % (pkg, name, m))
