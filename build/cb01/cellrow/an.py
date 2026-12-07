# -*- coding: utf-8 -*-
"""逐槽分析 cells 用例的 A/B 差异（cellrow 自用）。

用法: python -X utf8 -B build/cb01/cellrow/an.py <用例名前缀> [最多列几行]
读 build/research/2dtile/_suite_cells/<pkg>.<case>.{A,B}.txt
输出：差异按 (plane, row, slot) 归类，并给出该行两列的完整槽内容。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_suite_cells')
CASE = {
    'c4like-k64':     (20000,  6000, 64),
    'c4like-dense64': (20000,  6000, 64),
    'c4like-k8':      (16384,  6144, 8),
    'c4like-k128':    (24576,  6144, 128),
    'c4like-d3-k32':  (20000,  6000, 32),
    'c5like-f16-k64': (61440,  5100, 64),
    'c5like-f16-d2':  (61440,  5100, 32),
    'ign-k16':        (20000, 20000, 16),
}


def load(path):
    t = io.open(path, encoding='utf-8').read().split()
    return [int(x) for x in t]


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else 'c5like-f16-d2'
    pkg = sys.argv[2] if len(sys.argv) > 2 else 'v1280-cellrowdma'
    show = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    nm = [k for k in CASE if tag in k]
    assert len(nm) == 1, nm
    nm = nm[0]
    n, m, k = CASE[nm]
    E = m * k
    fa = os.path.join(OUTD, '%s.cells-%s.A.txt' % (pkg, nm))
    fb = os.path.join(OUTD, '%s.cells-%s.B.txt' % (pkg, nm))
    va, vb = load(fa), load(fb)
    assert va[0] == E and vb[0] == E, (va[0], vb[0], E)
    va, vb = va[1:], vb[1:]
    assert len(va) == 2 * E and len(vb) == 2 * E, (len(va), len(vb))
    print('== %s  n=%d m=%d k=%d  E=%d' % (nm, n, m, k, E))
    cls = {}
    rows = {}
    for p in (0, 1):
        for t in range(E):
            a_, b_ = va[p * E + t], vb[p * E + t]
            if a_ == b_:
                continue
            key = (a_ if a_ == -1 else ('id' if a_ >= 0 else a_),
                   b_ if b_ == -1 else ('id' if b_ >= 0 else b_))
            cls[key] = cls.get(key, 0) + 1
            r = t // k
            rows.setdefault(r, []).append((p, t - r * k, a_, b_))
    print('  差异元素 %d，涉及行 %d' % (sum(cls.values()), len(rows)))
    for kk, v in sorted(cls.items(), key=lambda x: -x[1]):
        print('   %s -> %s : %d' % (kk[0], kk[1], v))
    for r in sorted(rows)[:show]:
        print('  --- row %d ---' % r)
        for p in (0, 1):
            print('    plane%d A:' % p, va[p * E + r * k: p * E + r * k + k])
            print('    plane%d B:' % p, vb[p * E + r * k: p * E + r * k + k])
        na = sum(1 for x in va[r * k:r * k + k] if x != -1)
        nb = sum(1 for x in vb[r * k:r * k + k] if x != -1)
        print('    命中数 A=%d B=%d  diffs=%s' % (na, nb, rows[r]))
    # 缺写哨兵：B 里有多少槽仍是 424242 / 777
    for p in (0, 1):
        seg = vb[p * E:(p + 1) * E]
        print('  B plane%d: 424242=%d 777=%d -1=%d id=%d' % (
            p, seg.count(424242), seg.count(777), seg.count(-1),
            sum(1 for x in seg if x not in (-1, 424242, 777))))
    return 0


sys.exit(main())
