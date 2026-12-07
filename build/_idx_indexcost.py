# -*- coding: utf-8 -*-
"""索引方案成本算术 —— 按第 200 炮 v437-mprobe 的新形状（n = m = 26000）重算。

只读、纯算。所有输出供 handoff/gpt/index/INDEX_DESIGN.md 引用。
单价来源：真机微基准（0.618 cyc/点、1266 cyc/2048 点块、UB 标量 7.2 cyc/次）。
"""
import math

F = 1.803e9
CORES = 40
N = 26000.0
M = 26000.0
QUERY = M / CORES          # 650 查询/核
BLK = 2048.0
CHUNK = math.ceil(N / BLK)  # 13 块
CY_PT = 0.618              # 真机单价
CY_D2 = 0.2                # 五趟 d2 的纯距离价
K = 64.0                   # c4 的槽数
OUR_US = 1559.979
TOP_US = 103.879
TOUCH = 7.2

our_cyc = OUR_US * 1e-6 * F
top_cyc = TOP_US * 1e-6 * F
ours_per_q = our_cyc / QUERY
top_per_q = top_cyc / QUERY
print("n=m=%.0f  每核 %.0f 查询  全扫 %.0f 块 = %.0f cyc/查询" % (N, QUERY, CHUNK, N * CY_PT))
print("全扫(40核)  = %.2f ms" % (QUERY * N * CY_PT / F * 1e3))
print("我们 %.0f us => %6.0f cyc/查询 => 扫 %5.0f 点 (%.2f 块) = 全扫的 %.1f%%"
      % (OUR_US, ours_per_q, ours_per_q / CY_PT, ours_per_q / CY_PT / BLK,
         100 * ours_per_q / (N * CY_PT)))
print("榜首 %.0f us => %6.0f cyc/查询 => 扫 %5.0f 点 (%.2f 块)"
      % (TOP_US, top_per_q, top_per_q / CY_PT, top_per_q / CY_PT / BLK))
print("=> 裁剪需求 %.1fx" % (ours_per_q / top_per_q))
print()
for us in (103.879, 150, 200, 250, 300, 400, 500):
    pc = us * 1e-6 * F
    print("  总 %6.1f us => 每核 %6.0f cyc, 每查询 %4.0f cyc (建索引若占 30%% 则 %4.0f)"
          % (us, pc, pc / QUERY, 0.3 * pc / QUERY))

print()
print("== 1. 建索引：三条路 ==")
print("(a) 标量散列(每核全量 26000 点)  一次桶计数 3 触摸 = %6.0f cyc = %5.1f us  <-- 已 %0.1fx 超预算"
      % (N * 3 * TOUCH, N * 3 * TOUCH / F * 1e6, N * 3 * TOUCH / (100e-6 * F)))
print("    含 4 字段散写 (7 触摸)        = %6.0f cyc = %5.1f us" % (N * 7 * TOUCH, N * 7 * TOUCH / F * 1e6))

G = 300.0        # 一次 GatherMask(2048 lane) 的实测代价（v392 口径）


def masked_pass(chunks, cmp_cyc=32.0, g=G, dma=50.0):
    return chunks * (cmp_cyc + g + dma)


print("(b) 每核全量、向量掩码压实（无直方图/无游标/无原子）")
print("    单趟(每 cell 一遍 over 13 块) = %.0f cyc; 2g 趟(g=14) = %6.0f cyc = %5.1f us"
      % (masked_pass(CHUNK), 2 * 14 * masked_pass(CHUNK), 2 * 14 * masked_pass(CHUNK) / F * 1e6))
print("(c) 协作：每核只负责自己的 cell 段，读全量 13 块做掩码")
for g in (10, 14, 20, 28):
    cells = g * g
    own = cells / CORES
    b = own * masked_pass(CHUNK)
    print("    g=%2d (%4d cell, 每核 %4.1f 个) 建 = %6.0f cyc = %5.1f us  每 cell %.0f 点"
          % (g, cells, own, b, b / F * 1e6, N / cells))

