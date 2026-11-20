# -*- coding: utf-8 -*-
"""Independent numpy reconstruction of 04 Radius, read ONLY from
data/statements.md L242-L310 (raw-LF convention; header verified at L242).

Every design choice below cites its source line. Written BEFORE reading
ops/radius/v202-faithful or ops/radius/v218-wrapscan (Step 1 of the task).

Spec decisions and their evidence
---------------------------------
S1  out shape (2, E), E = M*max_num_neighbors, dtype int64
      L269 "| out | (2, E) | int64 | ... E = M×max_num_neighbors"
      L258 "总槽位 M×max_num_neighbors 与数据无关"
S2  row 0 = query index i, row 1 = reference x index j
      L257 "out[0, s] = 查询索引 i，out[1, s] = 参考索引 j"
      L269 "row 0 = 查询索引，row 1 = 参考 x 索引"
      i/j are GLOBAL indices: L252 "对每个查询点 y[i]（按 i 升序）",
      L254 "x 的全局序号 ... 查询全局序号 i", L267 "ptr_x[Bx] = N".
S3  x is the reference point set (N points), y is the query set (M queries)
      L265 "x | (N, D) | ... | 参考点集", L266 "y | (M, D) | ... | 查询点集"
S4  query i's batch b comes from ptr_y (the only function of ptr_y in the spec):
      L268 "ptr_y | (Ry) | int64 | y 的 batch 边界, Ry = By+1, ... ptr_y[By] = M"
      note: statement never asserts Bx == By; the pairing x-batch b <-> y-batch b
      is the only reading that needs both ptr arrays.
S5  scan window = x's OWN batch: [ptr_x[b], ptr_x[b+1]), ascending, NO wrap
      L253 "按 j = x 批内起始序号升序扫描"
      L271 "批内按 x 扫描序（升序）截断"
      L308 "batch 边界要避免跨 batch 配对"
      L310 "禁止跨 batch 配对"
S6  radius test is inclusive: d2 <= r*r
      L254 "若 d2 <= r*r"
S7  truncation = first K in scan order (not nearest-K)
      L255 "收满 max_num_neighbors 个后停止（first-K 截断；命中数超过
            max_num_neighbors 时按扫描序保留前 K——不是按距离取最近 K）"
S8  K = attribute max_num_neighbors (default 32)
      L278 "| max_num_neighbors | int | 32 | 每个查询点最多收集的邻居数 |"
      E is DERIVED from K and M (L269), so k is NOT inferred from any other place.
S9  slot layout [i*K, (i+1)*K); unfilled slots = (-1, -1), never 0
      L256, L257 "未命中槽位填充 (-1, -1)", L269, L310 "禁止未命中槽位填充
      (-1, -1) 以外的值（含 0）"
S10 ignore_same_index: skip the pair when x's GLOBAL index == query's GLOBAL
      index, i.e. j == i. Only when the flag is true.
      L254 "剔除条件 = x 的全局序号等于查询全局序号 i"
      L279 "跳过 j == i 的索引对" (attribute table, default False)
      L271 "ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对"
S11 d2 computed in float32
      L253 "d2 = ||x[j] - y[i]||^2（float32 计算）"
S12 empty batch allowed (consecutive equal ptr entries); an empty x batch yields
      no hits for the queries of that batch.
      L271 "允许空 batch（ptr 相邻元素相等）"
"""
import io
import json

import numpy as np


def _batch_of(i, ptr_y):
    """b with ptr_y[b] <= i < ptr_y[b+1].  S4 / L268."""
    # searchsorted(..., side='right') - 1 gives the containing batch even when
    # ptr_y has duplicate (empty) entries.
    b = int(np.searchsorted(ptr_y, i, side='right')) - 1
    return max(b, 0)


