# -*- coding: utf-8 -*-
"""v220 bit-identity probe.

Two questions, both answered on the *real* kernel through the hostsim IO path
(the same path tools/cell_diff.py uses):

  Q1 (case-1 safety): on every SLICE-level single-batch corpus case
     (bx == by == 1), is v220's output byte-identical to v169-fullscan's?
     v169 case 1 on the judge is a Pass, so "v220 == v169" on the
     `bx == 1` shape is the constructive half of the safety argument.

  Q2 (is the edit live): on a multi-batch case (bx == 2) do v169 and v220
     actually differ?  If they were identical the whole package would be a
     no-op on the judge's multi-batch case 2.
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSTSIM = ROOT / 'tools' / 'radius_hostsim.py'
CASES = ROOT / 'build' / 'cell_diff'
EXE = ROOT / 'build' / 'radius_io.exe'
WORK = ROOT / 'build' / '_v220_eq'

ENV = dict(os.environ)
ENV.setdefault('RADIUS_SEG', '1')
ENV.setdefault('RADIUS_BXMODE', '1')
ENV.setdefault('RADIUS_POLICY', 'suffixlocal')

KERNELS = {
    'v169': ROOT / 'ops' / 'radius' / 'v169-fullscan' / 'op_kernel' / 'radius.cpp',
    'v220': ROOT / 'ops' / 'radius' / 'v220-fulllocal' / 'op_kernel' / 'radius.cpp',
}

WORK.mkdir(parents=True, exist_ok=True)
exes = {}
for name, kp in KERNELS.items():
    out = WORK / ('_build_%s.txt' % name)
    cmd = [sys.executable, str(HOSTSIM), '--kernel', str(kp),
           '--io-case', str(CASES / 'case00.txt'), '--io-out', str(out),
           '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, cwd=str(ROOT), env=ENV, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    assert EXE.exists(), (name, p.stdout[-1500:], p.stderr[-1500:])
    exes[name] = WORK / ('radius_io_%s.exe' % name)
    shutil.copyfile(EXE, exes[name])
    print('built %s -> %s' % (name, exes[name].name))

rows = []
for i in range(12):
    case = CASES / ('case%02d.txt' % i)
    if not case.exists():
        print('missing %s' % case)
        continue
    outs = {}
    for name in ('v169', 'v220'):
        op = WORK / ('out_%s_%02d.txt' % (name, i))
        p = subprocess.run([str(exes[name]), str(case), str(op), '1'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        assert p.returncode == 0, (name, i, p.stderr[-800:])
        outs[name] = op.read_bytes()
    same = outs['v169'] == outs['v220']
    h169 = hashlib.md5(outs['v169']).hexdigest()[:8]
    h220 = hashlib.md5(outs['v220']).hexdigest()[:8]
    labels = case.read_text(encoding='utf-8').split('\n')
    rows.append((i, labels[0], same, h169, h220))
    print('case%02d  same=%-5s  md5 v169=%s v220=%s   first-line=%s'
          % (i, same, h169, h220, labels[0]))

n_diff = sum(1 for r in rows if not r[2])
print('\n合计: %d 用例中 v169 != v220 的有 %d 条' % (len(rows), n_diff))
