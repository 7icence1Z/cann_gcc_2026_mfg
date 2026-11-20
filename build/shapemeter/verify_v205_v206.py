"""v205-row1local / v206-localboth 的独立复核（零炮）。

两包的"设计语义"（相对 v202 单变量）：
  v205 = 闭窗 + 全局剔除 `j==i` + **row1 = j - px[b]**（row0 仍 = i）
  v206 = 同上 + **row0 = i - py[b]**

S6 矩阵里**没有** `closed` + `attr`(全局剔除) + `local`(局部 row1) 这一格（只有 `closed-attrlocal-*`），
也不存在 row0 轴，所以按写盘范围**不改** `tools/radius_ref.py`，现场用 ad-hoc 格 +
一次坐标平移，逐元素对拍真 kernel：
  1. 12 条 S6 用例：kernel == 平移模型，**必须 0 差**；
  2. 判别力：模型 vs v202 的格（`closed-attr-global-scan`）**必须不同**（否则"0 差"是恒等式）；
  3. 解释 preflight 里 S6 的读数：model 与最近格 `closed-attrlocal-local-scan` 的差，
     应恰好等于 preflight 报的那个距离（v205=31 / v206=273）——把"我们和 S6 不矛盾"钉死；
  4. by==1：模型与 v202 格恒同（构造性），kernel 与两者逐位相同。
"""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CELL = os.path.join(ROOT, 'tools', 'cell_diff.py')
NEAR = 'closed-attrlocal-local-scan'

spec = importlib.util.spec_from_file_location('cell_api', CELL)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
ref = cd.load_ref()

# v202 的格 = 题面语义（闭窗 + 全局剔除 + 全局坐标系）
V202_CELL = 'closed-attr-global-scan'
# v205 的格 = 同一语义，只把 row1 换成批内局部号
ADHOC5 = dict(window='closed', excl='attr', jframe='local', order='scan',
              beyond='empty', batch='py')

EXPECT_S6 = {'v205-row1local': 31, 'v206-localboth': 273}


def batch_of(py, i):
    b = -1
    for k in range(len(py) - 1):
        if py[k] <= i < py[k + 1]:
            b = k
    return b


def shift_row0(case, arr):
    """把 row0 从全局 i 平移到 i - py[b]（只对命中槽；seg 关时平移量 0）。"""
    M, K = len(case.y), int(case.k)
    px = [int(v) for v in case.ptr_x]
    py = [int(v) for v in case.ptr_y]
    seg = (len(px) - 1) > 1
    a = np.array(arr, dtype=np.int64)
    if a.ndim == 1:
        a = a.reshape(2, -1)
    out = a.copy()
    if not seg:
        return out
    for s in range(out.shape[1]):
        i = int(out[0, s])
        if i < 0:
            continue
        b = batch_of(py, i)
        if b < 0:
            continue
        out[0, s] = i - py[b]
    return out


os.makedirs(cd.WORK, exist_ok=True)
cases = []
for i, kw in enumerate(cd.PLAN):
    case = ref.gen_case(seed=9000 + i, **kw)
    cp = os.path.join(cd.WORK, 'r56case%02d.txt' % i)
    ref.dump_case(case, cp)
    cases.append((i, kw, case, cp))

ok_all = True
for pkg, row0_local in (('v205-row1local', False), ('v206-localboth', True)):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    print('=' * 84)
    print('包: %s   （row0 也换成局部号 = %s）' % (pkg, row0_local))
    if not cd.build_once(kernel, cases[0][3]):
        raise SystemExit('编译失败 ' + pkg)
    tot_k = tot_g = tot_near = 0
    disc = []
    for i, kw, case, cp in cases:
        op = os.path.join(cd.WORK, 'r56_%s_%02d.txt' % (pkg[:4], i))
        if not cd.run_case(cp, op, 1):
            raise SystemExit('运行失败 case%02d' % i)
        got = ref.load_out(op)
        want = ref.golden(case, ADHOC5)
        if row0_local:
            want = shift_row0(case, want)
        w202 = ref.golden(case, V202_CELL)
        near = ref.golden(case, NEAR)
        d_kernel = int(np.count_nonzero(~np.isclose(got, want, rtol=0, atol=0)))
        d_gap = int(np.count_nonzero(~np.isclose(want, w202, rtol=0, atol=0)))
        d_near = int(np.count_nonzero(~np.isclose(want, near, rtol=0, atol=0)))
        tot_k += d_kernel
        tot_g += d_gap
        tot_near += d_near
        if d_gap:
            disc.append('case%02d:%d' % (i, d_gap))
        print('  case%02d bx=%d by=%d k=%d n=%d m=%d  K!=模型: %3d | 模型!=v202格: %3d | 模型!=最近格: %4d'
              % (i, kw['bx'], kw['by'], kw['k'], kw['n'], kw['m'], d_kernel, d_gap, d_near))
    print('  合计：kernel != 平移模型 = %d（必须 0）' % tot_k)
    print('  合计：平移模型 != v202 格 = %d（必须 > 0：否则本检查零判别力）' % tot_g)
    print('  合计：平移模型 != 最近格 %s = %d' % (NEAR, tot_near))
    print('  preflight 报的 S6 距离 = %d ⇒ %s'
          % (EXPECT_S6[pkg], '一致' if tot_near == EXPECT_S6[pkg] else '不一致（要查）'))
    print('  有判别力的用例：%s' % ', '.join(disc) if disc else '  有判别力的用例：无')

    p1 = ref.gen_case(seed=9101, n=40, m=12, d=2, bx=1, by=1, k=5, r=1.5)
    c1 = os.path.join(cd.WORK, 'r56by1.txt')
    o1 = os.path.join(cd.WORK, 'r56by1_out_%s.txt' % pkg[:4])
    ref.dump_case(p1, c1)
    if not cd.run_case(c1, o1, 1):
        raise SystemExit('by1 运行失败')
    g1 = ref.load_out(o1)
    m5 = ref.golden(p1, ADHOC5)
    if row0_local:
        m5 = shift_row0(p1, m5)
    b1 = ref.golden(p1, V202_CELL)
    cond = (tot_k == 0 and tot_g > 0 and tot_near == EXPECT_S6[pkg]
            and bool(np.array_equal(m5, b1)) and bool(np.array_equal(g1, m5))
            and bool(np.array_equal(g1, b1)))
    print('  by==1：模型 vs v202 格逐位相同 ? %s ；kernel 与两者逐位相同 ? %s / %s'
          % (bool(np.array_equal(m5, b1)), bool(np.array_equal(g1, m5)),
             bool(np.array_equal(g1, b1))))
    print('  RESULT: %s' % ('PASS' if cond else 'FAIL'))
    ok_all = ok_all and cond

print()
print('总 RESULT: %s' % ('PASS 两包都是"相对 v202 只换输出坐标系"的单变量实现'
                         if ok_all else 'FAIL 见上'))
sys.exit(0 if ok_all else 1)
