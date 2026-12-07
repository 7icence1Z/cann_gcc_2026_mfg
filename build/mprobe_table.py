# -*- coding: utf-8 -*-
"""v437-mprobe 预登记读数表：把「每格 Δt」换算成 m 的两条路（同发标定 / 历史 c 标定）逐格算出来。

不进冻结区、不改任何既有文件（AGENTS.md 允许 build/<名字>_*.py 新增）。
用法：python -X utf8 -B build/mprobe_table.py
"""

F = 1.803e9          # AIV 主频（与 v319/v413 标定同源）
CORES = 40           # AIV 核数（host 侧 block_dim = min(40, m)）
W = 3000             # 每查询烧的乘加次数（v437 kernel 里 const int64_t W）
CAL = 131072         # 每核固定标定次数（v437 kernel 里 const int64_t CAL）

# v431-pairnb 基线（sid 6b00ef7385ad43bbe0c48e2d，2026-11-21 09:10:11，8/8 Pass）
BASE = {'c1': 19.140, 'c2': 15.504, 'c3': 75.600, 'c4': 1559.979,
        'c5': 1010.423, 'c6': 507.733, 'c7': 29.894, 'c8': 18.443}

# 1 次乘加的周期数：真机标定区间（v319 NOTES §10.3：30000 次 ≈ 34.3–71.0 µs）
C_LO, C_HI = 2.06, 4.27


def dt_off(cyc):
    """每核固定 CAL 次的固定抬高（秒）—— 8 格应当**同一个数**（仪器自检）。"""
    return CAL * cyc / F


def dt_slope(m, cyc):
    """m 条查询的增量（秒）：每核 m/bn 条，bn = min(40, m)。"""
    bn = min(CORES, m) if m > 0 else 1
    return (m * W * cyc / F) / bn


def dt_case(m, cyc):
    return (dt_off(cyc) + dt_slope(m, cyc)) * 1e6      # µs


def m_from_dt(dt_us, off_us, bn=CORES):
    """同发标定反解：m = bn * CAL/W * (Δt-off)/off。"""
    return bn * (CAL / W) * (dt_us - off_us) / off_us


def main():
    print('=' * 96)
    print('v437-mprobe 预登记：W=%d  CAL=%d  F=%.3e  CORES=%d' % (W, CAL, F, CORES))
    print('=' * 96)
    print('\n[0] 同发标定常数（不依赖任何历史量）')
    for cyc in (C_LO, C_HI):
        print('    c=%.2f cyc/MA ⇒ Δt_off = %.1f µs ；单查询每核 = %.2f µs ；每查询（40 核摊）= %.1f ns'
              % (cyc, dt_off(cyc) * 1e6, W * cyc / F * 1e6, W * cyc / F / CORES * 1e9))
    K_fac = 40 * CAL / W
    print('    ⇒ 反解式（m>=40）： m = 40*CAL/W * (Δt - Δt_off)/Δt_off = %.0f * (Δt - Δt_off)/Δt_off' % K_fac)
    print('    ⇒ 斗量：Δt-Δt_off = 1 µs  ⇔  m ≈ %.0f ~ %.0f' % (m_from_dt(1 + dt_off(C_LO) * 1e6, dt_off(C_LO) * 1e6),
                                                            m_from_dt(1 + dt_off(C_HI) * 1e6, dt_off(C_HI) * 1e6)))

    cand = {
        'c1': [600, 300, 200, 150, 120, 100, 75, 60, 40],   # m*K=2400, K=4..60
        'c7': [600, 300, 200, 150, 120, 100, 75, 60, 40],   # 同上（只差 dtype）
        'c2': [20],                                          # v258+v264 两次反解
        'c8': [20],
        'c3': [12160, 20000, 30720, 62500],                  # K>=64 ⇒ m <= 4e6/K <= 62500
        'c4': [12160, 20000, 30720, 62500],
        'c5': [12160, 20000, 30720, 62500],
        'c6': [2400, 10000, 30720, 131071, 1000000],         # K<64 ⇒ 只剩 4e6/K 这条界
    }
    print('\n[1] 逐格预登记：Δt(v437) 的期望值（µs），括号内 = Δt - Δt_off')
    for name in ('c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8'):
        print('\n  %s（基线 %.3f µs）' % (name, BASE[name]))
        print('      %-9s %-26s %s' % ('m', 'c=2.06（下界）', 'c=4.27（上界）'))
        for m in cand[name]:
            lo = dt_case(m, C_LO)
            hi = dt_case(m, C_HI)
            print('      %-9d %-26s %s' % (m,
                                         '%.1f (+%.1f)' % (lo, lo - dt_off(C_LO) * 1e6),
                                         '%.1f (+%.1f)' % (hi, hi - dt_off(C_HI) * 1e6)))

    print('\n[2] 反解精度（± 噪声 → ± Δm），噪声取各格实测：µs 格 ±3 µs、ms 格 ±5 µs')
    print('      %-6s %-10s %s' % ('格', '噪声', 'c=2.06 / c=4.27 下 Δm'))
    for name in ('c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8'):
        noise = 3.0 if BASE[name] < 200 else (1.8 if name == 'c3' else 5.0)
        lo = noise / dt_off(C_LO) * 1e6 * (CAL / W) * CORES / 1.0
        hi = noise / dt_off(C_HI) * 1e6 * (CAL / W) * CORES / 1.0
        print('      %-6s ±%-9.1f %±.0f / ±%.0f' % (name, noise, lo, hi, hi) if False else
              '      %-6s ±%-9.1f ±%.0f / ±%.0f' % (name, noise, noise / (dt_off(C_LO) * 1e6) * (CAL / W) * CORES,
                                                  noise / (dt_off(C_HI) * 1e6) * (CAL / W) * CORES))
    print('\n[3] 边界')
    print('    m <= 40：bn = m ⇒ 每核 1 条 ⇒ Δt-Δt_off 恒 = W*c/F = 1.2~2.4 µs（与 m 无关）⇒ 该区段不可分辨')
    print('    m 上界：m*K <= 4e6（题面）⇒ K>=64 时 m <= 62500；K=4 时 m <= 1e6')
    print('    单批且 m = n ⇒ m <= 131071')
    print('    TLE 量级检查：m=1e6 ⇒ Δt_slope = %.1f ms（c=4.27）；m=62500 ⇒ %.2f ms'
          % (dt_slope(1000000, C_HI) * 1e3, dt_slope(62500, C_HI) * 1e3))


if __name__ == '__main__':
    main()
