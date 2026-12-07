# -*- coding: utf-8 -*-
# 隔离版 suite 驱动：把 OUTD 换成本进程私有目录，避免与并发 agent 共用 build/v2202_suite/_out
# 被对端 cleanup（run_suite L600-602 会 os.remove 整个目录里的所有文件）打成 0xC0000005 / FileNotFoundError。
import os
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)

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
    if 'flat-idx' in exe and len(rest) >= 5 and p.returncode != 0:
        print('    RC=%d bn=%s out=%s tail=%r' % (
            p.returncode, rest[3], os.path.basename(rest[1]),
            ((p.stderr or '') + (p.stdout or ''))[-300:]))
    return p


subprocess.run = _run

import run_suite  # noqa: E402

run_suite.OUTD = ISO
import ab2dt as ab  # noqa: E402
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())
print('[iso] OUTD=%s' % ISO)
sys.exit(run_suite.main(['run_suite.py', PKG]))
