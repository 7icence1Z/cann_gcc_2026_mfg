#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Radius 参考实现族（规格逐字版 + 常见手写走样版）。

权威规格：data/prob_6af1ca066bd0f9be379a6c84.json 的 `desc` 字段原文。

逐字实现的契约（每一条都对应 desc 里的一句话）：
  1. 对每个查询 i（按 i 升序），按 j = x 的**批内起始序号**升序扫描；
  2. d2 = ||x[j] - y[i]||^2 用 float32 计算（fp16 输入先转 fp32 再算）；
  3. d2 <= r*r 且未被 ignore_same_index 剔除时收集 (i, j)；
  4. 剔除条件 = **x 的全局序号 == 查询全局序号 i**，即 j == i
     （不是批内序号比较；desc: "多 batch 时批内 j 不等于批内 i"）；
  5. 收满 max_num_neighbors 个后停止 —— first-K 扫描序截断，不是最近 K；
  6. 查询 i 独占槽位 [i*K, (i+1)*K)，未命中槽位填 (-1, -1)，out 为 int64，E = M*K；
  7. r == 0 时无命中（即使存在 d2 == 0 的点）；
  8. 禁止跨 batch 配对；允许空 batch（ptr 相邻元素相等）。

所有函数签名统一为：
    impl(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index) -> out (2, M*K) int64

本文件只依赖 numpy。运行 `python build/golden_radius.py` 会跑自检（规格功能示例 +
退化用例 + 与 tools/radius_hostsim.py::ref_run 的逐位对拍，如果 g++ 可用则跳过 C++ 侧）。

线程/并发注意：本文件不写任何临时文件，纯函数。
"""
import numpy as np

__all__ = [
    'impl',                  # 规格逐字版：批内窗 + 全局 j==i 剔除 + first-K 前置过滤
    'impl_local_skip',       # 走样：剔除用批内序号 (j-ptr_x[b]) == (i-ptr_y[b])
    'impl_postfilter',       # 走样：先收满 K（含自配对）再从这 K 个里删自配对，不补齐
    'impl_nobatch',          # 走样：完全不看 ptr，全量窗 [0,N) + 全局 j==i
    'impl_diag_mask',        # 走样：全量 d2 把 d2[i,i] 置 inf 再 first-K
    'impl_postfilter_full',  # 走样：全量窗 + postfilter（postfilter 与全量窗的组合）
    'VARIANTS',              # 名字 -> 函数，便于矩阵统计
]


# ---------------------------------------------------------------- helpers ---
def _as_f32(a):
    """fp16/fp32 -> fp32；bf16 用例由框架转 fp32 后传入，这里同样接受。"""
    a = np.asarray(a)
    if a.dtype == np.float32:
        return a
    return a.astype(np.float32)


def _prep(x, y, ptr_x, ptr_y):
    xf = _as_f32(x)
    yf = _as_f32(y)
    if xf.ndim != 2 or yf.ndim != 2:
        raise ValueError('x/y 必须是 2 维 (N,D)/(M,D)')
    if xf.shape[1] != yf.shape[1]:
        raise ValueError('x/y 的 D 必须一致')
    px = np.asarray(ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(ptr_y, dtype=np.int64).reshape(-1)
    return xf, yf, px, py


def _batch_of(i, py):
    """全局查询序号 i 落在 y 的哪个 batch（半开区间 [py[b], py[b+1])）。"""
    b = int(np.searchsorted(py, i, side='right')) - 1
    if b < 0:
        b = 0
    if b > py.size - 2:
        b = py.size - 2
    return b


def _x_window(b, px):
    """x 的批内窗口。b 超出 x 的 batch 数时窗口为空（与 v21/v22/v23 kernel 的兜底一致）。

    规格允许 Bx != By（ptr_x 与 ptr_y 各自独立）；但 desc 只用 "批内" 一词，
    没有定义 Bx != By 时查询与 x batch 的配对。这里采用 "按 batch 序号配对"：
    y 的第 b 个 batch 对 x 的第 b 个 batch；x 没有第 b 个 batch 时窗口为空。
    tools/radius_hostsim.py 的 ref_run 直接要求 Bx == By（用同一个 b 同时索引
    px[b+1] 与 py[b+1]），这一差异在报告里注明。
    """
    if b < 0 or b + 1 >= px.size:
        return 0, 0
    xb = int(px[b])
    xe = int(px[b + 1])
    if xe < xb:                      # 非法 ptr：按空窗处理，不抛异常
        return xb, xb
    return xb, xe


def _d2(xw, yi):
    """float32 的 d2，按 kernel 相同的求和顺序 a0^2+a1^2(+a2^2)，逐位可比。"""
    diff = xw - yi                      # float32
    a0 = diff[:, 0]
    a1 = diff[:, 1]
    d2 = a0 * a0 + a1 * a1
    if diff.shape[1] >= 3:
        a2 = diff[:, 2]
        d2 = d2 + a2 * a2
    return d2


def _scan(xf, yf, px, py, r, K, ign, *, window, excl, postfilter=False,
          full_diag_mask=False):
    """公共扫描器（只为减少重复，语义由参数完全决定）。

    window: 'batch' | 'full'
    excl:   'global' | 'local' | None   （只在 ign 为真时生效）
    postfilter: 先按半径取 first-K，再删自配对（不补齐）
    full_diag_mask: 在 d2 上把全局对角 d2[i,i] 置 inf（隐含全量窗）
    """
    M = int(yf.shape[0])
    N = int(xf.shape[0])
    E = M * K
    out = np.full((2, E), -1, dtype=np.int64)
    if K <= 0 or M <= 0:
        return out

    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    if not (r32 > 0):                   # 规格：r == 0 时无命中
        return out

    for i in range(M):
        if full_diag_mask or window == 'full':
            xb, xe = 0, N
        elif window == 'xbatch':
            # 用 x 的批号：找"全局序号 i 落在 x 的哪个 batch"
            if i >= N:
                xb, xe = 0, 0     # i 超出 x 的行数 ⇒ 没有"i 所在的 x batch"
            else:
                b = _batch_of(i, px)
                xb, xe = _x_window(b, px)
        else:                            # 'batch'：用 y 的批号（i 落在 y 的哪个 batch）
            b = _batch_of(i, py)
            xb, xe = _x_window(b, px)
        if xe <= xb:
            continue
        xw = xf[xb:xe]
        d2 = _d2(xw, yf[i])
        if full_diag_mask and xb <= i < xe:
            d2 = d2.copy()
            d2[i - xb] = np.inf
        ok = d2 <= r2

        j = np.arange(xb, xe, dtype=np.int64)
        if ign and excl == 'global' and not postfilter:
            ok &= (j != i)
        elif ign and excl == 'local' and not postfilter:
            b = _batch_of(i, py)
            ok &= ((j - xb) != (i - int(py[b])))

        idx = np.nonzero(ok)[0][:K]
        if postfilter and ign:
            jj = xb + idx
            idx = idx[jj != i]          # 删自配对，不补齐
        cnt = int(idx.size)
        if cnt:
            slot = i * K
            out[0, slot:slot + cnt] = i
            out[1, slot:slot + cnt] = xb + idx
    return out


# ---------------------------------------------------------------- 规格版 ---
def impl(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """规格逐字版。

    批内窗口 + d2<=r*r + **全局 j==i** 剔除（ign 为真时）+ first-K 扫描序 +
    未命中 (-1,-1) + int64。剔除发生在截断之前（被剔除的点不占 K 的名额）。
    """
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='batch', excl='global')


# -------------------------------------------------------------- 走样版 1 ---
def impl_local_skip(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：剔除条件误用**批内序号** (j - ptr_x[b]) == (i - ptr_y[b])。

    这是把 desc 的 "x 的全局序号 == 查询全局序号" 误读成 "同一 batch 内序号相等"
    的典型写法；v21 kernel 的 ign 分支就是这一版。
    """
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='batch', excl='local')


