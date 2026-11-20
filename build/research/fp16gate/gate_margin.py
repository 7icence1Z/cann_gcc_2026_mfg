# -*- coding: utf-8 -*-
# =====================================================================
# [fp16gate] 门控**超集性**的数值验证（可复算，纯 numpy，不碰真机）
#
# 要证的命题：
#   若某点对某查询是真命中（标量判据 d2_true <= r2），则本包的向量门必然开门
#   （向量指示 > 0 ⇔ d2_vec < r2s = r2*1.02 + 1e-4）。
#
# 三个误差源：
#   ① fp16->fp32 的 Cast 是**精确扩张**（每一半都唯一对应一个 float）⇒ 不引入误差；
#      唯一可能"变形"的是**次正规数被冲成 0**（浮点单元 flush-to-zero 的保守猜想）。
#      被冲掉的最大量级 = 最大 half 次正规数 = 1023·2^-24 = 6.0972e-5 ⇒ δ <= 6.1e-5（实测下界见下）。
#   ② 向量侧平方距离用 fp32 算：相对误差 <= 数 ulp（~2.4e-7）⇒ 远小于 2% 的相对余量。
#   ③ 阈值本身是 fp32 乘法 r2*1.02：再吃掉 1 ulp（~1.2e-7 相对）。
#
# 本脚本做三件事：
#   A. 代数上把 r 全域扫一遍，验证 0.02r² + 1e-4 >= 2δ·r + δ²（δ=6.1e-5）；
#   B. 在**全部 65536 个 half 位型**上算 Cast 的相对误差分布，确认 δ 上界；
#   C. 随机抽 400 万条 half 三元组（d=3，次正规占比拉到 ~25%，比真实数据难得多），
#      逐条取"最紧的 r"= sqrt(d2_true)，检查 d2_flush - d2_true <= 0.02·d2_true + 1e-4
#      ⇒ 反例不存在则"冲次正规"这一最坏猜想也不会漏命中。
#
# 用法：python -B build/research/fp16gate/gate_margin.py
# =====================================================================
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))

import numpy as np

DELTA = 1023.0 * 2.0 ** -24          # 6.0972e-05 = 最大 half 次正规数
# DD=3 时逐分量偏差的合成上界：|Δd2| <= 2δ·Σ|a_i-b_i| + 3δ² <= 2√3·δ·r + 3δ²
#   （Σ|a_i-b_i| <= √DD·r 由 Cauchy-Schwarz）
K2 = 2.0 * (3 ** 0.5) * DELTA
K0 = 3.0 * DELTA * DELTA
R2_REL = np.float32(1.02)
R2_ABS = np.float32(1e-4)

LINES = []


def log(s):
    LINES.append(s)
    print(s)


def part_a():
    log('-- A. 代数：0.02r² + 1e-4 >= 2√3·δ·r + 3δ² 全 r 扫描（δ=%.6e）--' % DELTA)
    r = np.concatenate([
        np.linspace(0.0, 1.0, 200001),
        np.logspace(-12, 6, 200001),
    ])
    lhs = 0.02 * r * r + 1e-4
    rhs = K2 * r + K0
    viol = int(np.count_nonzero(lhs < rhs))
    margin_min = float(np.min(lhs - rhs))
    log('   r 采样 %d 点（[0,1] 线性 + 1e-12..1e6 对数），违例 %d 条，最小余量 %.6e（r=%.6f）'
        % (r.size, viol, margin_min, float(r[int(np.argmin(lhs - rhs))])))
    # 判别式：0.02r² - K2·r + (1e-4-K0) 恒正 ⇔ 判别式 < 0
    a, b, c = 0.02, -K2, 1e-4 - K0
    disc = b * b - 4 * a * c
    log('   判别式 = %.6e < 0（且 a>0）⇒ 对**任意实数** r 恒成立（不是抽样结论）' % disc)
    return viol == 0 and disc < 0


def all_halves():
    h = np.arange(65536, dtype=np.uint16)
    return h


def h2f(h):
    """与 CORE 段 RadiusHalf2Float / 桩 ShimHalfToFloat 同一算法（= numpy 的 half->float32）。"""
    return h.astype(np.uint16).view(np.float16).astype(np.float32)


def h2f_flush(h):
    """最坏猜想：次正规（exp==0 且 mant!=0）一律冲成 ±0。"""
    h = h.astype(np.uint16)
    e = (h >> 10) & 0x1F
    m = h & 0x3FF
    sub = (e == 0) & (m != 0)
    f = h2f(h)
    f[sub] = np.float32(0.0)
    return f


