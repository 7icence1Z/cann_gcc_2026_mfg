# -*- coding: utf-8 -*-
"""逐项消融：量每个函数族对 .text 的归属字节（x86-64 -O2 代理）。

每个消融都断言「替换次数」> 0，否则读数必为 0（踩过一次：模式没匹配上，
读数恒 0 而看起来像"该项不占体积"）。
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'devlab', 'slim'))
import census as C  # noqa: E402

DRV_PATH = os.path.join(ROOT, 'build', 'devlab', 'slim', 'drv_slim.cpp')
DRV0 = io.open(DRV_PATH, encoding='utf-8').read()


def run(pkg, label, core_mut=None, drv=None, opt='-O2'):
    name = 'ab_' + re.sub(r'[^A-Za-z0-9]+', '_', label)
    src = C.kernel_path(pkg)
    core = C.A.SIM.extract_core(src)
    if core_mut:
        core, nsub = core_mut(core)
        assert nsub > 0, 'MUTATION DID NOT APPLY: ' + label
    tu = os.path.join(C.OUT, name + '.cpp')
    head = ['// ablation :: %s' % label] + C.HEAD
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(head + [core, drv or DRV0, '']))
    obj = os.path.join(C.OUT, name + '.o')
    p = subprocess.run([C.GXX, opt, '-c', '-std=c++17', '-w', '-ffp-contract=off',
                        '-fno-asynchronous-unwind-tables', '-o', obj, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('  %-30s COMPILE FAIL: %s' % (label, (p.stderr or '')[:200]))
        return None
    syms = C.symbols(obj)
    return {'label': label, 'text': C.text_size(obj), 'fn': C.fn_total(syms), 'syms': syms}


def rep(old, new='/*x*/'):
    def f(core):
        n = core.count(old)
        return core.replace(old, new), n
    return f


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v373-ntab'
    base = run(pkg, 'base')
    T0, F0 = base['text'], base['fn']
    print('base %-12s core=%d  .text=%d  fn=%d' % (pkg, C.build_tu(pkg, 'tmp_x')[1], T0, F0))

    drv_dd2 = DRV0.replace('RadiusRunRange<3, true>(a);', '').replace(
        'RadiusRunRange<3, false>(a);', '')
    drv_nofp16 = '\n'.join(l for l in DRV0.split('\n')
                           if 'RadiusRunRange<2, false>' not in l and 'RadiusRunRange<3, false>' not in l)

    cases = [
        ('no Blocked call', rep('RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'), None),
        ('no GridScan call(fp32)', rep('if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'), None),
        ('no GridScan call(fp16)', rep('if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'), None),
        ('no VecGateScan call', rep('RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'), None),
        ('no VecGateScanHalf call', rep('RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'), None),
        ('no scalar fallback loop', rep('RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,'), None),
        ('DD=2 only (driver)', None, drv_dd2),
        ('FP32 only (driver)', None, drv_nofp16),
        ('no Blocked + DD=2 only', rep('RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'), drv_dd2),
    ]
    rows = []
    for label, cm, drv in cases:
        r = run(pkg, label, cm, drv)
        if r is None:
            continue
        rows.append((label, r['text'] - T0, r['fn'] - F0))
    print()
    print('  %-30s %9s %9s' % ('ablation', 'd.text', 'd.fn'))
    for label, dt, df in rows:
        print('  %-30s %+9d %+9d   (%+5.1f%%)' % (label, dt, df, 100.0 * dt / T0))


if __name__ == '__main__':
    main()
