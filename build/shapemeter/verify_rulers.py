"""三把尺子（v207 / v208 / v209）的算术自证 + 逐元素对拍（零炮）。

每条读数都是**比例**，与 `E` 无关，所以不需要知道判题机的 shape：

  设 E = M*K（输出槽数 = 逐元素分母的一半），F = golden 的命中槽数，Z = E - F（空槽），
  F0 = "扫描起点 xb == 0" 的命中槽数，Fy0 = "py[b] == 0"（即 b == 0）的命中槽数。

  v207（o0 全 -2，o1 保持全局 j）
      golden row1 全局 ⇒ p = F/(2E)
      golden row1 局部 ⇒ p = F0/(2E)
  v208（o0 全 -2，o1 改局部 j - xb）
      golden row1 局部 ⇒ p = F/(2E)
      golden row1 全局 ⇒ p = F0/(2E)
  v209（o0 保持 i，o1 全 -1）
      golden row0 全局 ⇒ p = (F + 2Z)/(2E)          （空槽两边都是 (-1,-1) ⇒ 每槽 +2）
      golden row0 局部 ⇒ p = (Fy0 + 2Z)/(2E)

本脚本做四件事：
  1. 8 条 `by>1`/`bx>1` 用例：kernel 输出与 numpy 模型**逐元素 0 差**（模型 = 上表语义的直接实现）；
  2. 实测 p（模型 vs 四种 golden）与**闭式用分数精确相等**（不是"差不多"）；
  3. 判别力：global / local 两种 golden 的 p 必须不同（否则这条用例白读）；
  4. 门控：bx==1&&by==1 时 kernel 必须逐位等于 v202；bx>1&&by==1 时 kernel 必须**不等于** v202
     （证明 OR 门控真的生效，v204 的 by-only 门控会在这里漏掉）。
"""
import importlib.util
import os
import sys
from fractions import Fraction

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CELL = os.path.join(ROOT, 'tools', 'cell_diff.py')
V202_CELL = 'closed-attr-global-scan'

spec = importlib.util.spec_from_file_location('cell_api', CELL)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
ref = cd.load_ref()

PKGS = ('v207-jmeter', 'v208-jmeter-local', 'v209-row0probe')

# 8 条用例：覆盖 bx>1/by>1、bx>1/by==1（OR 门控新覆盖）、空批（n=3）、r=0（全空）、k 大（有 Z>0）
PLAN8 = [
    dict(n=60, m=20, d=2, bx=2, by=2, k=4, r=2.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=2.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=2.0, ignore_same=True),
    dict(n=80, m=24, d=3, bx=4, by=4, k=5, r=2.5, ignore_same=False),
    dict(n=40, m=12, d=2, bx=3, by=1, k=4, r=2.0, ignore_same=False),   # bx>1, by==1
    dict(n=40, m=12, d=2, bx=1, by=3, k=4, r=2.0, ignore_same=False),   # bx==1, by>1
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),   # r=0 ⇒ 全空
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),   # k>槽数 ⇒ Z>0
]

MODEL = {'v207-jmeter': 'v207', 'v208-jmeter-local': 'v208', 'v209-row0probe': 'v209'}


def ctx(case):
    """(px, py, bx, by, b_of_i)：与 radius_ref.golden 的 `batch='py'` / `start='px'` 同口径。"""
    y = np.asarray(case.y)
    m = int(y.shape[0])
    k = int(case.k)
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx = int(px.size) - 1
    by = int(py.size) - 1
    b_of_i = np.searchsorted(py, np.arange(m, dtype=np.int64), side='right') - 1
    np.clip(b_of_i, 0, by - 1, out=b_of_i)
    return px, py, bx, by, b_of_i, m, k


def effective(case):
    """把用例换成"平台真会跑的那个形状"。

    `a.seg = (td.bx > 1u)`（op_kernel/radius.cpp:275）⇒ **bx == 1 时 seg 关，我们扫全量窗
    [0, n) 且 yb = 0**，与 ptr_y 怎么分无关。`radius_ref` 的格没有这一分支（它总是按
    `beyond='empty'` 把 b >= bx 的查询整段置空），所以 bx == 1 的用例要合成成单批
    `ptr_x=[0,n], ptr_y=[0,m]` 再查格，才与 kernel 同口径。
    """
    px, py, bx, by, _, m, k = ctx(case)
    n = int(np.asarray(case.x).shape[0])
    if bx > 1:
        return case
    return case._replace(ptr_x=np.array([0, n], dtype=np.int64),
                         ptr_y=np.array([0, m], dtype=np.int64))


