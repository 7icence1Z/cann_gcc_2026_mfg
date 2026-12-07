# -*- coding: utf-8 -*-
"""单机位调试：复用 fx.py 已编好的 exe，跑一个 fixture 并把 `P` 的全部 stderr 打出来。

用法：`python -X utf8 -B build/cb01/lchain/dbg.py c1 2.0`（机位名 + 密度）
"""
import io
import os
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fx  # noqa: E402

CELL = {c[0]: c for c in fx.CELLS}
SAME = {s[0]: s for s in fx.SAME}


def main():
    nm = sys.argv[1]
    r = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    ign = len(sys.argv) > 3 and sys.argv[3] == '1'
    if nm in CELL:
        _n, n, m, d, k, bx, by, bn, dt = CELL[nm]
        same, half = False, 4
    else:
        _n, n, m, d, k, bn, dt = SAME[nm]
        bx = by = 1
        same, half = True, 4
    outd = fx.OUTD
    exP = os.path.join(outd, '_fx_P_instr.exe')
    exB = os.path.join(outd, '_fx_B_v1440.exe')
    seed = 7
    _nm, c = fx.ab.case_of(nm, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                           same=same, bx=bx, by=by, half=half)
    o = os.path.join(outd, '_dbg_%s.txt' % nm)
    rP, eP = fx.ab.run(exP, c, o, bn)
    rB, _ = fx.ab.run(exB, c, o + '.B', bn)
    print('== case %s n=%d m=%d d=%d k=%d r=%g bx=%d by=%d bn=%d %s same=%d ign=%d'
          % (nm, n, m, d, k, r, bx, by, bn, dt, same, ign))
    print('   P/B 输出相同: %s' % (rP == rB))
    for ln in eP.split('\n'):
        if ln.startswith('LCH '):
            print('   ' + ln)
        elif ln.startswith(('STAT ', 'ST2 ', 'ST3 ', 'GATE ', 'CANARY')):
            print('   [shim] ' + ln)
    if not any(ln.startswith('LCH ') for ln in eP.split('\n')):
        print('   !! 一条 LCH 都没有')
        print(eP[:2000])
    return 0


if __name__ == '__main__':
    sys.exit(main())
