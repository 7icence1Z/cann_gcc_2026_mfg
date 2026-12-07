# -*- coding: utf-8 -*-
"""c4 UB2D arm A/B on the staged v2640 package (adapted from build/c4cellub/verify_c4.py).

ops/radius and build/v2202_suite/_out are write-protected for this session, so ROOT is
repointed at a temp tree holding only ops/radius/<pkg>, and OUTD at a temp output dir.

Phase A: driver tries RadiusCellUB2D first  -> expect all PASS and c4 shapes csr=0
Phase B: stock driver (RadiusGlobalCSR)      -> expect all PASS and c4 shapes csr>0
"""
import contextlib
import importlib.util
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')

SRC = sys.argv[1]
PKG = sys.argv[2]

spec = importlib.util.spec_from_file_location('rs2202', SUITE)
RS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RS)

tmp = os.path.join(HERE, '_simroot_c4')
dst = os.path.join(tmp, 'ops', 'radius', PKG)
if os.path.isdir(tmp):
    shutil.rmtree(tmp)
shutil.copytree(SRC, dst)
outd = os.path.join(tmp, '_out')
os.makedirs(outd, exist_ok=True)
RS.ROOT = tmp
RS.OUTD = outd
RS.ab.OUTD = outd
RS.ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())

CASES = [
    ('c4ub-judge',       20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-judge-m5120', 20480, 5120, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r010',        20480, 7585, 2, 64,   0.1, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r0126',       20480, 7585, 2, 64,   0.126, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r200',        20480, 7585, 2, 64,   2.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r800',        20480, 7585, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-ign-r010',     7585, 7585, 2, 64,   0.1, 'f32', 1, True,  400, 1, 1, (40,)),
    ('c4ub-n16385',      16385, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-k256',        20480, 7585, 2, 256,  6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-bn8',         20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (8,)),
    ('c4ub-bn64',        20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (64,)),
    ('c4ub-gate-d3',     20480, 7585, 3, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-gate-k12',    20480, 7585, 2, 12,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]

ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = (
    '                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) '
    '{ okv[(size_t)bid] = 1; return; }\n' + ANCHOR)


def run(tag, inject):
    if inject:
        RS.DRVFIX.append((ANCHOR, INJECT))
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            RS.main(['rs', PKG])
    finally:
        if inject:
            RS.DRVFIX.pop()
    txt = buf.getvalue()
    rows = {}
    for ln in txt.split('\n'):
        m = re.match(r'^(\S+)\s+b(\d+)\s+(PASS|FAIL|CRASH)', ln)
        if m and 'csr=' in ln:
            rows[(m.group(1), int(m.group(2)))] = (m.group(3),
                                                   int(re.search(r'csr=(\d+)', ln).group(1)))
    ok = 'RESULT: PASS' in txt
    print('  [%s] RESULT: %s' % (tag, 'PASS' if ok else 'FAIL'))
    for sp in CASES:
        for bn in sp[12]:
            r = rows.get((sp[0], bn))
            print('    %-20s b%-2d %-6s csr=%s' % (sp[0], bn,
                                                   r[0] if r else 'MISS', r[1] if r else '-'))
    return ok, rows, txt


RS.CASES = CASES
print('=' * 100)
print('阶段 A：驱动先试 RadiusCellUB2D —— 期望 PASS 且 c4 形态 csr=0')
print('=' * 100)
okA, rowsA, txtA = run('A', True)
print('=' * 100)
print('阶段 B：不给驱动补丁（原样 = RadiusGlobalCSR）—— 期望 PASS 且 c4 形态 csr=40')
print('=' * 100)
okB, rowsB, txtB = run('B', False)

print('=' * 100)
nzero = 0
for sp in CASES:
    for bn in sp[12]:
        k = (sp[0], bn)
        a, b = rowsA.get(k), rowsB.get(k)
        if a and b and a[0] == 'PASS' and b[0] == 'PASS' and a[1] == 0 and b[1] > 0:
            nzero += 1
        print('  %-20s b%-2d  A:%-6s csr=%-3s | B:%-6s csr=%-3s' %
              (sp[0], bn, a[0] if a else 'MISS', a[1] if a else '-',
               b[0] if b else 'MISS', b[1] if b else '-'))
print('csr 40→0 且两侧都 PASS 的用例数（新臂接管证据）= %d' % nzero)
print('RESULT: %s' % ('PASS' if okA and okB and nzero >= 7 else 'FAIL'))
