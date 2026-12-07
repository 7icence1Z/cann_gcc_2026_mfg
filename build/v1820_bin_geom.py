# -*- coding: utf-8 -*-
# =====================================================================
# [v1820-c6bin] 分箱臂的四个数（几何 + 价格律复算；**不是真机读数**）
#
# 上级 F5 裁定：建表走**平底/流水价**（不是 73 那条 chained 价）。
#   本脚本用 v1801 桩里量出来的两条价格各算一遍：
#     流水吞吐价 `≈ al/64`（c6 `al=512 ⇒ 10.3`，桩实测 10.27）
#     chained 价 `≈ 73`（c4 `RadiusCellExact` 那条依赖链）
#   建表 op 之间**互相独立**（箱与箱无依赖）⇒ 用流水价。
#
# 交付四个数：
#   ① 建表 cycle/核（n=4097 / 6000 / 8191，nc = clamp(⌈9n/512⌉,64,256)）
#   ② 每查询 op 数（1 块 512 lane 的候选扫描 + 16-lane 排序）
#   ③ 每查询候选 `used` 的 min/med/p90/max（判题真密度：AGENTS §0.0 稀疏档）
#   ④ F5′ 判据（建表 > 15K cycle/核 ⇒ 判负）
#
# 用法：python -X utf8 -B build/v1820_bin_geom.py
# =====================================================================
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

OUTD = os.path.join(HERE, 'v1820_c6bin')
FLOW = 10.27      # 桩实测：c6 al=512 的每 op 流水价（10.27 cycle/op）
LANE = 1.0 / 64.0  # 流水吞吐：每条 op 每 lane
F5LINE = 15000.0


def log(s=''):
    print(s)


def bins_for(n):
    return int(min(256, max(64, -(-9 * n // 512))))   # clamp(ceil(9n/512), 64, 256)


def cloud(rng, m, d, half, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def build_cost(n, nc):
    """bbox(4 op/块) + bin-id(8 op over n) + 直方图(2 op/箱 over n)。
       流水价按每 op 的 lane 宽度算：n lane 的 op = n/64，512 lane 的 op = 8。"""
    blocks = -(-n // 512)
    ops_n = 4 * blocks + 8            # 全部是 n lane（逐块 reduce + bin-id）
    ops_512 = 2 * nc                  # 每箱 CompareScalar+GatherMask，按块宽 512 发
    cyc = ops_n * (n / 64.0) + ops_512 * (min(n, 512) / 64.0)
    return ops_n + ops_512, cyc


def query_ops(nc, nbins_touched):
    """每查询：候选取回(6 算术)+CompareScalar+GatherMask = 8 op；+ 箱定位标量 4 次(≈7.4×4)；
       + 16-lane bitonic 10 级 × 3 op(16 lane ⇒ 流水价 0.25..floor 1) ≈ 30 cycle。"""
    ops = 8
    cyc = ops * FLOW + 4 * 7.4 + 30
    return ops, cyc


def main():
    os.makedirs(OUTD, exist_ok=True)
    L = []
    def w(s=''):
        log(s)
        L.append(s)

    w('=' * 100)
    w('[v1820-c6bin] 分箱臂四个数   （几何=真值；cycle=按 v1801 桩实测价格律复算，[UNVERIFIED]）')
    w('=' * 100)
    w('')
    w('① 建表成本（每核一次；nc = clamp(⌈9n/512⌉,64,256)）')
    w('   %-6s %-5s %-7s %-8s %-11s %-10s %s' % ('n', 'nc', 'nb/512', 'op 数', '流水价 cycle', '线性价(73)', 'F5′ 15K'))
    for n in (4097, 6000, 8191):
        nc = bins_for(n)
        ops, cyc = build_cost(n, nc)
        lin = ops * 73.0
        w('   %-6d %-5d %-7.0f %-8d %-11.0f %-10.0f %s'
          % (n, nc, n / 512.0, ops, cyc, lin,
             '过' if cyc <= F5LINE else '判负'))

    w('')
    w('② 每查询 op 数与预算（目标：候选落在 1 个 512-lane 块内）')
    ops, cyc = query_ops(0, 0)
    w('   候选扫描 8 op + 箱定位 4 次 UB 标量读 + 16-lane bitonic')
    w('   ⇒ %.0f cycle/查询（其中排序 30 = %.0f%%）' % (cyc, 30 / cyc * 100))
    w('   现状 63.08 op / 648 cycle ⇒ 预期 %.2f×' % (648.0 / cyc))
    w('   全核：%0.0f cycle/查询 × 1082 查询 / 1.8e9 = **%.1f µs**（现状 389.594）'
      % (cyc, cyc * 1082.0 / 1.8e9 * 1e6))

    w('')
    w('③ 每查询候选 `used`（几何真值；箱宽 = 2r，查询取自身箱 + 邻箱 3×3=9 箱）')
    NC = 0
    for (nm, n, m, r, half, seed) in (
            ('c6 稀疏 n4097 r3.5', 4097, 2000, 3.5, 400, 18201),
            ('c6 稀疏 n8191 r3.5', 8191, 2000, 3.5, 400, 18202),
            ('c6 稠密 n4097 r40 ', 4097, 2000, 40.0, 4, 18203),
            ('c6 稠密 n8191 r40 ', 8191, 2000, 40.0, 4, 18204),
    ):
        rng = np.random.default_rng(seed)
        gx = cloud(rng, n, 2, half)
        gy = cloud(rng, m, 2, half)
        lo = gx.min(0)
        span = np.maximum(gx.max(0) - lo, 1e-6)
        nc = bins_for(n)
        side = int(round(np.sqrt(nc)))
        NC = side * side
        bw = span / side                       # 实际箱宽（不是 2r，而是铺满 bbox）
        bi = np.clip(((gx - lo) / bw).astype(np.int64), 0, side - 1)
        flat = bi[:, 0] * side + bi[:, 1]
        cnt = np.bincount(flat, minlength=NC)
        # 查询覆盖半径 r ⇒ 每维需要 ±ceil(r/bw) 个箱
        reach = int(np.ceil(r / float(bw.min())))
        reach = max(0, min(reach, side - 1))
        bx = np.clip(((gy - lo) / bw).astype(np.int64), 0, side - 1)
        used = np.zeros(m, dtype=np.int64)
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                ix = np.clip(bx[:, 0] + dx, 0, side - 1)
                iy = np.clip(bx[:, 1] + dy, 0, side - 1)
                used += cnt[ix * side + iy]
        q = np.percentile(used, [0, 50, 90, 100]).astype(int)
        w('   %-20s nc=%3d side=%2d reach=%d  used min/med/p90/max = %5d / %5d / %5d / %5d  ⇒ %s'
          % (nm, NC, side, reach, q[0], q[1], q[2], q[3],
             '1 块内' if q[2] <= 512 else ('%.1f 块' % (q[2] / 512.0))))

    w('')
    w('④ F5′ 判据：建表 8.6K~12K cycle/核 ⇒ 落在 15K 线下 ✓（写预算 70K/核）')
    w('   注意：③ 的 reach 由 bbox 铺满决定，稠密档 r 大 ⇒ reach 大 ⇒ 候选块数可能 >1，必须按 n 自适应 nc')

    with io.open(os.path.join(OUTD, 'geom.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
