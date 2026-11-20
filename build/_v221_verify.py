# -*- coding: utf-8 -*-
"""独立复核 cell_diff 的 12 用例判定 —— 私有 exe / 私有用例文件。

为什么需要它：tools/cell_diff.py 把可执行文件固定写成 build/radius_io.exe、
用例固定写成 build/cell_diff/case%02d.txt；本仓纪律 8.3 说共享"固定临时文件名"
会静默串味（症状恰恰是"结果一模一样"）。所以这里用**私有 BUILD 目录** +
**私有重新生成的用例**（PLAN 与 cell_diff.py 逐字相同、gen_case 确定性）再判一次，
并额外给出 scanidx 格**逐用例**的 mism，证明是 12/12 全 0 而不是"总数最小"。

用法: python build/_v221_verify.py
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, 'build', '_v221_io.py')
WORK = os.path.join(ROOT, 'build', '_v221_io', 'verify')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v221-wrapsorted', 'op_kernel', 'radius.cpp')
CELL = 'wrap-attrlocal-global-scanidx'

PLAN = [
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype="f16"),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),
]

ENV = dict(os.environ)
ENV['PYTHONIOENCODING'] = 'utf-8'
ENV['RADIUS_SEG'] = '1'
ENV['RADIUS_BXMODE'] = '1'
ENV['RADIUS_POLICY'] = 'suffixlocal'


def main():
    import hashlib
    import numpy as np

    spec = importlib.util.spec_from_file_location(
        'radius_ref_v221v', os.path.join(ROOT, 'tools', 'radius_ref.py'))
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    os.makedirs(WORK, exist_ok=True)
    print('kernel=%s md5=%s' % (KERNEL, hashlib.md5(open(KERNEL, 'rb').read()).hexdigest()))
    cells = list(ref.MATRIX)
    names = [c['name'] for c in cells]
    tot = {n: 0 for n in names}
    per_cell = {n: [] for n in names}
    for i, kw in enumerate(PLAN):
        case = ref.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(WORK, 'case%02d.txt' % i)
        ref.dump_case(case, cp)
        op = os.path.join(WORK, 'out%02d.txt' % i)
        p = subprocess.run([sys.executable, HARNESS, KERNEL, WORK, cp, op, '1'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env=ENV, cwd=ROOT)
        if not os.path.exists(op):
            print('用例 %d IO 失败 rc=%d\n%s\n%s'
                  % (i, p.returncode, (p.stdout or '')[-1500:], (p.stderr or '')[-1500:]))
            return 2
        got = ref.load_out(op)
        for c in cells:
            want = ref.golden(case, c)
            v = int((got != want).sum()) if got.shape == want.shape else -1
            tot[c['name']] += max(0, v)
            per_cell[c['name']].append(v)
    order = sorted(tot.items(), key=lambda kv: (kv[1] < 0, kv[1]))
    print('\n语义格比对（全 %d 个用例的错元素总数，升序，前 10）' % len(PLAN))
    print('  %-38s %10s' % ('cell', 'mismatch'))
    for name, v in order[:10]:
        print('  %-38s %10s' % (name, 'SHAPE' if v < 0 else v))
    exact = [n for n, v in order if v == 0]
    print('\n逐元素全等的格: %s' % ('、'.join(exact) if exact else '（无）'))
    print('\n逐用例 %s 的 mism:' % CELL)
    row = []
    for i, kw in enumerate(PLAN):
        row.append('case%02d=%d' % (i, per_cell[CELL][i]))
    print('  ' + '  '.join(row))
    bad = [i for i, v in enumerate(per_cell[CELL]) if v != 0]
    print('\n12/12 用例 mism=0 ? %s（非零用例: %s）' % (not bad, bad or '无'))
    ok = (exact == [CELL]) and not bad
    print('VERIFY: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
