#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""多 batch / ignore_same_index=true 的数据生成器 + 半径标定器。

用途：给 build/golden_radius.py 与 build/run_matrix.py 提供可复现的输入。
只依赖 numpy；不写临时文件（run_matrix 负责落盘）。

两种数据形态：
  * mode='same'  —— x 与 y 是**同一组点**（坐标逐位相同，但仍是两块不同的数组，
                    以便与真机上 x/y 两个独立 GM 指针的事实一致），ptr_x == ptr_y。
                    ignore_same_index 的原始语义（剔除自身配对）只在这种数据上成立。
  * mode='cloud' —— x 与 y 是两团独立的均匀点云，batch 划分各自独立
                    （用于覆盖 Bx == By 但 ptr 偏移不同的情形；desc 允许 Bx != By）。

batch 大小默认用 Dirichlet 权重随机切分（非均匀），并保证每批非空。
`empty_batches=True` 时随机插入空 batch（专门测 `ptr` 相邻元素相等）。
"""
import numpy as np

__all__ = ['gen_case', 'fill_count', 'tune_radius', 'make_grid', 'OBSERVED_PRECISION']


OBSERVED_PRECISION = {
    # LEDGER 19:24 的真机读数（ignore_same_index=true 用例，M*K=2400，元素总数 4800）
    'v12': 0.4125,
    'v15': 0.49375,
    'v21': 0.525,
    'v22': 0.56875,
    'v23': 0.5,
}


def _composition(total, parts, rng, empty=False):
    """把 total 切成 parts 个非负整数，和为 total；默认每份 >= 1 且大致均衡。

    均衡很重要：Dirichlet 极端权重会造出 "一个 batch 1 个点、另一个 64 个点" 的
    病态划分，让 "批内窗" 与 "全量窗" 的差异被误当成 golden 语义的差异。
    """
    total = int(total)
    parts = int(parts)
    if parts <= 0:
        return np.zeros(0, dtype=np.int64)
    if total < parts:
        if total == 0:
            return np.zeros(parts, dtype=np.int64)
        raise ValueError('total < parts 时无法保证每批非空')

    w = rng.uniform(0.7, 1.3, parts)
    counts = np.maximum(1, np.floor(w / w.sum() * total)).astype(np.int64)
    # 修总和：先补缺（缺口 < parts），再削峰
    while counts.sum() < total:
        counts[int(rng.integers(0, parts))] += 1
    while counts.sum() > total:
        k = int(np.argmax(counts))
        if counts[k] <= 1:
            break
        counts[k] -= 1
    counts = counts.astype(np.int64)

    if empty:
        # 把一个 batch 整份搬到别的 batch，制造 ptr 相邻元素相等
        k = int(rng.integers(0, parts))
        give = int(counts[k])
        if give > 0:
            counts[k] = 0
            dst = int((k + 1) % parts)
            if dst == k:
                dst = int((k + 2) % parts)
            counts[dst] += give
    return counts


def gen_case(M=75, K=32, B=6, mode='cloud', D=3, seed=0, N=None,
             empty_batches=False, scale=1.0, Bx=None, By=None):
    """生成一个 (x, y, ptr_x, ptr_y, r, K, ign) 用例。

    r 先设为 0，随后用 tune_radius 标定；返回 dict 便于直接改 r。
    Bx/By 允许不同（desc 允许 Bx != By；hostsim 的 ref_run 不允许，见报告 §1）。
    """
    rng = np.random.default_rng(seed)
    M = int(M)
    K = int(K)
    B = int(B)
    nbx = int(B if Bx is None else Bx)
    nby = int(B if By is None else By)
    if mode == 'same':
        if N is not None and int(N) != M:
            raise ValueError("mode='same' 要求 N == M")
        if nbx != nby:
            raise ValueError("mode='same' 要求 Bx == By（ptr_x == ptr_y）")
        nx = _composition(M, nbx, rng, empty=empty_batches)
        ny = nx.copy()
        Nn = M
    elif mode == 'cloud':
        Nn = int(N) if N is not None else max(4 * M, 8 * nbx)
        nx = _composition(Nn, nbx, rng, empty=empty_batches)
        ny = _composition(M, nby, rng, empty=empty_batches)
    else:
        raise ValueError("mode 只能是 'same' 或 'cloud'")

    x = (rng.random((Nn, D), dtype=np.float32) * np.float32(scale)).astype(np.float32)
    if mode == 'same':
        y = x.copy()                      # 同一组点，不同数组（x/y 是两块 GM）
    else:
        y = (rng.random((M, D), dtype=np.float32) * np.float32(scale)).astype(np.float32)

    ptr_x = np.concatenate([[0], np.cumsum(nx)]).astype(np.int64)
    ptr_y = np.concatenate([[0], np.cumsum(ny)]).astype(np.int64)
    assert ptr_x[-1] == Nn and ptr_y[-1] == M
    assert np.all(np.diff(ptr_x) >= 0) and np.all(np.diff(ptr_y) >= 0)

    return {
        'x': x, 'y': y, 'ptr_x': ptr_x, 'ptr_y': ptr_y,
        'r': np.float32(0.0), 'K': K, 'ign': True,
        'meta': {
            'M': M, 'N': Nn, 'K': K, 'B': B, 'D': D, 'mode': mode,
            'seed': seed,
            'bx': int(nx.size), 'by': int(ny.size),
            'nx': [int(v) for v in nx], 'ny': [int(v) for v in ny],
        },
    }


def fill_count(out):
    """已填充槽位数（row0 != -1）。"""
    return int(np.count_nonzero(np.asarray(out)[0] != -1))


def tune_radius(case, ref_fn, target_fill, lo=1e-4, hi=2.0, iters=48):
    """二分标定 r，使 ref_fn(case, r) 的填充槽数尽量等于 target_fill。

    fill(r) 单调不减（r 越大命中越多），所以二分可用。返回 (best_r, best_fill)。
    由于 fill 是整数阶梯函数，目标不一定可达；返回 |fill-target| 最小的那一个。
    hi 默认 2.0（单位立方体内超过对角线 1.73），再大也不会增加命中。
    """
    x, y, px, py = case['x'], case['y'], case['ptr_x'], case['ptr_y']
    K, ign = case['K'], case['ign']

    def fill(r):
        return fill_count(ref_fn(x, y, px, py, np.float32(r), K, ign))

    f_hi = fill(hi)
    if f_hi < target_fill:
        # 不可达：返回全域最大填充（r 很大时），由调用方判断
        return np.float32(hi), f_hi

    best = (abs(f_hi - target_fill), np.float32(hi), f_hi)
    a, b = float(lo), float(hi)
    for _ in range(iters):
        mid = 0.5 * (a + b)
        fm = fill(mid)
        d = abs(fm - target_fill)
        if d < best[0]:
            best = (d, np.float32(mid), fm)
        if fm < target_fill:
            a = mid
        else:
            b = mid
    return best[1], best[2]


def make_grid():
    """矩阵实验用的数据网格（不含 r；r 由 run_matrix 按黄金变体标定）。"""
    cases = {}
    cases['A_same_B3'] = gen_case(75, 32, 3, 'same', 3, seed=11)
    cases['A_same_B4'] = gen_case(75, 32, 4, 'same', 3, seed=12)
    cases['A_same_B6'] = gen_case(75, 32, 6, 'same', 3, seed=13)
    cases['A_cloud_B4'] = gen_case(75, 32, 4, 'cloud', 3, seed=21)
    cases['A_cloud_B6'] = gen_case(75, 32, 6, 'cloud', 3, seed=22)
    cases['A_cloud_B8'] = gen_case(75, 32, 8, 'cloud', 3, seed=23)
    cases['B_same_B4'] = gen_case(150, 64, 4, 'same', 3, seed=31)
    cases['B_cloud_B8'] = gen_case(150, 64, 8, 'cloud', 3, seed=32)
    cases['edge_empty'] = gen_case(40, 16, 5, 'cloud', 3, seed=41, empty_batches=True)
    cases['edge_d2'] = gen_case(60, 32, 6, 'same', 2, seed=42)
    return cases


if __name__ == '__main__':
    from golden_radius import impl

    for name, c in make_grid().items():
        m = c['meta']
        r, f = tune_radius(c, lambda x, y, px, py, rr, K, ig: impl(x, y, px, py, rr, K, ig),
                           target_fill=int(0.5 * m['M'] * m['K']))
        print('%-12s mode=%-5s M=%-3d N=%-3d B=%d D=%d nx=%s -> r=%.5f fill=%d/%d'
              % (name, m['mode'], m['M'], m['N'], m['B'], m['D'],
                 m['nx'], r, f, m['M'] * m['K']))
