# -*- coding: utf-8 -*-
# 跑完整 suite，但把每次子进程的 returncode / stderr 打出来（定位 CRASH 的真因）。
import os
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

_orig = subprocess.run


def _run(*a, **k):
    p = _orig(*a, **k)
    cmd = a[0] if a else k.get('args')
    try:
        exe = os.path.basename(cmd[0])
        rest = list(cmd[1:])
    except Exception:
        exe, rest = '?', []
    if 'flat-idx' in exe and len(rest) >= 5:
        print('    RC=%d  exe=%s bn=%s  out=%s' % (
            p.returncode, exe, rest[3], os.path.basename(rest[1])))
        tail = ((p.stderr or '') + (p.stdout or ''))[-400:]
        if p.returncode != 0:
            print('    SUB tail=%r' % (tail,))
    return p


subprocess.run = _run

import run_suite  # noqa: E402

sys.exit(run_suite.main(['run_suite.py', 'v2277-flat-idx']))
