"""v204-emeter-faithful 的本地自检（从 verify_emeter_end.py 移植，底座 v115 → v202）。

与 v196b 版的差别只有两处：
  * 底座语义格：`suffix-attrlocal-global-scan`（v115 的格）→ `closed-attr-global-scan`（v202 的格）；
  * 新增 D 段：bn>1 时读数也必须 = C（探针按"槽号 = 属主查询号 * K + c"写，与核数无关）。

做四件事：
1. gen_case() 造 bx>1/by>1 与 bx==1&&by==1 用例，dump_case 落盘；
2. 用 radius_hostsim.py --io-case 跑**真 kernel**（v204），load_out 读回；
3. 断言：
   a. 输出**逐元素**等于构造式（A 区 [E-C, E) = (i,-1)，B 区 = (-3,-2)）⇒ 探针没写错位置；
   b. 对 H_global（row0 全局号）的金标，matched = C 精确成立（与填充率无关）⇒ p = C/(2E)；
   c. 对 H_local_both（row0 = i - py[b]）的金标，matched = A 区空槽数 ⇒ p ∈ {0, 1/(2E)}；
   d. bx==1 && by==1 用例：门控没开 ⇒ 与 v202 语义逐位相同（用例 1 不受影响）；
   e. bx>1 && by==1 用例（第二版补测）：OR 门控**必须开** ⇒ 输出等于构造式、且不等于 v202 语义。
      旧版门控 `a.by > 1` 在这一形状上整例漏测（平台真门控是 `args_.seg = (td.bx > 1u)`）。
"""
import importlib.util
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
WORK = os.path.join(ROOT, 'build', 'shapemeter', '_v204_work')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v204-emeter-faithful', 'op_kernel',
                      'radius.cpp')
BASE_CELL = 'closed-attr-global-scan'      # v202 的语义格 = v204 的底座

spec = importlib.util.spec_from_file_location('ref_api', REF)
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)

os.makedirs(WORK, exist_ok=True)
FAIL = []


def check(cond, msg):
    print(('  [ ok ] ' if cond else '  [FAIL] ') + msg)
    if not cond:
        FAIL.append(msg)