print()
print("== 2. 查询侧分解（候选 = 圆盘覆盖 4 格 + 1.27 浪费系数）==")


def qcost(g, fixed, merge, cy_test=CY_D2, bpt=12.0, bper=32.0):
    cand = 4.0 * (N / (g * g)) * 1.27
    dma = cand * bpt / bper
    return cand, dma + cand * cy_test + merge + fixed


for fixed, merge, tag in ((300, 200, "乐观: 固定 300 / 4路归并 200"),
                          (500, 400, "保守: 固定 500 / 归并 400"),
                          (856, 200, "实测固定件 856/块 + 归并 200")):
    print("  --", tag)
    for g in (10, 14, 20, 28):
        cand, q = qcost(g, fixed, merge)
        cells = g * g
        b = (cells / CORES) * masked_pass(CHUNK)
        tot = QUERY * q + b
        print("    g=%2d 候选 %4.0f 查询 %5.0f cyc 建 %5.1f us 总 %6.1f us = %4.1fx 均分 %.1f"
              % (g, cand, q, b / F * 1e6, tot / F * 1e6, OUR_US / (tot / F * 1e6),
                 100 / (1 + math.log((tot / F * 1e6) / TOP_US) / math.log(1.5))))

print()
print("== 3. j 序：三条路的代价/查询（预算 = 277 cyc）==")
cand = 4.0 * (N / 400) * 1.27
print("候选 %.0f 个。目标: 取 j 最小的 64 个" % cand)
for name, cy in (("① 256-lane bitonic 排序(36 阶 x 6 原语 x 4 slot)", 36 * 6 * 4),
                 ("② 4 路标量归并 (64 步 x 4 取最小)", 64 * 4),
                 ("③ 掩码按 j 扫 (406 字, 取前 64 bit)", 406 * 7),
                 ("④ 单格吸收(格 >> r): 一次连续 DMA, 无需排序", 0)):
    print("   %-46s %5.0f cyc  %s" % (name, cy, "OK" if cy <= 277 else "超预算 %.1fx" % (cy / 277)))

print()
print("== 4. fp16 预筛的模糊带 ==")
d_abs = 5.06e-5
r2 = 1.55e-4
amb = 470 * min(1.0, 2 * d_abs / r2)
print("δ=%.2e, r²=%.2e => 模糊带 2δ/r² = %.0f%% ；命中 470 点 => 需 fp32 复核 %.0f 点/查询"
      % (d_abs, r2, 100 * 2 * d_abs / r2, amb))
print("复核代价 = %.0f 点 x (12B DMA + 0.2 cyc) = %.0f cyc/查询 = %.1f us 总"
      % (amb, amb * 12 / 32 + amb * 0.2, QUERY * (amb * 12 / 32 + amb * 0.2) / F * 1e6))

print()
print("== 5. 判分灵敏度（c4 单格）==")


def score(t):
    return 100.0 / (1.0 + math.log(t / TOP_US) / math.log(1.5))


cur = score(OUR_US)
for t in (500, 400, 300, 260, 250, 200, 150, TOP_US):
    print("  c4 %6.1f us => %5.2f 分  d=+%.2f  8 格均分 +%.2f"
          % (t, score(t), score(t) - cur, (score(t) - cur) / 8))

print()
print("== 6. 输出缓冲当草稿的容量检查（n=m=26000, K=64）==")
E = M * K
buf = 2 * E * 8
need = N * 12 + 4096
print("2E*8 = %.1f MB; 索引需 %.2f MB (占 %.1f%%)" % (buf / 1e6, need / 1e6, 100 * need / buf))
print("每核结果区 = %.0f 查询 x %d 槽 x 16B = %.0f KB (UB %.0f KB; 逐查询流式写, 不需常驻)"
      % (QUERY, int(K), QUERY * K * 16 / 1024, 192 * 1024 / 1024))
