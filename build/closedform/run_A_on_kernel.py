# -*- coding: utf-8 -*-
"""把构造 A 打进 CPU 内核壳（tools/contract_oracle.py 的 g++ harness）里跑我们的 kernel 本体。

它验的是**算法与槽位跨度**，不验真机写回（写回只能在设备上验）。
判据：构造 A 的闭式答案 (i, 4g(i)+c)；任何偏差都能直接说出
  * 差在 row0 还是 row1
  * 差在哪个批（批 1 = 全局号与局部号相差 px[1]=80）
  * 首个错槽下标

用法： python build/closedform/run_A_on_kernel.py [kernel.cpp ...]
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, HERE)

import contract_oracle as CO    # noqa: E402
import gen_A                    # noqa: E402

KERNELS = [
    'ops/radius/v218-wrapscan/op_kernel/radius.cpp',
    'ops/radius/v247-onecore/op_kernel/radius.cpp',
]


def classify(c, got):
    """把一组失配归类成"row0 / row1 / 批号偏移"。"""
    M, K = gen_A.M, gen_A.K
    _c, out0, out1, g, _a = gen_A.build(c['_seed'], bool(c['fp16']))
    want = np.array(out0 + out1, dtype=np.int64)
    if np.array_equal(want, got):
        return 'EXACT 与闭式解逐元素相同'
    S = M * K
    rows = []
    for name, base in (('row0', 0), ('row1', S)):
        d = np.nonzero(want[base:base + S] != got[base:base + S])[0]
        if len(d) == 0:
            rows.append('%s 全对' % name)
            continue
        slots = [int(x) for x in d]
        batches = sorted(set(CO.batch_of(c['py'], s // K) for s in slots))
        delta = sorted(set(int(want[base + s]) - int(got[base + s]) for s in slots))
        rows.append('%s 错 %d 槽（批 %s，want-got=%s，首错 slot=%d）'
                    % (name, len(slots), batches if len(batches) < 4 else '多', delta[:4], slots[0]))
    return 'MISMATCH ; '.join(rows)


def main(argv):
    kernels = argv[1:] or KERNELS
    seeds = [0, 1, 2, 3]
    cases = []
    for s in seeds:
        c, _o0, _o1, _g, _a = gen_A.build(s, False)
        c['_seed'] = s
        cases.append(c)
    wd = os.path.join(ROOT, 'build', 'closedform', '_harness')
    os.makedirs(wd, exist_ok=True)
    allok = True
    for kpath in kernels:
        full = os.path.join(ROOT, kpath)
        if not os.path.exists(full):
            print('跳过（不存在）:', kpath)
            continue
        print('=== %s ===' % kpath)
        path = CO.gen_harness(cases, full, wd)
        txt = CO.build_and_run(path, wd)
        got = CO.parse_out(txt)
        if not got:
            print('  ⛔ harness 无输出'); print((txt or '')[:800]); allok = False
            continue
        for (idx, bn), rec in sorted(got.items()):
            c = cases[idx]
            verdict = classify(c, rec['out'])
            flag = '' if verdict.startswith('EXACT') else '  <== 有差'
            can = rec['CAN']
            print('  seed=%d bn=%-3d CAN=%-2d  %s%s' % (c['_seed'], bn, can, verdict, flag))
            if not verdict.startswith('EXACT'):
                allok = False
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