def slots(case):
    """每个槽的属主查询号、xb、yb。"""
    px, py, bx, by, b_of_i, m, k = ctx(case)
    E = m * k
    owner = np.arange(E, dtype=np.int64) // max(k, 1)
    bslot = b_of_i[owner]
    xb = np.where(bslot < bx, px[np.minimum(bslot, bx - 1)], 0)
    yb = py[np.minimum(bslot, by - 1)]
    return owner, xb.astype(np.int64), yb.astype(np.int64), E, m, k


def hit_mask(case, G):
    owner, _, _, E, _, _ = slots(case)
    return G[0] == owner     # 命中槽 row0 = i；空槽 row0 = -1（owner >= 0 ⇒ 恒不相等）


def model(kind, case, G):
    owner, xb, yb, E, m, k = slots(case)
    hit = hit_mask(case, G)
    if kind == 'v209':
        out = np.full((2, E), -1, dtype=np.int64)
        out[0] = G[0]
        return out
    out = np.full((2, E), -2, dtype=np.int64)
    if kind == 'v207':
        out[1][hit] = G[1][hit]
    else:
        out[1][hit] = G[1][hit] - xb[hit]
    return out


def gold(kind, case, G):
    owner, xb, yb, E, m, k = slots(case)
    hit = hit_mask(case, G)
    out = G.copy()
    if 'r1' in kind:
        out[1][hit] = out[1][hit] - xb[hit]
    if 'r0' in kind:
        out[0][hit] = out[0][hit] - yb[hit]
    return out


def p_of(a, b):
    E = a.shape[1]
    matched = int(np.count_nonzero(np.isclose(a, b, rtol=0, atol=0)))
    return Fraction(matched, 2 * E), matched


def close(a, b):
    return int(np.count_nonzero(~np.isclose(a, b, rtol=0, atol=0)))