# -------------------------------------------------------------- 走样版 2 ---
def impl_postfilter(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：先收满 K 个（含自配对），再从这 K 个里删掉自配对，**不补齐**。

    numpy 形态：
        d2 = ...; idx = np.nonzero(d2 <= r*r)[0][:K]; idx = idx[idx != i]
    结果：每行最多 K-1 个（K 个里含自配对时），槽位整体前移一格、末槽为空。
    """
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='batch', excl='global', postfilter=True)


# -------------------------------------------------------------- 走样版 3 ---
def impl_nobatch(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：完全不看 ptr_x/ptr_y，全量窗 [0,N) + 全局 j==i 剔除。"""
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='full', excl='global')


# -------------------------------------------------------------- 走样版 4 ---
def impl_diag_mask(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：先在完整 d2 上把全局对角 d2[i,i] 置 inf，再 first-K（全量窗）。

    典型 numpy 形态：
        d2 = ((x[None] - y[:, None]) ** 2).sum(-1); d2[np.arange(M), np.arange(M)] = inf
    注意：它与 `impl_nobatch`（全量窗 + 全局 j==i 剔除）**恒等**，因为全局剔除
    只可能删掉 (i,i) 这一对，而对角置 inf 删的正是同一对。见报告 §数学等价。
    """
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='full', excl=None, full_diag_mask=True)


# ------------------------------------------------------- 走样版 5（补充）---
def impl_postfilter_full(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：全量窗 + postfilter（postfilter 与全量窗的组合；用于假设检验）。"""
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='full', excl='global', postfilter=True)