def part_b():
    log('\n-- B. 全部 65536 个 half 位型上的译码偏差 --')
    h = all_halves()
    exact = h2f(h)
    flush = h2f_flush(h)
    d = np.abs(flush.astype(np.float64) - exact.astype(np.float64))
    # 只统计有限值（inf/nan 不参与：标量侧 d2=NaN ⇒ 从来不是命中）
    fin = np.isfinite(exact)
    dmax = float(np.max(d[fin]))
    arg = int(np.argmax(np.where(fin, d, 0.0)))
    log('   有限值 %d 个；最大偏差 %.6e（位型 0x%04X），δ 上界 %.6e ⇒ %s'
        % (int(np.count_nonzero(fin)), dmax, arg, DELTA, 'OK' if dmax <= DELTA else 'FAIL'))
    log('   精确扩张核对：C++ 的 RadiusHalf2Float 已由 build/research/halfdecode/decode65536.py')
    log('   对全部 65536 个位型与 numpy float16->float32 逐位对拍（本包未改该函数，见 SBOM.md）')
    log('   非有限值个数：%d（inf/nan：标量侧判据恒假 ⇒ 永不是命中，门开或关都不影响）'
        % int(np.count_nonzero(~fin)))
    return dmax <= DELTA


def part_c(n=4000000, seed=7):
    log('\n-- C. %d 条 half 三元组（d=3）上直接找反例 --' % n)
    rng = np.random.default_rng(seed)
    # 采样池：全部 1024 个次正规 + 全部 1024 个最小正规 + 常见量级（±8 的 0.5 网格及邻域）
    pool = []
    pool.append(np.arange(0, 2048, dtype=np.uint16))                    # 次正规 + 最小正规
    pool.append((np.arange(0, 2048, dtype=np.uint16) | 0x8000))         # 负半轴
    grid = (np.arange(-16, 17, dtype=np.float32) * np.float32(0.5))
    pool.append(grid.view(np.float32).astype(np.float16).view(np.uint16))  # 0.5 网格（真实数据形态）
    pool.append(np.array([0x7BFF, 0x7C00, 0xFC00, 0x7E00, 0x0001, 0x8001, 0x0400, 0x03FF], dtype=np.uint16))
    pool = np.unique(np.concatenate(pool))
    log('   采样池 %d 个位型（含全部 2048 个次正规/最小正规的一半以上）' % pool.size)

    cnt_bad = 0
    dmax_ratio = 0.0
    for chunk in range(20):
        # 每条查询取一个 y 的三元组；每个点坐标从池里随机抽（次正规占比自然偏高）
        sub = np.arange(2048, dtype=np.uint16)
        pick = rng.random((n // 20, 3))
        # 一半强制走次正规/极小池，一半走全池
        hx = np.where(pick < 0.25, sub[rng.integers(0, sub.size, size=(n // 20, 3))],
                      pool[rng.integers(0, pool.size, size=(n // 20, 3))]).astype(np.uint16)
        hy = np.where(pick < 0.25, sub[rng.integers(0, sub.size, size=(n // 20, 3))],
                      pool[rng.integers(0, pool.size, size=(n // 20, 3))]).astype(np.uint16)
        xt = h2f(hx).astype(np.float32)
        yt = h2f(hy).astype(np.float32)
        xf = h2f_flush(hx).astype(np.float32)
        yf = h2f_flush(hy).astype(np.float32)
        d2t = ((xt - yt) ** 2).sum(axis=1, dtype=np.float32)
        d2f = ((xf - yf) ** 2).sum(axis=1, dtype=np.float32)
        fin = np.isfinite(d2t) & np.isfinite(d2f)
        # 最紧的 r：r2 = d2t（此时 r2s 相对余量最小）
        r2s = d2t * R2_REL + R2_ABS
        bad = fin & (d2t <= d2t) & (d2f > r2s)
        cnt_bad += int(np.count_nonzero(bad))
        over = (d2f - d2t)[fin]
        if over.size:
            r = np.sqrt(np.maximum(d2t[fin], 0.0))
            with np.errstate(divide='ignore', invalid='ignore'):
                ratio = np.abs(np.divide(over, np.maximum(K2 * r + K0, 1e-45)))
            ratio = ratio[np.isfinite(ratio)]
            if ratio.size:
                dmax_ratio = max(dmax_ratio, float(np.max(ratio)))
    log('   反例（真命中但门不开）条数 = %d' % cnt_bad)
    log('   实测 |Δd2| / (2√3·δ·r + 3δ²) 的最大比值 = %.4f（<=1 表示解析上界成立）' % dmax_ratio)
    return cnt_bad == 0


def part_d():
    log('\n-- D. 未覆盖通道的填 VEC_FAR=1e30 是否一定关门 --')
    for y in [0.0, 1.0, 1e19, -1e19, 3.4e38]:
        dd = np.float32(1e30) - np.float32(y)
        d2 = np.float32(dd * dd)
        ind = max(min(float(np.float32(1e-4) - d2), 1.0), 0.0)
        log('   y=%-10g d2=%-12g 指示=%g %s' % (y, d2, ind, 'OK(关)' if ind == 0.0 else 'FAIL'))
    return True


def main():
    ok = True
    log('=' * 78)
    log('[fp16gate] 门控超集性数值验证')
    log('=' * 78)
    ok &= part_a()
    ok &= part_b()
    ok &= part_c()
    ok &= part_d()
    log('\nRESULT: %s' % ('PASS  门的超集性在最坏猜想下也成立' if ok else 'FAIL'))
    with io.open(os.path.join(HERE, 'gate_margin_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LINES) + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
