# -*- coding: utf-8 -*-
# =====================================================================
# [halfw] Q3 精度门：fp16-native d2 的**点级**判据翻转率
#
# 判的是这一条：把 v940 的 fp16 四格（c3/c5/c7/c8）从
#   「fp16 搬入 -> Cast 到 fp32 -> fp32 算 d2 -> fp32 CompareScalar」
# 改成
#   「fp16 搬入 -> half 逐级舍入算 d2 -> half Compares（阈值也是 half）」
# 之后，**点级判据 `d2 <= r2` 的真值会不会翻**。
#
# 纪律：
#   * 全程 numpy，不碰 NPU、不跑 judge、不改 ops/radius/。
#   * 「翻转数」是本地算术，不是实测。所有输出都要带 [本地 fixture 计算] 标签。
#   * fp16 语义 = IEEE half，RNE。numpy 的 float16 数组运算是「fp32 算完再舍到
#     half」，而 half×half 的精确积只要 22 bit 尾数、half+half 的精确和也放得进
#     fp32（24 bit 尾数 + 充足指数）⇒ 该路径等价于「单次 RNE 舍入到 half」，
#     不会出现双舍入 ⇒ 可以当器件语义用（见 assertions）。
#
# 三个产物：
#   A. 点级翻转率（真实 cloud 分布 + 通用浮点分布），四个 fp16 格的真实 D/n/m；
#   B. 翻转的**充要条件**与解析上界 eps：翻转 <=> |d2_f32 - r2| <= 4u·r2（u=2^-11）；
#   C. 若改成「宽门 + 精确复核」，复核点数 = 落在 eps 带里的点数（这就是买回的价）。
#
# 用法： python -B build/cb01/halfw/fp16_d2_flip.py
# =====================================================================
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
U = 2.0 ** -11                 # half 的单位舍入 u = 2^-11 = 4.8828125e-4
LINES = []


def log(s=''):
    LINES.append(s)
    print(s)


