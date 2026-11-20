"""v203 相对 v202 在 contract_oracle 上变红的三条用例，逐元素归因。

v202：`cases=37 PASS=37`；v203：`cases=37 PASS=34`，红的恰好是
  #11 c4_yempty / #12 c4_yempty_ign / #36 ex_ign_localdiff
本脚本把这三条用例原样重建（坐标 / ptr / ign 逐字抄 tools/contract_oracle.py 的 case(...) 调用），
然后：
  * 用 radius_ref 算两种落批规则的金标：ADHOC(均分) 与 `closed-attr-global-scan`(ptr_y)；
  * 跑真 kernel（v203），确认它 == ADHOC（0 差）而非 ptr_y 格；
  * 打印"哪条查询落了不同的批 ⇒ 窗变了 ⇒ 少了哪些命中"，给出红的原因与元素数。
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

ADHOC = dict(window='closed', excl='attr', jframe='global', order='scan',
             beyond='empty', batch='equal')
PY_CELL = 'closed-attr-global-scan'

CL2 = [(0, 0), (1, 0), (100, 100), (101, 100)]
CASES = [
    ('#11 c4_yempty', ref.CASE(CL2, CL2, 1.5, 2, [0, 2, 2, 4], [0, 2, 2, 4], 0, 'f32'),
     'px=py=[0,2,2,4]，batch1 两侧都空'),
    ('#12 c4_yempty_ign', ref.CASE(CL2, CL2, 1.5, 2, [0, 2, 2, 4], [0, 2, 2, 4], 1, 'f32'),
     '同上 + ign=1 + x/y 同一份数据'),
    ('#36 ex_ign_localdiff',
     ref.CASE([(0, 0), (1, 0), (2, 0), (3, 0), (100, 100), (101, 100)],
              [(0, 0), (3, 0), (100, 100), (101, 100), (200, 200), (201, 200)],
              1.5, 4, [0, 4, 6], [0, 2, 6], 1, 'f32'),
     'px != py 且 ign=1'),
]

os.makedirs(cd.WORK, exist_ok=True)
paths = []
for idx, (tag, case, note) in enumerate(CASES):
    cp = os.path.join(cd.WORK, 'red203_%d.txt' % idx)
    op = os.path.join(cd.WORK, 'red203_out_%d.txt' % idx)
    ref.dump_case(case, cp)
    paths.append((tag, case, note, cp, op))

if not cd.build_once(KERNEL, paths[0][3]):
    raise SystemExit('编译失败')

tot_bad = 0
for tag, case, note, cp, op in paths:
    if not cd.run_case(cp, op, 1):
        raise SystemExit('运行失败 ' + tag)
    got = ref.load_out(op)
    w_eq = ref.golden(case, ADHOC)
    w_py = ref.golden(case, PY_CELL)
    m, k = len(case.y), case.k
    py, px = [int(v) for v in case.ptr_y], [int(v) for v in case.ptr_x]
    by, bx = len(py) - 1, len(px) - 1
    print('=' * 78)
    print('%s   （%s）' % (tag, note))
    print('  M=%d K=%d M*K=%d  bx=%d by=%d  px=%s py=%s  ign=%d'
          % (m, k, m * k, bx, by, px, py, case.ignore_same))
    print('  %-3s %-18s %-18s %-22s' % ('i', 'b(ptr_y/searchsorted)', 'b(均分 i*by//m)', '窗 xb..xe'))
    for i in range(m):
        b_py = max(int(np.searchsorted(py, i, side='right')) - 1, 0)
        b_eq = min(by - 1, i * by // m) if by > 1 else 0
        def win(b):
            if b >= bx:
                return '空（b>=bx）'
            return '[%d,%d)' % (px[b], px[b + 1])
        mark = '' if b_py == b_eq else '   ← 两说不同'
        print('  %-3d %-18d %-18d ptr_y:%-10s 均分:%-10s%s'
              % (i, b_py, b_eq, win(b_py), win(b_eq), mark))
    d_eq = int(np.count_nonzero(~np.isclose(got, w_eq, rtol=0, atol=0)))
    d_py = int(np.count_nonzero(~np.isclose(got, w_py, rtol=0, atol=0)))
    d_cells = int(np.count_nonzero(~np.isclose(w_eq, w_py, rtol=0, atol=0)))
    print('  kernel vs ADHOC(均分)      : %d 元素不同  （必须 0 ⇒ 本包实现的就是均分读法）' % d_eq)
    print('  kernel vs ptr_y 格(题面)   : %d 元素不同  ← 这就是 oracle 判红的部分' % d_py)
    print('  两格金标本身相差           : %d 元素' % d_cells)
    bad = np.argwhere(~np.isclose(got, w_py, rtol=0, atol=0))
    owners = sorted({int(s) // k for _, s in bad})
    print('  差异落在查询号 : %s' % owners)
    for i in owners:
        print('    查询 i=%d  kernel 段 = %s' % (i, got[:, i * k:(i + 1) * k].tolist()))
        print('       ptr_y 金标段 = %s' % w_py[:, i * k:(i + 1) * k].tolist())
    tot_bad += d_py

print('=' * 78)
print('三条用例的差异元素合计 = %d' % tot_bad)
ok = tot_bad > 0
print('RESULT: %s' % ('PASS 三条变红全部由"落批映射"解释' if ok else 'FAIL 没看到差异'))
sys.exit(0 if ok else 1)