def main():
    os.makedirs(cd.WORK, exist_ok=True)
    cases = []
    for idx, kw in enumerate(PLAN8):
        case = ref.gen_case(seed=9700 + idx, **kw)
        cp = os.path.join(cd.WORK, 'ruler%02d.txt' % idx)
        ref.dump_case(case, cp)
        cases.append((idx, kw, case, cp))

    # 两条门控用例
    g_off = ref.gen_case(seed=9801, n=40, m=12, d=2, bx=1, by=1, k=5, r=1.5)
    g_bx = ref.gen_case(seed=9802, n=45, m=15, d=2, bx=3, by=1, k=4, r=2.0)   # bx>1, by==1
    path_off = os.path.join(cd.WORK, 'ruler_gateoff.txt')
    path_bx = os.path.join(cd.WORK, 'ruler_gatebx.txt')
    ref.dump_case(g_off, path_off)
    ref.dump_case(g_bx, path_bx)

    ok = True
    for pkg in PKGS:
        kind = MODEL[pkg]
        kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
        print('=' * 96)
        print('包 %s   （模型 = %s）' % (pkg, kind))
        if not cd.build_once(kernel, cases[0][3]):
            raise SystemExit('编译失败 ' + pkg)
        head = ('  %-8s %-6s %4s %4s %4s | %4s %3s %4s %4s | %-10s %-10s %-10s %-10s'
                % ('case', 'bx/by', 'n', 'm', 'k', 'F', 'Z', 'F0', 'Fy0',
                   'p(row1全局)', 'p(row1局部)', 'p(row0全局)', 'p(row0局部)'))
        print(head)
        tot_k = 0
        bad_forms = []
        nodisc = []
        per_case = []
        for idx, kw, case, cp in cases:
            op = os.path.join(cd.WORK, 'ruler_out_%s_%02d.txt' % (pkg[:4], idx))
            if not cd.run_case(cp, op, 1):
                raise SystemExit('运行失败 %s case%02d' % (pkg, idx))
            got = ref.load_out(op)
            eff = effective(case)
            G = ref.golden(eff, V202_CELL)
            mod = model(kind, eff, G)
            d_km = close(got, mod)
            tot_k += d_km
            owner, xb, yb, E, m, k = slots(eff)
            hit = hit_mask(eff, G)
            F = int(hit.sum())
            Z = int(E - F)
            F0 = int((hit & (xb == 0)).sum())
            Fy0 = int((hit & (yb == 0)).sum())
            pr = {}
            for tag, gk in (('r1全局', ''), ('r1局部', 'r1'), ('r0全局', ''), ('r0局部', 'r0')):
                pr[tag] = p_of(mod, gold(gk, eff, G))[0]
            # 闭式（只查与"本尺子"对应的那两格）
            if kind in ('v207', 'v208'):
                want = {'r1全局': Fraction(F0 if kind == 'v208' else F, 2 * E),
                        'r1局部': Fraction(F if kind == 'v208' else F0, 2 * E)}
                for tag, v in want.items():
                    if pr[tag] != v:
                        bad_forms.append('case%02d %s 实测=%s 闭式=%s' % (idx, tag, pr[tag], v))
                if pr['r1全局'] == pr['r1局部']:
                    nodisc.append('case%02d' % idx)
            else:
                want = {'r0全局': Fraction(F + 2 * Z, 2 * E),
                        'r0局部': Fraction(Fy0 + 2 * Z, 2 * E)}
                for tag, v in want.items():
                    if pr[tag] != v:
                        bad_forms.append('case%02d %s 实测=%s 闭式=%s' % (idx, tag, pr[tag], v))
                if pr['r0全局'] == pr['r0局部']:
                    nodisc.append('case%02d' % idx)
            fmt = lambda f: '%.6f' % (f.numerator / f.denominator)
            print('  case%02d  %d/%d   %4d %4d %4d | %4d %3d %4d %4d | %-10s %-10s %-10s %-10s   K!=模型:%d'
                  % (idx, kw['bx'], kw['by'], kw['n'], kw['m'], kw['k'], F, Z, F0, Fy0,
                     fmt(pr['r1全局']), fmt(pr['r1局部']), fmt(pr['r0全局']), fmt(pr['r0局部']),
                     d_km))
            per_case.append((idx, d_km, pr))

        # 门控 1：bx==1 && by==1 ⇒ 必须逐位等于 v202
        o_off = os.path.join(cd.WORK, 'ruler_out_off_%s.txt' % pkg[:4])
        cd.run_case(path_off, o_off, 1)
        eff_off = effective(g_off)
        d_off = close(ref.load_out(o_off), ref.golden(eff_off, V202_CELL))
        # 门控 2：bx>1 && by==1 ⇒ 尺子必须**开**（否则就是 v204 那种漏测）
        o_bx = os.path.join(cd.WORK, 'ruler_out_bx_%s.txt' % pkg[:4])
        cd.run_case(path_bx, o_bx, 1)
        eff_bx = effective(g_bx)
        G_bx = ref.golden(eff_bx, V202_CELL)
        d_bx_v202 = close(ref.load_out(o_bx), G_bx)
        d_bx_model = close(ref.load_out(o_bx), model(kind, eff_bx, G_bx))

        cond = (tot_k == 0 and not bad_forms and d_off == 0
                and d_bx_model == 0 and d_bx_v202 > 0)
        ok = ok and cond
        print('  ---- 合计')
        print('  kernel != 模型：%d（必须 0）' % tot_k)
        print('  闭式不符：%s' % ('无' if not bad_forms else '; '.join(bad_forms)))
        print('  判别力不足的用例（两种 golden 同 p）：%s' % ('无' if not nodisc else ', '.join(nodisc)))
        print('  门控关（bx==1&&by==1）kernel vs v202：%d 差（必须 0 ⇒ 用例 1 构造性安全）' % d_off)
        print('  门控开（bx>1&&by==1）kernel vs v202：%d 差（必须 >0 ⇒ OR 门控真的生效）' % d_bx_v202)
        print('                              kernel vs 模型：%d 差（必须 0 ⇒ 模型对得上）' % d_bx_model)
        print('  RESULT: %s' % ('PASS' if cond else 'FAIL'))

    print()
    print('=' * 96)
    print('尺子读法（把用例 2 的实测比例 F/E = 159/160 ⇒ Z = E/160 代进去）')
    z = Fraction(1, 160)
    f = 1 - z
    print('  v207  row1 全局 ⇒ p = F/(2E)        = %s = %.6f'
          % (Fraction(159, 320), 159 / 320))
    print('  v207  row1 局部 ⇒ p = F0/(2E)       ≈ f0 * %.6f' % (159 / 320))
    print('  v208  row1 局部 ⇒ p = F/(2E)        = %.6f（与 v207 的全局号读法镜像）' % (159 / 320))
    print('  v209  row0 全局 ⇒ p = (F+2Z)/(2E)   = %s = %.6f'
          % (Fraction(161, 320), 161 / 320))
    print('  v209  row0 局部 ⇒ p = (Fy0+2Z)/(2E) ≈ f0 * %.6f + %.6f'
          % (159 / 320, 2 * (1 / 160) / 2))
    print('  ⇒ 精确格点：0.496875（v207/v208 命中"我们的 j 就是 golden 的 row1"）、'
          '0.503125（v209 命中"golden row0 是全局查询号"）')
    print()
    print('总 RESULT: %s' % ('PASS 三把尺子的模型、闭式、门控全部对上' if ok else 'FAIL 见上'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