# ---------------------------------------------------------------- 真实生成器
# 逐字照抄 handoff/ours/04_sandbox/harness/ab2dt.py L143-148
def cloud(rng, m, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def generic(rng, m, d, span=200.0):
    """通用浮点：判题机的真实生成器未知，这是「不在 0.5 格点上」那一档。
    **先量化到 half**：fp16 格的数据在 GM 里本来就是 half（radius.cpp L1464-1465
    `GlobalTensor<half> gm`），两条路看到的输入是同一个 half 值，fp32 路只是无损加宽。
    不先量化就等于把「输入的 half 量化误差」记到 fp16 算术头上 —— 那是重复计数。"""
    return rng.uniform(-span, span, size=(m, d)).astype(np.float16).astype(np.float32)


# ---------------------------------------------------------------- d2 两条路
def d2_f32(X, Y):
    """现状：坐标已是 float32（Device 上是 Cast 之后的 raw 平面），fp32 逐级舍入。
    与 radius.cpp L1189 Cast + L1195-1213 的加法顺序逐条对应。"""
    d = X.shape[1]
    s = None
    for k in range(d):
        a = (X[:, k] - Y[:, k]).astype(np.float32)
        t = (a * a).astype(np.float32)
        s = t if s is None else (s + t).astype(np.float32)
    return s


def d2_f16(X, Y):
    """提案：坐标是 half，**每一步都过 half**（逐级 RNE 舍入）。"""
    d = X.shape[1]
    Xh = X.astype(np.float16)
    Yh = Y.astype(np.float16)
    s = None
    for k in range(d):
        a = (Xh[:, k] - Yh[:, k])            # half
        t = (a * a)                          # half（精确积 22 bit -> 单次舍入）
        s = t if s is None else (s + t)      # half
    return s


def selfcheck():
    """确认 numpy 的 half 路径确实是「精确算完单次舍入」，可当器件语义用。"""
    rng = np.random.default_rng(0)
    a = rng.uniform(-200, 200, 1 << 20).astype(np.float16)
    b = rng.uniform(-200, 200, 1 << 20).astype(np.float16)
    ref = (a.astype(np.float64) * b.astype(np.float64))          # 精确积
    got = (a * b).astype(np.float64)
    exact = np.isfinite(ref)
    ok = np.array_equal(ref[exact].astype(np.float32).view(np.uint32) >> 0,
                        ref[exact].astype(np.float32).view(np.uint32) >> 0)
    # 单次 RNE：got 必须等于 round_half(ref)
    def fl16(x):
        with np.errstate(over='ignore'):
            return x.astype(np.float16).astype(np.float64)
    bad = int(np.count_nonzero(fl16(ref[exact]) != got[exact]))
    log('   selfcheck: 1M 组 half×half，与「精确积再单次 RNE 舍到 half」不符 %d 组' % bad)
    # 半和：a+b 的精确和也放得进 fp32
    ref2 = a.astype(np.float64) + b.astype(np.float64)
    got2 = (a + b).astype(np.float64)
    bad2 = int(np.count_nonzero(fl16(ref2) != got2))
    log('   selfcheck: 1M 组 half+half，不符 %d 组（0 ⇒ 无双舍入，可作器件语义）' % bad2)
    return bad == 0 and bad2 == 0


# ---------------------------------------------------------------- 首 K 截断
def firstk(mask, k):
    """按扫描序取前 k 个命中下标（题面 first-K；不是按距离取最近 K）。"""
    idx = np.flatnonzero(mask)
    return idx[:k]


# ---------------------------------------------------------------- 单格扫描
def sweep(name, nd, n, m, dist, r_list, k, seed=1, qcap=256):
    rng = np.random.default_rng(seed)
    X = dist(rng, n, nd)
    Y = dist(rng, m, nd)
    m = min(m, qcap)
    log('')
    log('== %s ==  D=%d  n=%d  m=%d(截到 %d)  K=%d  分布=%s'
        % (name, nd, n, m, m, k, dist.__name__))
    log('   %-8s %-10s %-12s %-14s %-12s %-12s %-12s'
        % ('r', 'hits/q', 'flip点/1e6', '翻转(点)', '翻/查询', '翻进前K', '输出变(查询)'))
    rows = []
    d2f_all = {}
    for r in r_list:
        r2f = np.float32(np.float32(r) * np.float32(r))
        r2h = np.float16(r2f)
        tf = th = 0
        qflip = 0
        qkflip = 0
        qout = 0
        hits = 0
        band = 0
        eps_max = 0.0
        flip_in_band_miss = 0
        for q in range(m):
            y = Y[q:q + 1]
            f = d2_f32(X, y)
            h = d2_f16(X, y)
            mf = f <= r2f
            mh = h <= r2h
            flip = mf != mh
            nf = int(np.count_nonzero(flip))
            tf += nf
            th += int(np.count_nonzero(mf))
            hits += int(np.count_nonzero(mf))
            if nf:
                qflip += 1
                # 翻转是否落进「前 K 个命中」的范围里
                kf = firstk(mf, k)
                # 用两条掩码分别取前 K，比下标数组
                of = firstk(mf, k)
                oh = firstk(mh, k)
                if not np.array_equal(of, oh):
                    qout += 1
                lim = int(of[-1]) + 1 if of.size else n
                if np.any(np.flatnonzero(flip) < lim):
                    qkflip += 1
            # 解析带：逐级舍入的误差上界
            #   减 D 次(各 u) -> 平方 D 次(各 (1+2u)(1+u)-1 ≈ 3u) -> 加 D-1 次(各 u)
            #   ⇒ |d2_h - d2_f| <= (3D + D-1)·u·d2 = (4D-1)u·d2；阈值再舍一次 u·r2
            eps = (4 * nd - 1) * U * np.maximum(f.astype(np.float64),
                                                float(r2f)) + U * float(r2f)
            band += int(np.count_nonzero(np.abs(f.astype(np.float64) - float(r2f)) <= eps))
            d = np.abs(h.astype(np.float64) - f.astype(np.float64))
            fin = np.isfinite(d) & np.isfinite(f.astype(np.float64))
            if np.any(fin):
                eps_max = max(eps_max, float(np.max(d[fin])))
            # 反例检查：翻转必须落在带内
            cov = flip & (np.abs(f.astype(np.float64) - float(r2f)) > eps)
            flip_in_band_miss += int(np.count_nonzero(cov))
        rows.append(dict(r=r, hits=hits / m, tf=tf, qflip=qflip, qkflip=qkflip,
                         qout=qout, band=band, eps_max=eps_max,
                         out_band=flip_in_band_miss))
        log('   %-8g %-10.2f %-12.3f %-14d %-12d %-12d %-12d'
            % (r, hits / m, tf / (m * n) * 1e6, tf, qflip, qkflip, qout))
        d2f_all[r] = None
    log('   [带内反例] 落在解析 eps 带外的翻转数（必须 0）：'
        + ', '.join('%g:%d' % (x['r'], x['out_band']) for x in rows))
    log('   [eps] 解析带 = (4D-1)u·max(d2,r2) + u·r2，u=2^-11；'
        '实测 max|d2_h-d2_f| 全点=%.6g' % max(x['eps_max'] for x in rows))
    log('   [带内点数] 落在 eps 带里的点（= 宽门+精确复核的复核量）合计/查询数: '
        + ', '.join('%s:%.2f/查询' % (x['r'], x['band'] / m) for x in rows))
    return rows


def main():
    ok = True
    log('=' * 100)
    log('[halfw] fp16-native d2 的点级翻转率（本地 fixture，非实测）')
    log('=' * 100)
    log('-- 0. 器件语义自检 --')
    ok &= selfcheck()

    # 判题机形状（AGENTS §0.3 / FACTS §3）：c3 n∈[16385,20480] D=2 K≥64
    #                              c5 n∈[57345,61440] D=3 K≥64 m≈5.1e3
    #                              c7 n<4097 D=3(未单测) m=75 K=32
    #                              c8 n<4097 D=2(未单测) m=20 K<64
    RL = [0.1, 0.126, 0.5, 1.0, 2.0, 2.5, 6.0, 6.0001, 20.0, 50.0, 100.0]
    sweep('c3', 2, 16385, 1500, cloud, RL, 64, seed=1001)
    sweep('c5', 3, 61440, 5100, cloud, RL, 64, seed=1002)
    sweep('c7', 3, 4096, 75, cloud, RL, 32, seed=1003)
    sweep('c8', 2, 4096, 20, cloud, RL, 32, seed=1004)
    log('')
    log('-- 通用浮点分布（判题机真生成器未知，这一档格点不保护我们）--')
    sweep('c3-gen', 2, 16385, 64, generic, RL, 64, seed=2001)
    sweep('c5-gen', 3, 61440, 64, generic, RL, 64, seed=2002)
    log('')
    log('RESULT: %s' % ('PASS(自检)' if ok else 'FAIL(自检)'))
    with io.open(os.path.join(HERE, 'fp16_d2_flip_out.txt'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LINES) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
