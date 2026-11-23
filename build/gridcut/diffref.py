# -*- coding: utf-8 -*-
"""对拍一个 OUTBIN 与 ref.bin，按槽对报差异结构（远端跑，只打印小摘要）。"""
import sys

import numpy as np

K = int(sys.argv[3]) if len(sys.argv) > 3 else 64
got = np.fromfile(sys.argv[1], np.int64)
ref = np.fromfile(sys.argv[2], np.int64)
E = got.size // 2
m = E // K
g0, g1 = got[:E], got[E:]
r0, r1 = ref[:E], ref[E:]
bad = (g0 != r0) | (g1 != r1)
print("E=%d m=%d K=%d 错槽=%d (%.4f%%)  row0错=%d row1错=%d"
      % (E, m, K, int(bad.sum()), 100.0 * bad.mean(), int((g0 != r0).sum()),
         int((g1 != r1).sum())))
idx = np.nonzero(bad)[0][:12]
for t in idx:
    q, s = divmod(int(t), K)
    print("  slot=%6d q=%4d s=%2d  got=(%d,%d) want=(%d,%d)"
          % (t, q, s, g0[t], g1[t], r0[t], r1[t]))
# 差异落在哪些槽序上？(s 的直方图 + 是否每个受影响查询都只有尾部几槽)
if bad.any():
    s_in_q = idx % K
    print("  前12个差异的槽内序号:", list(map(int, s_in_q)))
    hit_q = np.unique(np.nonzero(bad)[0] // K)
    print("  受影响查询数=%d（%.2f%%）" % (hit_q.size, 100.0 * hit_q.size / m))
    # 抽查：受影响查询里，差异是否都 >= 该查询的 golden 命中数
    over = 0
    for q in hit_q[:200]:
        cw = int((r1[q * K:(q + 1) * K] != -1).sum())
        cg = int((g1[q * K:(q + 1) * K] != -1).sum())
        if cg == cw:
            over += 1
    print("  抽查200个受影响查询：命中有号数相同的有 %d 个（=只在空槽/尾部错）" % over)