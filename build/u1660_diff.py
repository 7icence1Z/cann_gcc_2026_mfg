# u1660_diff.py -- dump per-package changed regions vs v940 baseline (read-only on ops/)
import sys, difflib
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
BASE = ROOT / 'ops/radius/v940-c2vec/op_kernel/radius.cpp'
PKGS = ['v1620-us4qreg', 'v1630-fullseg', 'v1640-cellsplit', 'v1650-c3nb2k']

def lines(p):
    return BASE.read_text(encoding='utf-8').splitlines(keepends=True) if p is None else (ROOT/('ops/radius/%s/op_kernel/radius.cpp' % p)).read_text(encoding='utf-8').splitlines(keepends=True)

b = lines(None)
for p in PKGS:
    o = lines(p)
    sm = difflib.SequenceMatcher(None, b, o, autojunk=False)
    ops = [x for x in sm.get_opcodes() if x[0] != 'equal']
    print('==== %s  base_lines=%d pkg_lines=%d  regions=%d' % (p, len(b), len(o), len(ops)))
    for tag, i1, i2, j1, j2 in ops:
        print('  %-8s baseL%d-%d (%d)  pkgL%d-%d (%d)' % (tag, i1+1, i2, i2-i1, j1+1, j2, j2-j1))
    print()
