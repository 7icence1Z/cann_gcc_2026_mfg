"""audit218 —— 只读复核脚本（不改任何既有文件）。

用法：
    python build/audit218/verify218.py > build/audit218/verify218.log 2>&1

它只做五件事，全部用 tools/radius_ref.py 的语义格当"假设的 golden"：
  A. 批 0 查询上 v169 与 v218 是否逐元素相同（S3/S4 的结构前提）。
  B. v169 的覆盖面是否被"池 = 全数组"钉死（u/E = 1 - e/E）。
  C. S3 / S4 / S2 三条故事在同一实例上预测 v169 / v218 / v219 各读多少。
  D. 记账恒等式 2Ep = 2e + 2r + x 的复核（x = 恰好一个元素相等的半对）。
  E. 文字版：u/r/e 的界与 f0 的换算表。
不写 build/shotlog.tsv，不改 tools/*.py。
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np  # noqa: E402
import radius_ref as R  # noqa: E402

g = R.golden

C169 = 'full-attrlocal-global-scan'      # v169 全量窗 + 全局 row1 + 扫描序
C218 = 'wrap-attrlocal-global-scan'      # v218 环绕   + 全局 row1 + 扫描序
C219 = 'wrap-attrlocal-local-scan'       # v219 环绕   + 局部 row1
C51 = 'wrap-attrlocal-global-scanidx'    # S4 的 golden：环绕截断后按 j 升序输出
C52 = 'wrap-attrlocal-local-scanidx'


def score(ours, gold):
    a = np.asarray(ours).reshape(-1)
    b = np.asarray(gold).reshape(-1)
    if a.size == 0:
        return 1.0
    return float(np.count_nonzero(a == b)) / float(a.size)


def decompose(ours, gold):
    """把元素级 matched 拆成 u / r / e / x。"""
    o = np.asarray(ours).reshape(2, -1)
    gg = np.asarray(gold).reshape(2, -1)
    e_slots = int(np.count_nonzero((o[0] < 0) & (gg[0] < 0)))
    u_slots = int(np.count_nonzero((o[0] >= 0) & (gg[0] >= 0)))
    eq0 = (o[0] == gg[0]) & (o[0] >= 0)
    eq1 = (o[1] == gg[1]) & (o[0] >= 0)
    r_slots = int(np.count_nonzero(eq0 & eq1))
    x_elems = int(np.count_nonzero(eq0 ^ eq1))
    E = o.shape[1]
    matched = int(np.count_nonzero(o == gg))
    lhs = 2 * e_slots + 2 * r_slots + x_elems
    return dict(E=E, u=u_slots, r=r_slots, e=e_slots, x=x_elems,
                matched=matched, resid=matched - lhs,
                p=(matched / (2.0 * E)) if E else 1.0)


def b_of_i(case):
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if py.size < 2:
        py = np.array([0, len(case.y)], dtype=np.int64)
    by = py.size - 1
    b = np.searchsorted(py, np.arange(len(case.y), dtype=np.int64), side='right') - 1
    return np.clip(b, 0, by - 1), py


def s2_golden(case, shift):
    """S2 的 golden 仿真：b>=1 与 v218 逐元素相同，b=0 用一个错位起点冒充。

    这不是矩阵格；S2 的要点只是"批 0 与 v218 不同、b>=1 与 v218 相同"，
    下面 C 节会同时给两种错法，证明结论不依赖具体错法。
    """
    k = int(case.k)
    out = np.array(g(case, C218), copy=True)
    m = len(case.y)
    n = int(case.x.shape[0])
    b, _py = b_of_i(case)
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    c2 = types.SimpleNamespace(x=case.x, y=case.y, k=case.k, r=case.r,
                               ptr_y=case.ptr_y, ignore_same=case.ignore_same,
                               ptr_x=np.array(px, copy=True))
    c2.ptr_x[0] = min(int(c2.ptr_x[0]) + shift, n)
    alt = g(c2, dict(window='wrap', excl='attrlocal', jframe='global',
                     order='scan', start='px', batch='py', beyond='empty', fill=-1))
    for i in range(m):
        if b[i] == 0:
            out[:, i * k:(i + 1) * k] = alt[:, i * k:(i + 1) * k]
    return out


def f0_of(case, ours, gold):
    """批 0 查询贡献的"两边都非空"槽 / 全部 u（= 批 0 的槽占比 f0）。"""
    b, _py = b_of_i(case)
    k = int(case.k)
    o = np.asarray(ours).reshape(2, -1)
    gg = np.asarray(gold).reshape(2, -1)
    tot = 0
    b0 = 0
    for i in range(len(case.y)):
        sl = slice(i * k, (i + 1) * k)
        nz = int(np.count_nonzero((o[0, sl] >= 0) & (gg[0, sl] >= 0)))
        tot += nz
        if b[i] == 0:
            b0 += nz
    return (b0 / float(tot)) if tot else float('nan')


def main():
    print('radius_ref MATRIX cells =', len(R.MATRIX))
    print('cells used:', C169, '|', C218, '|', C219, '|', C51)

    cases = [
        ('dense-B2K4', R.gen_case(101, 40, 12, d=2, bx=2, by=2, k=4, r=0.55)),
        ('dense-B3K6', R.gen_case(104, 90, 18, d=3, bx=3, by=3, k=6, r=0.60)),
        ('mid-B2K8', R.gen_case(201, 120, 24, d=2, bx=2, by=2, k=8, r=0.20)),
        ('mid-B3K4', R.gen_case(202, 120, 24, d=2, bx=3, by=3, k=4, r=0.20)),
        ('sparse-B2K8', R.gen_case(203, 160, 32, d=2, bx=2, by=2, k=8, r=0.16)),
        ('mid3d-B3K8', R.gen_case(204, 200, 40, d=3, bx=3, by=3, k=8, r=0.30)),
        ('IGN-B2K4', R.gen_case(107, 200, 200, d=2, bx=2, by=2, k=4, r=0.10,
                                same_points=True, ignore_same=True)),
    ]

    print('\n=== A. 批 0 查询：v169 与 v218 是否逐元素相同 ===')
    for name, case in cases:
        k = int(case.k)
        b, _ = b_of_i(case)
        o169, o218 = g(case, C169), g(case, C218)
        same, nb0 = True, 0
        for i in range(len(case.y)):
            if b[i] == 0:
                nb0 += 1
                sl = slice(i * k, (i + 1) * k)
                if not np.array_equal(o169[:, sl], o218[:, sl]):
                    same = False
        print(f'  {name:12s} bx={int(np.asarray(case.ptr_x).size)-1} '
              f'by={int(np.asarray(case.ptr_y).size)-1} k={k:2d} '
              f'批0查询={nb0:2d}/{len(case.y):2d} 逐元素相同={same}')

    print('\n=== B. v169 的覆盖面是否被"池 = 全数组"钉死 ===')
    print('  预期：u_169 + e_golden = E（我们的填充 ⊇ golden 的填充），即 u/E = 1 - e/E')
    for name, case in cases:
        for gold_name in (C219, C51):
            golden = g(case, gold_name)
            d = decompose(g(case, C169), golden)
            print(f'  {name:12s} golden={gold_name:30s} '
                  f'u/E={d["u"]/d["E"]:.5f} e/E={d["e"]/d["E"]:.5f} '
                  f'和={d["u"]/d["E"] + d["e"]/d["E"]:.5f} '
                  f'r/E={d["r"]/d["E"]:.5f} p={d["p"]:.5f}')

    print('\n=== C. 同一实例上三条故事各预测 v169 / v218 / v219 读多少 ===')
    hdr = (f'  {"case":12s} {"f0":>7s} {"u/E":>7s} {"r/E":>7s} {"e/E":>7s} '
           f'{"p169":>7s} {"p218":>7s} {"p219":>7s}')
    for label, gold_name in (('S3: golden = 环绕 + 局部 row1（= v219 的格）', C219),
                             ('S4: golden = 环绕 + 全局 row1 + 升序输出（格 51）', C51)):
        print(f'\n  -- {label}')
        print(hdr)
        for name, case in cases:
            golden = g(case, gold_name)
            o169, o218, o219 = g(case, C169), g(case, C218), g(case, C219)
            d = decompose(o218, golden)
            print(f'  {name:12s} {f0_of(case, o218, golden):7.4f} '
                  f'{d["u"]/d["E"]:7.4f} {d["r"]/d["E"]:7.4f} {d["e"]/d["E"]:7.4f} '
                  f'{score(o169, golden):7.4f} {score(o218, golden):7.4f} '
                  f'{score(o219, golden):7.4f}')
        print(f'  最小 p169 = {min(score(g(c, C169), g(c, gold_name)) for _, c in cases):.4f}'
              f'   最小 p219 = {min(score(g(c, C219), g(c, gold_name)) for _, c in cases):.4f}'
              f'   最大 p219 = {max(score(g(c, C219), g(c, gold_name)) for _, c in cases):.4f}')

    print('\n  -- S2: 批 0 全错（b>=1 与 v218 相同），两种不同错法各算一遍')
    print(hdr)
    for name, case in cases:
        o169, o218, o219 = g(case, C169), g(case, C218), g(case, C219)
        rows = []
        for shift in (2, 5):
            gold2 = s2_golden(case, shift)
            d = decompose(o218, gold2)
            rows.append((f0_of(case, o218, gold2), d, score(o169, gold2),
                         score(o218, gold2), score(o219, gold2)))
        f0, d, p169, p218, p219 = rows[0]
        alt = ' '.join(f'错法{sh}: p169={r[2]:.4f} p218={r[3]:.4f} p219={r[4]:.4f}'
                       for sh, r in zip((2, 5), rows))
        print(f'  {name:12s} {f0:7.4f} {d["u"]/d["E"]:7.4f} {d["r"]/d["E"]:7.4f} '
              f'{d["e"]/d["E"]:7.4f} {p169:7.4f} {p218:7.4f} {p219:7.4f}   [{alt}]')

    print('\n=== D. 记账恒等式 2Ep = 2e + 2r + x 复核 ===')
    for name, case in cases:
        for gold_name in (C219, C51):
            golden = g(case, gold_name)
            for ours_name in (C169, C218, C219):
                d = decompose(g(case, ours_name), golden)
                assert d['resid'] == 0, (name, ours_name, gold_name, d)
                assert d['x'] <= 2 * (d['u'] - d['r']), (name, d)
        print(f'  {name:12s} 3 候选 × 2 故事 = 6 组全部 resid=0、x<=2(u-r)  OK')

    print('\n=== E. 各故事要求的 f0（及 v169 的读数如何把 f0 钉死） ===')
    gE = 1.0 / 160.0
    p218, p169 = 0.7125, 0.50625
    print(f'  记 g = G/E = {gE:.6f}，u/E 取上限 1-g = {1-gE:.6f}（v169/v218 的池 = 全数组）')
    print(f'  p218 = {p218}   p169 = {p169}')
    print('  S3（golden = 环绕 + 局部 row1，批 0 全对）:')
    print(f'    p218 = [(1+f0)(1-g) + 2g]/2  =>  f0 = {2*p218/(1-gE) - 2*gE/(1-gE) - 1:.6f}')
    print(f'    p169 同式       =>  f0 = {2*p169/(1-gE) - 2*gE/(1-gE) - 1:.6f}   （= 1/159）')
    print(f'    => 两炮要求同一个 shape 常数差 {67/159/ (1/159):.1f} 倍')
    print('  S4（golden = 环绕 + 全局 row1 + 升序）:')
    print(f'    p169 = [u(1+f0) + 2e]/2E  =>  f0 = {2*p169/(1-gE) - 2*gE/(1-gE) - 1:.6f}')
    f0s4 = 1.0 / 159.0
    one_plus_theta = (2 * p218 - 2 * gE - 2 * f0s4 * (1 - gE)) / ((1 - f0s4) * (1 - gE))
    print(f'    p218 = [2f0 u + (1+theta)(1-f0)u + 2e]/2E  =>  1+theta = {one_plus_theta:.6f}'
          f'  => theta = {one_plus_theta - 1:.6f}  => 环绕截断真正生效的槽占比 w = '
          f'{1 - (one_plus_theta - 1):.6f}')
    print('  S2（批 0 全错、b>=1 全对、全局 row1）:')
    print(f'    p218 = [2(1-f0)u + 1*f0 u + 2e]/2E  =>  f0 = '
          f'{2 - (2*p218 - 2*gE)/(1-gE):.6f}')
    print(f'    p169 = [0 + 1*u + 2e]/2E = {(1-gE)/2 + gE:.6f}   （实测 {p169}，差 '
          f'{p169 - ((1-gE)/2 + gE):.6f} = {round((p169 - ((1-gE)/2 + gE))*320):d}/320 个元素）')

    print('\n=== G. v169 内核到底等于哪一格（`seg=false` ⇒ yb=0、xb=0、xe=n） ===')
    print('  内核式：扫 [0,n) 升序；剔除条件是 (j-xb)==(i-yb) = (j==i)（全局号，不是批内号）')
    import numpy as np2

    def v169_kernel(case):
        x = np2.asarray(case.x, dtype=np2.float32)
        y = np2.asarray(case.y, dtype=np2.float32)
        n, m, k = int(x.shape[0]), int(y.shape[0]), int(case.k)
        r2 = np2.float32(case.r) * np2.float32(case.r)
        out = np2.full((2, m * k), -1, dtype=np2.int64)
        for i in range(m):
            cnt = 0
            for j in range(n):
                if case.ignore_same and j == i:
                    continue
                d2 = np2.float32(0.0)
                for dd in range(x.shape[1]):
                    t = x[j, dd] - y[i, dd]
                    d2 += t * t
                if d2 <= r2:
                    if cnt < k:
                        out[0, i * k + cnt] = i
                        out[1, i * k + cnt] = j
                        cnt += 1
                    else:
                        break
        return out

    for name, case in cases:
        if not case.ignore_same:
            continue
        kk = v169_kernel(case)
        c2 = g(case, 'full-global-global-scan')
        c39 = g(case, 'full-attrlocal-global-scan')
        print(f'  {name:12s} 内核式 vs full-global-global-scan: 差 '
              f'{int(np.count_nonzero(kk != c2))} 元素；vs full-attrlocal-global-scan: 差 '
              f'{int(np.count_nonzero(kk != c39))} 元素')
        print(f'  {"":12s} full-global-global-scan vs full-attrlocal-global-scan: 差 '
              f'{int(np.count_nonzero(c2 != c39))} 元素（by>1 且两点集重叠时才非零）')

    print('  -- 关键：把 ptr_y 的划分改成与 ptr_x 不同（点集仍相同）')
    for name, case in cases:
        if not case.ignore_same:
            continue
        c2 = case
        m = int(np.asarray(case.y).shape[0])
        skewed = np.array([0, max(1, m // 5), m], dtype=np.int64)
        cpy = types.SimpleNamespace(x=np.array(case.x, copy=True),
                                    y=np.array(case.y, copy=True),
                                    k=case.k, r=case.r,
                                    ptr_x=np.array(case.ptr_x, copy=True),
                                    ptr_y=skewed, ignore_same=True)
        kk = v169_kernel(cpy)
        c2o = g(cpy, 'full-global-global-scan')
        c39o = g(cpy, 'full-attrlocal-global-scan')
        print(f'  {name:12s} ptr_x={np.asarray(cpy.ptr_x).tolist()} ptr_y={skewed.tolist()}  '
              f'内核式 vs 全局剔除格: 差 {int(np.count_nonzero(kk != c2o))} 元素；'
              f'内核式 vs 批内剔除格: 差 {int(np.count_nonzero(kk != c39o))} 元素；'
              f'两格互差 {int(np.count_nonzero(c2o != c39o))} 元素')

    print('\n=== F. u/r 的界（全部与 E 无关） ===')
    print(f'   u/E <= 1 - G/E                     = {1-gE:.6f}')
    print(f'   u/E >= p - e/E >= p - G/E          = {p218-gE:.6f}   （覆盖下界）')
    print(f'   r/E >= 2p - u/E - 2e/E >= 2p-1-G/E = {2*p218-1-gE:.6f}   （联合约束紧界）')
    print(f'   r/E >= 2p - 1 - 2G/E               = {2*p218-1-2*gE:.6f}   （只用 u<=1 的松界）')
    for uu in (0.99375, 0.95, 0.9, 0.8, 0.70625):
        print(f'   u/E={uu:.5f}  =>  r/E >= {2*p218-uu-2*gE:.6f}')


if __name__ == '__main__':
    main()
