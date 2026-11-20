"""把 `v199` 相对最近格（= `v198` 的格）的差异**逐元素归因**。

命题（写进 `v199-localboth/NOTES.md` 的那句）：
    最近格 `suffix-attrlocal-local-scan` 差 243 个元素，
    这 243 个**全部落在 `yb != 0` 的批上**，且**全是 row0 差**（`got[0] - want[0] == +py[b]`，row1 一个都不差）。

做法：直接借 `tools/cell_diff.py` 的 12 条用例计划与编译/运行流程，逐用例拆开差异。
"""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CELL = os.path.join(ROOT, 'tools', 'cell_diff.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v199-localboth', 'op_kernel', 'radius.cpp')
CELLNAME = 'suffix-attrlocal-local-scan'

spec = importlib.util.spec_from_file_location('cell_api', CELL)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)

ref = cd.load_ref()
if ref is None:
    raise SystemExit('ref_api 不可用')

os.makedirs(cd.WORK, exist_ok=True)
cases = []
for i, kw in enumerate(cd.PLAN):
    case = ref.gen_case(seed=9000 + i, **kw)
    cp = os.path.join(cd.WORK, 'case%02d.txt' % i)
    ref.dump_case(case, cp)
    cases.append((i, kw, case, cp))

if not cd.build_once(KERNEL, cases[0][3]):
    raise SystemExit('编译失败')

total = 0
row1_bad = 0
bad_shift = 0
bad_batch = 0
per_batch = {}
lines = []
for i, kw, case, cp in cases:
    op = os.path.join(cd.WORK, 'v199_out%02d.txt' % i)
    if not cd.run_case(cp, op, 1):
        raise SystemExit('运行失败 case%02d' % i)
    got = ref.load_out(op)
    want = ref.golden(case, CELLNAME)
    k = case.k
    py = list(case.ptr_y)
    d = np.argwhere(~np.isclose(got, want, rtol=0, atol=0))
    if d.size == 0:
        continue
    n0 = int((d[:, 0] == 0).sum())
    n1 = int((d[:, 0] == 1).sum())
    shifts = []
    for row, s in d:
        owner = s // k
        b = max(int(np.searchsorted(py, owner, side='right')) - 1, 0)
        pyb = py[b]
        if row == 1:
            row1_bad += 1
        else:
            # v199 的 row0 = i - py[b]，金标 row0 = i ⇒ want - got 必须恰好 = py[b]
            if want[0, s] - got[0, s] != pyb:
                bad_shift += 1
        if pyb == 0:
            bad_batch += 1
        per_batch[pyb] = per_batch.get(pyb, 0) + 1
        if row == 0:
            shifts.append(pyb)
    total += len(d)
    lines.append('  case%02d bx=%d by=%d k=%d n=%d m=%d  差 %3d 元素（row0 %d / row1 %d）'
                 '  py=%s  行0 位移取值=%s'
                 % (i, kw['bx'], kw['by'], k, len(case.x), len(case.y), len(d), n0, n1,
                    py, sorted(set(shifts))))

print('== v199 vs 最近格 %s（12 条 S6 用例）' % CELLNAME)
for s in lines:
    print(s)
print()
print('  错元素合计        = %d' % total)
print('  row1 错元素       = %d   （必须 0：本包只动 row0）' % row1_bad)
print('  row0 位移 != py[b] 的个数 = %d  （必须 0：纯 row0 差）' % bad_shift)
print('  落在 py[b] == 0 的批上的个数 = %d  （必须 0：只在 yb != 0 的批上）' % bad_batch)
print('  按 py[b] 分布      = %s' % dict(sorted(per_batch.items())))
ok = (total == 243 and row1_bad == 0 and bad_shift == 0 and bad_batch == 0)
print()
print('RESULT: %s' % ('PASS 243 = 纯 row0 差，全在 yb != 0 的批上' if ok else 'FAIL 与 NOTES 的断言不符'))
sys.exit(0 if ok else 1)
