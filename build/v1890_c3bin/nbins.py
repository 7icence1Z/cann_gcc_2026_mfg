# -*- coding: utf-8 -*-
"""v1890-c3bin 解析：x-bucket 臂的 win 分布 + 体积账 + nbins 表 (read-only, no fire)."""
import math
import random

N = 20480          # c3 上界
M = 1792
CORES = 40
NQ = M / CORES     # 44.8 查询/核
FREQ = 1803.0      # cycle / us
C = 512            # 建表块宽（沿用 c6）
NOPS = 7           # 查询内层算术 op 数（6 arith + 1 GatherMask）；另 +2 Cast（half->f32）

# ---------- 1) win 分布（均匀点云 + 均匀查询中心，两种 f） ----------
def win_stats(n, nbins, f, reps=1792, seed=7):
    rnd = random.Random(seed)
    xs = [rnd.random() for _ in range(n)]
    xs.sort()
    r = f / 2.0
    cum = [0] * (nbins + 1)
    for v in xs:
        b = int(v * nbins)
        if b >= nbins:
            b = nbins - 1
        cum[b + 1] += 1
    for b in range(nbins):
        cum[b + 1] += cum[b]
    wins = []
    for _ in range(reps):
        y0 = rnd.random()
        lo = y0 - r
        hi = y0 + r
        b0 = int(lo * nbins)
        b1 = int(hi * nbins)
        b0 = 0 if b0 < 0 else (nbins - 1 if b0 > nbins - 1 else b0)
        b1 = 0 if b1 < 0 else (nbins - 1 if b1 > nbins - 1 else b1)
        wins.append(cum[b1 + 1] - cum[b0])
    wins.sort()
    p50 = wins[len(wins) // 2]
    p90 = wins[int(len(wins) * 0.9)]
    mx = wins[-1]
    return p50, p90, mx

def al_of(win, qch):
    blocks = max(1, (win + qch - 1) // qch)
    return blocks * qch, blocks

def arm_cycle(win, qch):
    al, blocks = al_of(win, qch)
    return blocks * NOPS * (al / 64.0 + 2.0)

# ---------- 2) 建表价（c6 尺：一条 op 在 al lane 上 = al/64+2 cycle；stub 价 10.27/op@512） ----------
def build_cycle(n, nbins, place_ops=4):
    chunks = (n + C - 1) // C
    per_chunk = nbins * (2 + place_ops) + 7          # count 2 + place 4~6 + 桶号链 7
    ops = chunks * per_chunk + 2 * chunks + 2 * (chunks + 1)
    return ops * 10.27, ops

# ---------- 3) 基线扫描价（c3rest 实测区间，cycle/查询） ----------
BASE_LO, BASE_HI = 1001.0, 1373.0     # build/cb01/c3rest/NOTES.md ③：bq=2.065 × 482~665
BASE_1BLK = 482.0                      # 单块 2048 lane 含 GatherMask 的价（下界口径）

print('N=%d M=%d 每核查询=%.1f  n=%d' % (N, M, NQ, N))
print()
print('=== A. 基线扫描段到底多深 ===')
print('bq = 2.065 块/查询 (v438-pchunk P=2585, m=1252) -> 扫 %d 点 = %.1f%% of n' % (2.065 * 2048, 2.065 * 2048 / N * 100))
print('c3rest 实测扫描段 = %.0f~%.0f cycle/查询 = %.1f~%.1f us/核' % (BASE_LO, BASE_HI, BASE_LO * NQ / FREQ, BASE_HI * NQ / FREQ))
print('全体机身 = 4018 cycle/查询 (v940) -> 扫描占 %.0f%%~%.0f%%' % (BASE_LO / 4018 * 100, BASE_HI / 4018 * 100))
print()
print('=== B. 两套前提的自洽性 ===')
for f in (0.04, 0.139):
    hitfrac = math.pi * (f / 2.0) ** 2
    hits_in_4229 = hitfrac * 4229
    print('f=%.3f -> 命中占比 %.4f%% -> 4229 点里命中 %.1f 个 -> k=64 %s' %
          (f, hitfrac * 100, hits_in_4229, '能满(=> bq~2.1)' if hits_in_4229 >= 64 else '填不满(=> 必须扫完 10 块)'))
print()
rows = []
for f in (0.04, 0.139):
    print('=== C. f=%.3f 的 nbins 表（QCH=1024） ===' % f)
    print('| nbins | win p50 | win p90 | win max | al p50 | 块 | 查询内层 cycle | 建表 cycle/核 | 建表/查询 | 合计 对基线(低) | 合计 对基线(高) | Δus(低~高) |')
    print('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for nb in (8, 16, 32, 64, 96, 128):
        p50, p90, mx = win_stats(N, nb, f)
        al, blocks = al_of(p50, 1024)
        q = arm_cycle(p50, 1024)
        bc, ops = build_cycle(N, nb)
        bq = bc / NQ
        tot = q + bq
        d_lo = BASE_LO - tot
        d_hi = BASE_HI - tot
        rows.append((f, nb, p50, p90, mx, al, blocks, q, bc, bq, tot, d_lo, d_hi))
        print('| %d | %d | %d | %d | %d | %d | %.0f | %d | %.0f | %.0f | %+.0f | %+.0f | %+.1f~%+.1f |' %
              (nb, p50, p90, mx, al, blocks, q, bc, bq, tot, d_lo, d_hi,
               d_lo * NQ / FREQ, d_hi * NQ / FREQ))
    print()

print('=== D. 若按 lead 的前提（每查询扫全部 n = 10 块，2240 cycle） ===')
print('| nbins | f=0.04 查询内层 | 建表/查询 | 合计 | 对基线 2240 | Δus |')
print('|---|---|---|---|---|---|')
for nb in (8, 16, 32, 64):
    p50, _, _ = win_stats(N, nb, 0.04)
    q = arm_cycle(p50, 1024)
    bc, _ = build_cycle(N, nb)
    bq = bc / NQ
    print('| %d | %.0f | %.0f | %.0f | %+.0f | %+.1f |' % (nb, q, bq, q + bq, 2240 - (q + bq), (2240 - (q + bq)) * NQ / FREQ))
print()
print('=== E. 建表在 ≤8000 cycle/核 目标下可行吗 ===')
for nb in (1, 2, 4, 8, 16):
    bc, ops = build_cycle(N, nb)
    print('nbins=%3d -> %.0f cycle/核 (%.2f x 8000)' % (nb, bc, bc / 8000))
