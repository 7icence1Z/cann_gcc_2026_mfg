# -*- coding: utf-8 -*-
"""[qprefetch] 只读探针：比较内核文件的**改动落点**，判断 v1350 该挂哪个父。

用途：task 指定的交付要说明「挂 v1220 还是 v1340」。cells 臂的三个函数
（RadiusCellLoad/Rows/Group/QueryCells）在 v940 上位于 1422-1767 行；
若 v1340 的全部 hunk 都落在这个区间之外，则「v1220 的改动可以机械移植到 v1340」。
"""
import difflib
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

ROOT = Path('ops/radius')
PAIRS = [
    ('v940-c2vec', 'v1220-cellqy'),
    ('v940-c2vec', 'v1340-usprep'),
    ('v1220-cellqy', 'v1350-qprefetch'),
    ('v940-c2vec', 'v1350-qprefetch'),
]


def hunks(a, b):
    la = ROOT / a / 'op_kernel/radius.cpp'
    lb = ROOT / b / 'op_kernel/radius.cpp'
    A = la.read_text(encoding='utf-8', newline='').split('\n')
    B = lb.read_text(encoding='utf-8', newline='').split('\n')
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        out.append((tag, i1 + 1, i2, j1 + 1, j2))
    return len(A), len(B), out


for a, b in PAIRS:
    na, nb, hs = hunks(a, b)
    print(f'=== {a} ({na} 行)  ->  {b} ({nb} 行)')
    for tag, i1, i2, j1, j2 in hs:
        print(f'   {tag:8s} parent L{i1}-{i2}   child L{j1}-{j2}')
    lo = min(h[1] for h in hs)
    hi = max(h[2] for h in hs)
    print(f'   parent 行区间 = [{lo}, {hi}]  '
          f'cells 臂 [1422,1767] 之外? {hi < 1422 or lo > 1767}')
    print()
