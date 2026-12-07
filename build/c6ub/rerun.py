# -*- coding: utf-8 -*-
"""rerun.py —— 复用已编译的 probe 可执行体，只重跑指定形状并打印**完整** stderr
（LANE / OP0 / STAT / 逐核 BID），不重新编译。

用法：python -X utf8 -B build/c6ub/rerun.py <pkg> <case-tag> [<case-tag> ...]
case-tag 形如 n1960-k17-r6（与 probe_ub.py 的 CASES 同名）。
"""
import io
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS      # noqa: E402

ab = RS.ab
OUTD = os.path.join(HERE, '_out')
rs = RS
rs.OUTD = OUTD

CASES = {
    'n1960-k17-r6': (1960, 15232, 2, 17, 6.0),
    'n1960-k17-r2': (1960, 15232, 2, 17, 2.0),
    'n1960-k17-r12': (1960, 15232, 2, 17, 12.0),
    'n1960-k31-r6': (1960, 15232, 2, 31, 6.0),
    'n1960-k32-r6': (1960, 15232, 2, 32, 6.0),
    'n1960-k8-r6': (1960, 15232, 2, 8, 6.0),
    'n754-k17-r6': (754, 15232, 2, 17, 6.0),
    'n754-k32-r6': (754, 15232, 2, 32, 6.0),
    'n300-k17-r6': (300, 15232, 2, 17, 6.0),
    'n8000-k17-r6': (8000, 15232, 2, 17, 6.0),
    'n8000-k32-r6': (8000, 15232, 2, 32, 6.0),
}
OPNAME = ['Dup', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul',
          'Gather', 'CmpScalar', 'GatherMask', 'CreateVecIndex',
          'Sort32x4', 'Sort32x3', 'MrgSort', 'Cast']


def main():
    pkg = sys.argv[1]
    exe = os.path.join(OUTD, '_c6ub_%s.exe' % pkg)
    assert os.path.exists(exe), exe
    for tag in sys.argv[2:]:
        n, m, d, k, r = CASES[tag]
        case = ab.case_of(tag, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(tag.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, '%s_%s_b40_c6ub.txt' % (pkg, tag))
        raw, err = ab.run(exe, c, out, 40)
        print('=' * 110)
        print('[%s]  n=%d k=%d m=%d r=%.1f' % (tag, n, k, m, r))
        if raw is None:
            print('CRASH', (err or '')[-300:])
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        print('res=%s' % ('PASS' if ok else 'FAIL'))
        lines = (err or '').split('\n')
        for ln in lines:
            if ln.startswith(('LANE ', 'GLANES', 'ALIGN', 'ARMQC', 'ARMNQ', 'STAT', 'SORT')):
                print('  ' + ln)
        # OP0 展开
        for ln in lines:
            if ln.startswith('OP0 '):
                v = [int(t) for t in ln.split()[1:]]
                tot = sum(v)
                parts = ['%s=%d(%.1f%%)' % (OPNAME[i], v[i], 100.0 * v[i] / max(1, tot))
                         for i in range(len(v)) if v[i]]
                print('  OP0 合计 %d： %s' % (tot, ' '.join(parts)))
        # 逐核表
        print('  核  arm  nq  pq   vec   lane   scal  getgm dcc  bar')
        for ln in lines:
            if ln.startswith('BID '):
                kv = dict(t.split('=', 1) for t in ln.split()[2:] if '=' in t)
                print('  %-3s %-4s %-4s %-4s %-5s %-6s %-5s %-5s %-4s %-4s' % (
                    ln.split()[1], kv['arm'], kv['nq'], kv['pq'], kv['vec'],
                    kv['lane'], kv['scal'], kv['getgm'], kv['dcc'], kv['bar']))


if __name__ == '__main__':
    main()
