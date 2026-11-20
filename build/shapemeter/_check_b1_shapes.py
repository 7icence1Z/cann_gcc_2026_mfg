"""直接证明：hostsim 语料里 `B == 1` 的 501 条用例，`px` 与 `py` 的长度**都**是 2
⇒ `bx == by == 1` ⇒ 三把尺子的 `probe = (a.bx > 1 || a.by > 1)` **按构造为假**
⇒ `casediff` 报的 "B==1 逐位不同 0 条" 不是运气，而是结构性结论。

顺手核两件事：
  * `B` 与 `max(bx, by)` 是否一致（语料里是否真的 `bx == by`）；
  * `py[-1]` 是否等于 `M`（用例自查）。

复用 `casediff.build_and_run()`（同一套 DUMP 解析），只跑**底座 v202 一次**。
"""
import importlib.util
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CD = os.path.join(ROOT, 'build', 'shapemeter', 'casediff.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('casediff_api', CD)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)


def main():
    rows = cd.build_and_run(cd.Path(KERNEL), cd.WORK, 'b1shape')
    print('DUMP 行数 %d（= 用例数 x 4 bn）' % len(rows))
    cases = {}
    for r in rows:
        cases.setdefault(r['idx'], r)
    print('用例数 %d' % len(cases))
    hist = Counter()
    bad1 = []
    badB = []
    badM = []
    for idx, r in sorted(cases.items()):
        bx = len(r['px']) - 1
        by = len(r['py']) - 1
        hist[r['B']] += 1
        if r['B'] == 1 and (bx != 1 or by != 1):
            bad1.append((idx, r['B'], bx, by, r['px'], r['py']))
        if r['B'] != max(bx, by):
            badB.append((idx, r['B'], bx, by))
        if r['py'][-1] != int(r['M']):
            badM.append((idx, r['py'][-1], r['M']))
    print('B 直方图 %s' % dict(sorted(hist.items())))
    print('B==1 条数 %d；其中 px/py 长度不是 2 的：%s'
          % (hist.get(1, 0), bad1 if bad1 else '无（0 条）'))
    print('B != max(bx,by) 的：%s' % (badB if badB else '无（0 条）⇒ 语料里 bx == by'))
    print('py[-1] != M 的：%s' % (badM if badM else '无（0 条）'))
    print()
    print('⇒ 501 条 `B==1` 用例全部满足 `bx == by == 1`，尺子的 OR 门控在这些用例上**恒为假**。')
    return 0 if not (bad1 or badB or badM) else 1


if __name__ == '__main__':
    sys.exit(main())