def radius_ref_fresh(x, y, ptr_x, ptr_y, r, K, ignore_same_index):
    """Literal reconstruction.  Returns out (2, M*K) int64."""
    x = np.asarray(x)
    y = np.asarray(y)
    N, D = x.shape
    M = y.shape[0]
    ptr_x = np.asarray(ptr_x, dtype=np.int64)
    ptr_y = np.asarray(ptr_y, dtype=np.int64)
    assert ptr_x[-1] == N, 'L267 ptr_x[Bx] = N'
    assert ptr_y[-1] == M, 'L268 ptr_y[By] = M'
    assert np.all(np.diff(ptr_x) >= 0) and np.all(np.diff(ptr_y) >= 0), 'monotone'
    assert ptr_x[0] == 0 and ptr_y[0] == 0, 'L267/L268 first element 0'

    E = M * K
    out = np.full((2, E), -1, dtype=np.int64)          # S9 prefill (-1,-1)
    # S11: compute in float32, whatever the input dtype
    xf = x.astype(np.float32)
    yf = y.astype(np.float32)
    r2 = np.float32(r) * np.float32(r)                 # S6
    for i in range(M):                                  # L252 ascending i
        b = _batch_of(i, ptr_y)                         # S4
        xs = int(ptr_x[b])
        xe = int(ptr_x[b + 1])                          # S5 closed-open, no wrap
        cnt = 0
        for j in range(xs, xe):                         # S5 ascending from batch start
            if cnt == K:                                # S7 stop once K collected
                break
            if ignore_same_index and j == i:            # S10 global==global
                continue
            d2 = np.float32(0.0)
            for d in range(D):
                df = np.float32(xf[j, d] - yf[i, d])
                d2 = np.float32(d2 + np.float32(df * df))
            if d2 <= r2:                                # S6 inclusive
                s = i * K + cnt                         # S9
                out[0, s] = i
                out[1, s] = j                           # S2 global x index
                cnt += 1
    return out