# ------------------------------------- 走样版 6/7：批号取 x 的 batch（补充）---
def impl_xbatch(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：批号取 "全局序号 i 落在 x 的哪个 batch"（searchsorted(ptr_x, i)），
    而不是 i 落在 y 的哪个 batch。窗口仍为 [ptr_x[b_x], ptr_x[b_x+1])，
    剔除仍为全局 j==i。真机上 ptr_x/ptr_y 的批大小可以不同，这两种取法会分叉。
    """
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='xbatch', excl='global')


def impl_xbatch_noexcl(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    """走样：x-batch 窗 + 完全不剔除（v22 的"x-batch 取批号"对应物）。"""
    xf, yf, px, py = _prep(x, y, ptr_x, ptr_y)
    return _scan(xf, yf, px, py, r, int(max_num_neighbors), bool(ignore_same_index),
                 window='xbatch', excl=None)


VARIANTS = {
    'impl': impl,                                    # 规格逐字
    'impl_local_skip': impl_local_skip,              # 批内序号剔除
    'impl_postfilter': impl_postfilter,              # 批内窗 + 后置删自配对
    'impl_nobatch': impl_nobatch,                    # 全量窗 + 全局剔除
    'impl_diag_mask': impl_diag_mask,                # 全量窗 + 对角 inf
    'impl_postfilter_full': impl_postfilter_full,    # 全量窗 + 后置删自配对
    'impl_xbatch': impl_xbatch,                      # x-batch 取批号 + 全局剔除
    'impl_xbatch_noexcl': impl_xbatch_noexcl,        # x-batch 取批号 + 不剔除
}


# ---------------------------------------------------------------- self-test
def _selftest():
    # 1) 规格"功能示例"
    x = np.array([[0, 0], [1, 0], [5, 5]], dtype=np.float16)
    y = np.array([[0, 0]], dtype=np.float16)
    out = impl(x, y, [0, 3], [0, 1], 1.5, 2, False)
    want = np.array([[0, 0], [0, 1]], dtype=np.int64)
    assert out.shape == (2, 2) and out.dtype == np.int64
    assert np.array_equal(out, want), out
    print('selftest 1 规格功能示例: OK', out.tolist())

    # 2) r = 0 -> 全 (-1,-1)，即使存在 d2 == 0 的点
    out = impl(x, y, [0, 3], [0, 1], 0.0, 2, False)
    assert np.array_equal(out, np.full((2, 2), -1)), out
    print('selftest 2 r=0 全空: OK')

    # 3) 空 batch + 不同 Bx/By + 全局剔除
    xx = np.array([[0., 0.], [0.1, 0.], [5., 5.], [5.1, 5.]], dtype=np.float32)
    yy = np.array([[0., 0.], [5., 5.], [5.05, 5.]], dtype=np.float32)
    px = [0, 2, 2, 4]          # 第 2 个 x batch 为空（Bx = 3）
    py = [0, 1, 2, 3]          # 3 个 y batch（By = 3，每批 1 个查询）
    out = impl(xx, yy, px, py, 0.2, 4, True)
    # 期望：i=0 (ybatch0/xbatch0) -> x[0],x[1]，剔除全局 j==0 -> 只剩 j=1；
    #       i=1 (ybatch1/xbatch1) -> x batch 1 为空 -> 全空；
    #       i=2 (ybatch2/xbatch2) -> x[2],x[3]，剔除全局 j==2 -> 只剩 j=3
    assert out[0].tolist() == [0, -1, -1, -1, -1, -1, -1, -1, 2, -1, -1, -1], out
    assert out[1].tolist() == [1, -1, -1, -1, -1, -1, -1, -1, 3, -1, -1, -1], out
    print('selftest 3 空 batch/全局剔除: OK')

    # 4) first-K 是扫描序截断，不是最近 K
    xs = np.array([[0.9, 0.], [0.1, 0.]], dtype=np.float32)
    ys = np.array([[0., 0.]], dtype=np.float32)
    out = impl(xs, ys, [0, 2], [0, 1], 1.0, 1, False)
    assert out[1].tolist() == [0], out       # 扫描序先遇到 x[0]（更远），不是 x[1]
    print('selftest 4 first-K 扫描序（非最近 K）: OK')

    # 5) 变体之间在单 batch 上的已知关系
    rng = np.random.default_rng(7)
    xr = rng.random((40, 3), dtype=np.float32)
    yr = rng.random((12, 3), dtype=np.float32)
    px = [0, 40]; py = [0, 12]
    o_glob = impl(xr, yr, px, py, 0.45, 8, True)
    o_nb = impl_nobatch(xr, yr, px, py, 0.45, 8, True)
    o_dm = impl_diag_mask(xr, yr, px, py, 0.45, 8, True)
    assert np.array_equal(o_glob, o_nb), '单 batch 下 impl != impl_nobatch'
    assert np.array_equal(o_glob, o_dm), '单 batch 下 impl != impl_diag_mask'
    print('selftest 5 单 batch 下 impl == impl_nobatch == impl_diag_mask: OK')
    print('selftest 全部通过')


if __name__ == '__main__':
    _selftest()