def run_kernel(case_path, out_path, bn=1):
    """借 hostsim 编一次、跑一次（--io-case 路径与 cell_diff 相同）。"""
    r = subprocess.run([sys.executable, HOSTSIM, '--kernel', KERNEL,
                        '--io-case', case_path, '--io-out', out_path,
                        '--io-bn', str(bn)],
                       capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    if r.returncode != 0 or not os.path.exists(out_path):
        raise SystemExit('hostsim 构建/运行失败 rc=%d:\n%s\n%s'
                         % (r.returncode, (r.stdout or '')[-2500:], (r.stderr or '')[-2500:]))


def expected_probe(case):
    """设计式：A 区 [E-C, E) = (i,-1)，B 区 = (-3,-2)，i 是槽的属主查询号。"""
    m, k = len(case.y), case.k
    E = m * k
    C = min(40, E // 2)
    out = np.empty((2, E), dtype=np.int64)
    for i in range(m):
        for c in range(k):
            s = i * k + c
            if s >= E - C:
                out[0, s] = i
                out[1, s] = -1
            else:
                out[0, s] = -3
                out[1, s] = -2
    return out, E, C


def score(got, want):
    """逐元素 np.isclose（判题口径），total = 2E。"""
    return int(np.isclose(got, want, rtol=0, atol=0).sum())


def golden_local_both(case):
    """把 H_global 金标的 row0 从全局 i 换成批内 i - py[b]（H_local_both）。"""
    g = ref.golden(case, BASE_CELL).copy()
    py = [int(v) for v in case.ptr_y]
    for i in range(len(case.y)):
        b = max(int(np.searchsorted(py, i, side='right')) - 1, 0)
        r0 = g[0, i * case.k:(i + 1) * case.k]
        r0[r0 >= 0] -= py[b]
    return g


def main():
    print('== A. by>1 用例：探针结构与两条读法（底座 v202 = 闭窗 + 全局剔除 + r 门控）')
    variants = [
        # py = [0,5,48] != px = [0,24,60]：H_local_both 才有眼
        dict(seed=2041, n=60, m=48, d=2, bx=2, by=2, k=4, r=1e30,
             counts_x=[24, 36], counts_y=[5, 43]),
        dict(seed=2042, n=40, m=80, d=3, bx=3, by=3, k=4, r=1e30),
        # E = M*K = 160 ⇒ p = 40/320 = 0.12500（用例 2 的主假设）
        dict(seed=2043, n=12, m=40, d=2, bx=2, by=2, k=4, r=1e30),
        dict(seed=2044, n=30, m=64, d=2, bx=4, by=4, k=4, r=1e30),
        dict(seed=2045, n=30, m=64, d=2, bx=4, by=4, k=4, r=1.0),
        # r = 1e-30：底座 v202 的门控会开（r > 0），探针不读 r ⇒ 读数必须不变
        dict(seed=2046, n=30, m=64, d=2, bx=2, by=2, k=4, r=1e-30),
    ]
    for kw in variants:
        case = ref.gen_case(**kw)
        cp = os.path.join(WORK, 'case_%d.txt' % kw['seed'])
        op = os.path.join(WORK, 'out_%d.txt' % kw['seed'])
        ref.dump_case(case, cp)
        run_kernel(cp, op)
        got = ref.load_out(op)
        exp, E, C = expected_probe(case)
        tag = 'seed=%d n=%d m=%d k=%d by=%d r=%g py=%s' % (
            kw['seed'], len(case.x), len(case.y), case.k, len(case.ptr_y) - 1,
            kw['r'], [int(v) for v in case.ptr_y])
        want_global = ref.golden(case, BASE_CELL)
        want_local = golden_local_both(case)
        m_g = score(got, want_global)
        m_l = score(got, want_local)
        region = np.arange(E - C, E)
        empt = int((want_global[:, region] == -1).all(axis=0).sum())
        print('  -- %s  E=%d C=%d' % (tag, E, C))
        check(np.array_equal(got, exp), '    探针输出 == 设计式（逐元素）')
        check(m_g == C, '    H_global  => matched=%d == C=%d  (p=%.5f，E=20/p 即 %.4f)'
              % (m_g, C, m_g / (2 * E), 20.0 / (m_g / (2 * E))))
        check(m_l == empt,
              '    H_local_both => matched=%d == A 区空槽数=%d  (p=%.5f)'
              % (m_l, empt, m_l / (2 * E)))
        if empt < C:
            check(m_l < m_g, '    两条读法可分辨（%d vs %d）' % (m_l, m_g))
        else:
            print('  [note] A 区 %d 槽全是空槽 ⇒ 两条读法在本例上退化（探针变瞎，见 C 段）' % C)

    print()
    print('== B. bx==1 && by==1 用例：门控不开 ⇒ 与 v202 语义逐位相同（用例 1 不受影响）')
    for kw in [dict(seed=2047, n=50, m=16, d=2, bx=1, by=1, k=4, r=1e30),
               dict(seed=2048, n=7, m=3, d=3, bx=1, by=1, k=32, r=0.7),
               dict(seed=2049, n=40, m=10, d=2, bx=1, by=1, k=6, r=0.0)]:
        case = ref.gen_case(**kw)
        cp = os.path.join(WORK, 'b1_%d.txt' % kw['seed'])
        op = os.path.join(WORK, 'b1out_%d.txt' % kw['seed'])
        ref.dump_case(case, cp)
        run_kernel(cp, op)
        got = ref.load_out(op)
        exp, E, C = expected_probe(case)
        want = ref.golden(case, BASE_CELL)
        print('  -- seed=%d n=%d m=%d k=%d r=%g by=1' % (kw['seed'], len(case.x),
                                                        len(case.y), case.k, kw['r']))
        check(not np.array_equal(got, exp), '    探针未生效（bx==1 && by==1 ⇒ 门控关）')
        check(np.array_equal(got, want), '    与 v202 语义（%s）逐位相同' % BASE_CELL)

    print()
    print('== E. bx>1 && by==1：OR 门控**必须开**')
    print('   初版门控只写 a.by > 1 ⇒ 这一形状整例漏测（平台 args_.seg = (td.bx > 1u)，'
          'bx>1 才是真门控）。')
    for kw in [dict(seed=2052, n=40, m=16, d=2, bx=3, by=1, k=4, r=1e30),
               dict(seed=2053, n=20, m=10, d=3, bx=2, by=1, k=4, r=0.5)]:
        case = ref.gen_case(**kw)
        cp = os.path.join(WORK, 'bx_%d.txt' % kw['seed'])
        op = os.path.join(WORK, 'bxout_%d.txt' % kw['seed'])
        ref.dump_case(case, cp)
        run_kernel(cp, op)
        got = ref.load_out(op)
        exp, E, C = expected_probe(case)
        want = ref.golden(case, BASE_CELL)
        m_g = score(got, want)
        print('  -- seed=%d n=%d m=%d k=%d r=%g bx=%d by=1 E=%d C=%d  (px=%s)'
              % (kw['seed'], len(case.x), len(case.y), case.k, kw['r'],
                 len(case.ptr_x) - 1, E, C, [int(v) for v in case.ptr_x]))
        check(np.array_equal(got, exp), '    探针生效：输出 == 设计式（逐元素）')
        check(not np.array_equal(got, want),
              '    输出 != v202 语义（证明这一形状真的被测到了）')
        check(m_g == C, '    H_global => matched=%d == C=%d (p=%.5f)'
              % (m_g, C, m_g / (2 * E)))
        print('    [note] by==1 ⇒ yb=0 ⇒ row0 局部号 ≡ 全局号，本形状只验门控、'
              '不验 row0 坐标系')

    print()
    print('== C. 判别力的边界：A 区若全是空槽，H_local_both 也会得到 matched = C（探针变瞎）')
    kw = dict(seed=2050, n=3, m=40, d=2, bx=2, by=2, k=4, r=1e-9)
    case = ref.gen_case(**kw)
    cp = os.path.join(WORK, 'c_%d.txt' % kw['seed'])
    op = os.path.join(WORK, 'cout_%d.txt' % kw['seed'])
    ref.dump_case(case, cp)
    run_kernel(cp, op)
    got = ref.load_out(op)
    exp, E, C = expected_probe(case)
    want_global = ref.golden(case, BASE_CELL)
    want_local = golden_local_both(case)
    region = np.arange(E - C, E)
    empt = int((want_global[:, region] == -1).all(axis=0).sum())
    m_g = score(got, want_global)
    m_l = score(got, want_local)
    print('  -- seed=%d n=%d m=%d k=%d by=%d E=%d C=%d  A 区空槽=%d/%d'
          % (kw['seed'], len(case.x), len(case.y), case.k, len(case.ptr_y) - 1,
             E, C, empt, C))
    check(np.array_equal(got, exp), '    探针输出 == 设计式（逐元素）')
    check(m_g == C, '    H_global  => matched=%d == C=%d' % (m_g, C))
    check(m_l == m_g,
          '    H_local_both => matched=%d **等于** C ⇒ 两条读法在此退化为同一个数'
          % m_l)
    check(np.array_equal(want_global, want_local),
          '    全空金标下两条读法的金标逐位相同（py 减 0 次）')
    print('    ⇒ 判别力 = "A 区被命中槽主导"。用例 2 的填充率 159/160（v186 实测）'
          '\n      ⇒ 40 槽里期望 0.25 个空槽 ⇒ P(A 区无空槽) ≈ %.0f%%'
          % (100 * (159 / 160) ** C))

    print()
    print('== D. 核数无关：bn ∈ {1,3,7,40} 的读数必须完全相同（探针按槽号写，不按块写）')
    kw = dict(seed=2051, n=40, m=40, d=2, bx=2, by=2, k=4, r=1e30)
    case = ref.gen_case(**kw)
    cp = os.path.join(WORK, 'd_%d.txt' % kw['seed'])
    ref.dump_case(case, cp)
    exp, E, C = expected_probe(case)
    ms = []
    for bn in (1, 2, 3, 7, 40):
        op = os.path.join(WORK, 'dout_%d_%d.txt' % (kw['seed'], bn))
        run_kernel(cp, op, bn)
        got = ref.load_out(op)
        m_g = score(got, ref.golden(case, BASE_CELL))
        ms.append((bn, m_g))
        print('  -- bn=%-3d matched=%d  (E=%d C=%d, p=%.5f)'
              % (bn, m_g, E, C, m_g / (2 * E)))
    check(len({m for _, m in ms}) == 1 and ms[0][1] == C,
          '    5 个 bn 读数全同且 = C=%d ⇒ 探针与核数无关' % C)

    print()
    if FAIL:
        print('FAILED %d 项' % len(FAIL))
        for f in FAIL:
            print('  - ' + f)
        return 1
    print('ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