# --------------------------------------------------------------------------
def selftest():
    fails = []

    def chk(name, cond, extra=''):
        if not cond:
            fails.append(name)
        print(('PASS ' if cond else 'FAIL ') + name + (' ' + extra if extra else ''))

    # ---- T1: statement's own 功能示例, L295/L300-L301
    x = [[0, 0], [1, 0], [5, 5]]
    y = [[0, 0]]
    o = radius_ref_fresh(x, y, [0, 3], [0, 1], 1.5, 2, False)
    chk('T1 功能示例 (L295-L302) == [[0,0],[0,1]]',
        o.tolist() == [[0, 0], [0, 1]], str(o.tolist()))

    # ---- T2: multi-batch, window must NOT cross the batch boundary (L253/L310)
    #   x = 4 points in 2 batches (0,1 | 2,3); y query 2 lives in y-batch 1
    x2 = np.array([[0., 0.], [1., 0.], [1.2, 0.], [9., 9.]], dtype=np.float32)
    # query i=2 has same coords as x[2]; big radius so everything is in range
    y2 = np.array([[0., 0.], [0., 0.], [1.2, 0.]], dtype=np.float32)
    px = [0, 2, 4]
    py = [0, 2, 3]
    o2 = radius_ref_fresh(x2, y2, px, py, 100.0, 32, False)
    row1 = o2[1, 2 * 32:3 * 32]
    got = [v for v in row1.tolist() if v != -1]
    chk('T2 closed window: query i=2 sees only x-batch 1 = [2,3]', got == [2, 3], str(got))
    # query i=1 (y-batch 0) sees only x-batch 0 = [0,1]
    got_b0 = [v for v in o2[1, 32:64].tolist() if v != -1]
    chk('T2 closed window: query i=1 sees only x-batch 0 = [0,1]', got_b0 == [0, 1], str(got_b0))

    # ---- T3: row1 is the GLOBAL x index (S2), so a b>0 query gets j >= ptr_x[b]
    chk('T3 row1 global: query i=2 slots hold j in {2,3}, not {0,1}',
        got == [2, 3])

    # ---- T4: first-K by scan order, not nearest-K (L255)
    #   x[0] far-ish, x[1] nearest, x[2] also inside; K=1 -> must take x[0]
    x4 = np.array([[0.9, 0.], [0.0, 0.], [0.5, 0.]], dtype=np.float32)
    y4 = np.array([[0., 0.]], dtype=np.float32)
    o4 = radius_ref_fresh(x4, y4, [0, 3], [0, 1], 2.0, 1, False)
    chk('T4 first-K by scan order (L255) picks j=0 (not nearest j=1)',
        o4[1].tolist() == [0], str(o4.tolist()))

    # ---- T5: unfilled slots are (-1,-1) (L257/L310)
    #   x4[1] coincides with y4[0] -> exactly one hit (j=1), slots 1..3 unfilled
    o5 = radius_ref_fresh(x4, y4, [0, 3], [0, 1], 0.01, 4, False)
    chk('T5 one hit then (-1,-1) fills', o5.tolist() == [[0, -1, -1, -1], [1, -1, -1, -1]],
        str(o5.tolist()))
    #   no coincident point at all -> everything unfilled
    x5b = np.array([[9.0, 9.0]], dtype=np.float32)
    o5b = radius_ref_fresh(x5b, y4, [0, 1], [0, 1], 0.01, 4, False)
    chk('T5 all slots (-1,-1) when nothing is in range',
        o5b.tolist() == [[-1] * 4, [-1] * 4], str(o5b.tolist()))
    chk('T5 out dtype is int64', o5.dtype == np.int64, str(o5.dtype))
    chk('T5 out shape is (2, M*K)', o5.shape == (2, 4), str(o5.shape))

    # ---- T6: ignore_same_index compares GLOBAL indices (S10)
    #   single batch: j == i is the self pair
    o6 = radius_ref_fresh(x4, x4, [0, 3], [0, 3], 100.0, 32, True)
    chk('T6 single batch, ign: no slot has row0 == row1',
        not np.any(o6[0][o6[0] != -1] == o6[1][o6[0] != -1]))
    #   two batches, x == y, same ptr:  global j==i also equals local-local
    o6b = radius_ref_fresh(x4, x4, [0, 2, 3], [0, 2, 3], 100.0, 32, True)
    ok = True
    for i in range(3):
        seg = o6b[1, i * 32:(i + 1) * 32]
        hits = seg[seg != -1]
        if i in hits:
            ok = False
    chk('T6 two batches same ptr, ign: global self pair never collected', ok)

    # ---- T7: inclusive boundary d2 == r*r counts as a hit (L254)
    #   x=(1,0), y=(0,0), r=1 -> d2 == 1 == r*r  => hit
    x7 = np.array([[1.0, 0.0]], dtype=np.float32)
    y7 = np.array([[0.0, 0.0]], dtype=np.float32)
    o7 = radius_ref_fresh(x7, y7, [0, 1], [0, 1], 1.0, 4, False)
    chk('T7 d2 == r*r is a HIT (L254 "d2 <= r*r")', o7[1, 0] == 0, str(o7.tolist()))

    # ---- T8: the r == 0 clause of L271 vs the <= test of L254 (documented conflict)
    x8 = np.array([[0.0, 0.0]], dtype=np.float32)
    y8 = np.array([[0.0, 0.0]], dtype=np.float32)
    o8 = radius_ref_fresh(x8, y8, [0, 1], [0, 1], 0.0, 4, False)
    print('INFO T8 r=0 with a coincident point -> %s ; L271 promises all (-1,-1),'
          ' L254 (d2 <= r*r) says hit.  CONFLICT recorded, not asserted.'
          % str(o8.tolist()))

    # ---- T9: empty batch tolerated (L271).  Bx == By == 2, batch 0 empty on both
    #   sides: ptr_x=[0,0,2], ptr_y=[0,0,1]; the only query is i=0 in batch 1,
    #   so its window is x-batch 1 = [0,2).
    x9 = np.array([[0.0, 0.0], [5.0, 5.0]], dtype=np.float32)
    y9 = np.array([[0.0, 0.0]], dtype=np.float32)
    o9 = radius_ref_fresh(x9, y9, [0, 0, 2], [0, 0, 1], 1.0, 2, False)
    chk('T9 empty batch 0 -> query in batch 1 sees x-batch 1 (j=0)', o9[1, 0] == 0,
        str(o9.tolist()))
    #   and the reverse sanity: an empty x batch gives that batch's queries no hits
    o9b = radius_ref_fresh(x9, np.array([[0., 0.], [0., 0.]], dtype=np.float32),
                           [0, 0, 2], [0, 1, 2], 1.0, 2, False)
    chk('T9b empty x-batch 0 -> query i=0 (y-batch 0) gets all (-1,-1)',
        o9b.tolist() == [[-1, -1, 1, -1], [-1, -1, 0, -1]], str(o9b.tolist()))

    print('---')
    print('FAILS = %d %s' % (len(fails), fails))
    return 0 if not fails else 1


if __name__ == '__main__':
    raise SystemExit(selftest())
