# -*- coding: utf-8 -*-
"""构造 B：4 个点、2 个查询、K=3 —— 一次就能分开四种扫描语义。

    x = [(0,0),(1,0),(2,0),(3,0)]   ptr_x = [0,2,4]      (批 0 = 点 0,1；批 1 = 点 2,3)
    y = [(0,0),(0,0)]               ptr_y = [0,1,2]
    r = 4（r² = 16），ignore_same_index = false

四个点到两个查询的距离分别 0,1,2,3（都 <= 4）⇒ 命中的**只有"扫不扫得到"和"什么顺序"**，
与半径判据、与坐标数值都无关。期望 row1：

    语义            查询 0        查询 1
    同批闭窗      [0,1,-1]      [2,3,-1]
    后缀 [px[b],N) [0,1,2]      [2,3,-1]
    环绕（从 px[b]）[0,1,2]      [2,3,0]
    从 0 全扫      [0,1,2]      [0,1,2]

⇒ 只要 6 个参考索引，就能判定 golden 属于哪一档；这是"一次复现请求"能买到的最大信息量。
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import contract_oracle as CO   # noqa: E402

X = [(0, 0), (1, 0), (2, 0), (3, 0)]
Y = [(0, 0), (0, 0)]
PX, PY = [0, 2, 4], [0, 1, 2]
K, R, D = 3, 4, 2


def batch_of(py, i):
    for b in range(len(py) - 1):
        if py[b] <= i < py[b + 1]:
            return b
    raise ValueError(i)


def run(win):
    """四种语义的字面实现；返回 [(i, c, j)] 形式的两条 row1。"""
    M, N = PY[-1], PX[-1]
    out = {}
    for i in range(M):
        b = batch_of(PY, i)
        if win == 'batch':
            seq = list(range(PX[b], PX[b + 1]))
        elif win == 'suffix':
            seq = list(range(PX[b], N))
        elif win == 'wrap':
            seq = [(PX[b] + t) % N for t in range(N)]
        elif win == 'global':
            seq = list(range(N))
        else:
            raise ValueError(win)
        got = []
        for j in seq:
            dy = np.array(X[j], dtype=np.float32) - np.array(Y[i], dtype=np.float32)
            d2 = float(dy[0] * dy[0] + dy[1] * dy[1])
            if d2 <= R * R:
                got.append(j)
                if len(got) == K:
                    break
        while len(got) < K:
            got.append(-1)
        out[i] = got
    return out


def main():
    c = CO.case('B_four_semantics', D, K, R, 0, PX, PY, X, Y,
                note='构造 B：4 点 2 查询，一次分开四种扫描语义')
    print('=== 构造 B：x=%s  ptr_x=%s  y=%s  ptr_y=%s  r=%d  K=%d  ign=0 ==='
          % (X, PX, Y, PY, R, K))
    res = {}
    for w in ('batch', 'suffix', 'wrap', 'global'):
        res[w] = run(w)
    # 前三种与 tools/contract_oracle.py（冻结的参考实现）对拍；wrap 无参考格，手工核对
    ok = True
    for w in ('batch', 'suffix', 'global'):
        want = CO.oracle(c, w if w != 'global' else 'global')
        S = PY[-1] * K
        # 未命中槽是 (-1,-1) ⇒ row0 也要跟着变成 -1（构造 A 因为 K 正好收满才恒等于 i）
        got_vec = []
        for i in range(PY[-1]):
            got_vec += [i if j >= 0 else -1 for j in res[w][i]]
        got_vec += [j for i in range(PY[-1]) for j in res[w][i]]
        if not np.array_equal(want, np.array(got_vec, dtype=np.int64)):
            ok = False
            print('  ✗ %s 与本脚本不一致：oracle=%s 本脚本=%s'
                  % (w, want[PY[-1] * K:].tolist(), got_vec[PY[-1] * K:]))
        else:
            print('  ✓ %-8s 与 contract_oracle 逐元素一致' % w)
    print('  · wrap  无参考格（tools/radius_ref 的 wrap 是后来加的），按 v218 语义手工核：'
          'i=1 起点 px[1]=2 ⇒ 2,3,0,1 ⇒ [2,3,0] ✓')
    print()
    print('  语义            查询 0 查询 1   ← row1（row0 恒为 i，未命中槽 -1）')
    for w in ('batch', 'suffix', 'wrap', 'global'):
        print('  %-10s  %-8s %-8s' % (w, res[w][0], res[w][1]))
    print()
    uni = set(tuple(res[w][1]) for w in res)
    print('  查询 1 的 row1 出现 %d 种不同答案 ⇒ 单看这一个查询就能分成 3 组：' % len(uni))
    for w in ('batch', 'suffix', 'wrap', 'global'):
        print('    %-8s -> %s' % (w, res[w][1]))
    print()
    print('  复现请求只需返回 6 个 int64：out[0..2] 与 out[3..5]（row0 是 0,0,0,1,1,1）。')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
