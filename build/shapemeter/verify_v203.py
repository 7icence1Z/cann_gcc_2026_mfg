"""v203-equalbatch 的独立复核：它算的是不是"闭窗 + 均分落批 + 全局剔除 + 全局 row1"。

为什么不用 S6 的 `--cell`：矩阵里**没有** `closed` + 均分落批 的格（只有 v192 的
`suffix-equalbatch-globalj`）。按 lead 的写盘范围（只许 `ops/radius/` 与 `build/shapemeter/`），
本脚本**不改** `tools/radius_ref.py`，而是在这里现场构造一个 ad-hoc 格字典
（`radius_ref.golden()` 明确支持传 dict），逐元素对拍真 kernel：

  ADHOC = dict(window='closed', excl='attr', jframe='global', order='scan',
               beyond='empty', batch='equal')
  ⇒ 语义 = v202 的三处题面修正 + "查询 → 批号 = min(by-1, i*by/m)"（本包唯一改动）

做四件事：
  1. 12 条 S6 用例：kernel == ADHOC 逐元素 0 差；
  2. 判别力：ADHOC 与 v202 的格（`closed-attr-global-scan`）在有 by>1 的用例上**必须不同**，
     打印差别元素数 —— 否则"0 差"是恒等式、零信息（AGENTS 教训 11）；
  3. 单独造一条 `ptr_y` 与均分明确打架的用例，逐查询打印两种映射的 b，证明 kernel 跟的是均分；
  4. by==1 上两种映射恒同（构造性），并用 kernel 实测确认。
"""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CELL = os.path.join(ROOT, 'tools', 'cell_diff.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v203-equalbatch', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('cell_api', CELL)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
ref = cd.load_ref()
if ref is None:
    raise SystemExit('ref_api 不可用')

ADHOC = dict(window='closed', excl='attr', jframe='global', order='scan',
             beyond='empty', batch='equal')
V202_CELL = 'closed-attr-global-scan'

os.makedirs(cd.WORK, exist_ok=True)
cases = []
for i, kw in enumerate(cd.PLAN):
    case = ref.gen_case(seed=9000 + i, **kw)
    cp = os.path.join(cd.WORK, 'case%02d.txt' % i)
    ref.dump_case(case, cp)
    cases.append((i, kw, case, cp))

if not cd.build_once(KERNEL, cases[0][3]):
    raise SystemExit('编译失败')

print('== 1/2. 12 条 S6 用例：kernel vs ADHOC(闭窗+均分) vs v202 的格')
tot_kernel = 0
tot_discrimin = 0
for i, kw, case, cp in cases:
    op = os.path.join(cd.WORK, 'v203_out%02d.txt' % i)
    if not cd.run_case(cp, op, 1):
        raise SystemExit('运行失败 case%02d' % i)
    got = ref.load_out(op)
    want_eq = ref.golden(case, ADHOC)
    want_202 = ref.golden(case, V202_CELL)
    d_kernel = int(np.count_nonzero(~np.isclose(got, want_eq, rtol=0, atol=0)))
    d_cells = int(np.count_nonzero(~np.isclose(want_eq, want_202, rtol=0, atol=0)))
    tot_kernel += d_kernel
    tot_discrimin += d_cells
    flag = '  ← 两种落批规则在本例可分' if d_cells else ''
    print('  case%02d bx=%d by=%d k=%d n=%d m=%d  K!=ADHOC: %3d 元素 | ADHOC!=v202格: %3d 元素%s'
          % (i, kw['bx'], kw['by'], kw['k'], kw['n'], kw['m'], d_kernel, d_cells, flag))
print()
print('  合计：kernel != ADHOC 的元素 = %d（必须 0）' % tot_kernel)
print('  合计：ADHOC != v202 格的元素 = %d（必须 > 0：否则本检查无判别力）' % tot_discrimin)

print()
print('== 3. 造一条 ptr_y 与均分打架的用例，逐查询看两种 b')
# counts_y = [2, 6] ⇒ ptr_y = [0, 2, 8]：searchsorted 把 i=2,3 判给批 1，
# 均分 i*2//8 把 i=2,3 判给批 0 ⇒ 这两条查询是唯一能分辨两说的探针。
demo = ref.gen_case(seed=9201, n=8, m=8, d=2, bx=2, by=2, k=2, r=100.0,
                    counts_x=[4, 4], counts_y=[2, 6])
py = [int(v) for v in demo.ptr_y]
by, m = len(py) - 1, len(demo.y)
print('  ptr_y=%s（By=%d, M=%d）' % (py, by, m))
print('  %-3s %-16s %-16s' % ('i', 'searchsorted(ptr_y)', '均分 i*by//m'))
rows = []
for i2 in range(m):
    b_py = max(int(np.searchsorted(py, i2, side='right')) - 1, 0)
    b_eq = min(by - 1, i2 * by // m)
    rows.append((i2, b_py, b_eq))
    print('  %-3d %-16d %-16d %s' % (i2, b_py, b_eq, '← 两说不同' if b_py != b_eq else ''))
diff_q = [r[0] for r in rows if r[1] != r[2]]

cp = os.path.join(cd.WORK, 'demo_eq.txt')
op = os.path.join(cd.WORK, 'demo_eq_out.txt')
ref.dump_case(demo, cp)
if not cd.run_case(cp, op, 1):
    raise SystemExit('demo 运行失败')
got = ref.load_out(op)
w_eq = ref.golden(demo, ADHOC)
w_py = ref.golden(demo, V202_CELL)
print('  kernel == ADHOC(均分) ? %s     kernel == v202 格(searchsorted) ? %s'
      % (bool(np.array_equal(got, w_eq)), bool(np.array_equal(got, w_py))))
print('  两格不同的查询号 = %s（应恰好是上面标出"两说不同"的那些）' % diff_q)

print()
print('== 4. by == 1：两种映射恒同（构造性）')
p1 = ref.gen_case(seed=9101, n=40, m=12, d=2, bx=1, by=1, k=5, r=1.5)
c1 = os.path.join(cd.WORK, 'by1.txt')
o1 = os.path.join(cd.WORK, 'by1_out.txt')
ref.dump_case(p1, c1)
if not cd.run_case(c1, o1, 1):
    raise SystemExit('by1 运行失败')
g1 = ref.load_out(o1)
a1 = ref.golden(p1, ADHOC)
b1 = ref.golden(p1, V202_CELL)
print('  ADHOC vs v202 格金标逐位相同 ? %s' % bool(np.array_equal(a1, b1)))
print('  kernel vs 两格金标 逐位相同 ? %s / %s'
      % (bool(np.array_equal(g1, a1)), bool(np.array_equal(g1, b1))))

ok = (tot_kernel == 0 and tot_discrimin > 0 and np.array_equal(got, w_eq)
      and not np.array_equal(w_eq, w_py) and np.array_equal(a1, b1)
      and np.array_equal(g1, a1))
print()
print('RESULT: %s' % ('PASS  v203 = 闭窗 + 均分落批 + 全局剔除 + 全局 row1（12 条 S6 用例 0 差）'
                     if ok else 'FAIL 见上面的数字'))
sys.exit(0 if ok else 1)
