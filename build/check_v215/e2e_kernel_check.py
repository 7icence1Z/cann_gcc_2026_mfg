# -*- coding: utf-8 -*-
"""v215-bxby 端到端验证：**真编译 kernel**（hostsim 抽 CORE 段 → g++ → 跑 IO 用例），
用独立 numpy 参考的 golden 计算 matched，确认读数 == 64*by + bx。

这一项与 `encode_check.py` 互补：
  * encode_check.py 只验证"编码在数学上成立"（numpy 独立模拟）；
  * 本脚本验证"kernel 里那 32 行确实按设计写出了 (i,-1)/(-3,-2)"（真 C++ 代码）。

用法：python build/check_v215/e2e_kernel_check.py
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
KERNEL = ROOT / 'ops' / 'radius' / 'v215-bxby' / 'op_kernel' / 'radius.cpp'
WORK = ROOT / 'build' / 'check_v215' / 'e2e'
HOSTSIM = ROOT / 'tools' / 'radius_hostsim.py'
BASE = 64
D1 = 4800

spec = importlib.util.spec_from_file_location('ref_api', ROOT / 'tools' / 'ref_api.py')
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def run_kernel(case, tag):
    """把 case 写盘 → 用 hostsim 的 IO 模式编译并跑真 kernel → 读回 (2,E) 输出。"""
    WORK.mkdir(parents=True, exist_ok=True)
    cp = WORK / ('%s.case.txt' % tag)
    op = WORK / ('%s.out.txt' % tag)
    api.dump_case(case, str(cp))
    if op.exists():
        op.unlink()
    env = dict(os.environ)
    env['RADIUS_SEG'] = '1'
    env['RADIUS_BXMODE'] = '1'
    env['RADIUS_POLICY'] = 'suffixlocal'
    p = subprocess.run([sys.executable, str(HOSTSIM), '--kernel', str(KERNEL),
                        '--io-case', str(cp), '--io-out', str(op), '--io-bn', '1'],
                       cwd=str(ROOT), env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if not op.exists():
        print('IO 运行失败 rc=%d\n%s\n%s' % (p.returncode, (p.stdout or '')[-2000:],
                                            (p.stderr or '')[-2000:]))
        return None
    return api.load_out(str(op))


def expected_instrument(E, k, bx, by):
    """仪器设计输出（与 kernel 里 32 行逐字对应）。"""
    n = BASE * by + bx
    n_use = min(n, E)
    s = np.arange(E, dtype=np.int64)
    i_of = s // k
    return np.vstack([np.where(s < n_use, i_of, -3),
                      np.where(s < n_use, -1, -2)]), n, n_use


def check(tag, case, cells):
    k = int(case.k)
    E = int(case.m) * k
    bx = int(len(case.ptr_x) - 1)
    by = int(len(case.ptr_y) - 1)
    exp, n, n_use = expected_instrument(E, k, bx, by)
    got = run_kernel(case, tag)
    if got is None:
        return False
    ok = True
    # ① 槽级形态：前 n_use 槽 (i,-1)，其余 (-3,-2)
    if got.shape != exp.shape or not np.array_equal(got, exp):
        bad = int((got != exp).sum())
        print('  FAIL[%s] 槽级形态不符：%d 个元素' % (tag, bad))
        ok = False
    # ② 与 golden 的逐元素 matched（golden 形态：命中 (i,j>=0)，空槽 (-1,-1)）
    for cell in cells:
        want = api.golden(case, cell)
        matched = int((got == want).sum())
        prec = matched / float(2 * E)
        flag = 'OK  ' if matched == n_use else 'FAIL'
        if matched != n_use:
            ok = False
        print('  %s[%s] E=%-4d bx=%d by=%d N=%-4d (%s)  cell=%-32s matched=%-4d precision=%.8f'
              % (flag, tag, E, bx, by, n, '退化⇒全槽 (i,-1)' if n_use == E else 'N<E',
                 cell, matched, prec))
        if E == 2400 and matched == n_use:
            print('        ⇒ 预期平台读数：precision = %d/4800 = %.8f' % (n_use, n_use / D1))
    return ok


def main():
    print('== v215-bxby 端到端验证（真 kernel，非 numpy 模拟）==')
    print('   kernel = %s' % KERNEL.relative_to(ROOT))
    print('   golden 只有 jframe=global 的格（row0=i、row1=j>=0、空槽 (-1,-1)），'
          '与"已证实形态"一致')
    cells = ['suffix-attrlocal-global-scan', 'full-none-global-scan',
             'closed-attrlocal-global-scan']
    all_ok = True
    # 1) 用例 1 形状：M=75, K=32, bx=by=1 ⇒ E=2400, N=65
    case = api.Case(api.gen_case(seed=215001, n=300, m=75, d=2, bx=1, by=1, k=32, r=1.0))
    all_ok &= check('case1like', case, cells)
    # 2) 多批：bx=3, by=5 ⇒ N=323（E 仍 2400）
    case2 = api.Case(api.gen_case(seed=215002, n=300, m=75, d=2, bx=3, by=5, k=32, r=1.0))
    all_ok &= check('multi', case2, cells)
    # 3) 退化：E=20, bx=by=8 ⇒ N=520 >= E ⇒ 全槽 (i,-1)，matched=E=20，precision=0.5
    case3 = api.Case(api.gen_case(seed=215003, n=40, m=5, d=2, bx=8, by=8, k=4, r=1.0))
    all_ok &= check('degenerate', case3, cells)
    print('RESULT:', 'PASS' if all_ok else 'FAIL')
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())
