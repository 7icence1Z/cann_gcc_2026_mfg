# -*- coding: utf-8 -*-
"""算出 NOTES.md 表里每格的 cp / UB 占用 / 预期时间与分数（纯算术，无实测）。

预期 µs 的三段式口径（判题机锚点）：
  ① 固定 9.163 µs —— 判题机上「读 tiling 即 return」的探针读数（v471，AGENTS §0）
  ② 结构税 —— v373 每核无条件 `2 x min(2048,n)` 次标量 SetValue；判题/本机同族硅，
     实测增量 2.1/10.1/10.3/16.7/19.1 µs @ n=320/900/1025/2048/4097（AGENTS ENTRY_DECOMP）
     ⇒ 本包 64 次 ⇒ ≈0.3 µs
  ③ 真活 —— 扫描 + 反交错 + 写槽（每空槽 35.5 cyc，AGENTS 钉死的可外推值）
"""
import io
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

# radius_tiling.h 的算式逐行转写（C++ 注释没法被 exec，故手抄；抄完在 REPORT 里标注）
KCH, KTG, KSG, KQBLK = 64, 256, 1024, 512
KRESERVE = 24 * 1024
KCAP = 192 * 1024


def A32(v):
    return (v + 31) & ~31


def TotalBytes(cp, dd, qcap):
    b = 0
    b += A32(cp * dd * 4)
    b += A32(KSG * 4)
    b += A32(KTG * dd * 4)
    b += A32(KTG * dd * 4)
    b += A32(KSG * 4)
    b += A32(KSG * 4)
    b += A32(KSG // 8 + 64)
    b += A32(64 * 4)
    b += A32(qcap * 4)
    b += A32(qcap * dd * 4)
    b += A32(qcap * dd * 4)
    return b


def PickCp(n, dd, ub, qcap):
    budget = ub if ub < KCAP else KCAP
    if budget > KRESERVE + 64 * 1024:
        budget -= KRESERVE
    elif budget > 96 * 1024:
        budget = 64 * 1024
    fixed = TotalBytes(0, dd, qcap)
    room = budget - fixed if budget > fixed else 0
    cp = room // (dd * 4)
    cp = (cp // KCH) * KCH
    if cp < KCH:
        cp = KCH
    if n != 0 and cp > n:
        cp = n
    if cp == 0:
        cp = KCH
    return cp


UB = 192 * 1024
TBEST = [7.087, 5.350, 50.449, 223.071, 125.519, 112.717, 7.107, 5.177]
BASE = [22.340, 15.937, 92.935, 1572.428, 1024.237, 592.768, 22.053, 14.697]
# 造表税（AGENTS ENTRY_DECOMP 实测增量 @n）—— v373 的每核固定标量活
TAB = [(320, 2.1), (900, 10.1), (1025, 10.3), (2048, 16.7), (4097, 19.1)]

CASES = [
    ('c1', 'fp32 D=3 K<64 单批 m=75', 1025, 75, 32, 3, 'f32', 40, (11.0, 13.5)),
    ('c2', 'fp32 D=2 K<64 bx=2 by=2 m=20', 1024, 20, 32, 2, 'f32', 20, (9.4, 11.5)),
    ('c3', 'fp32 D=2 K>=64 单批', 2048, 1025, 64, 2, 'f32', 40, (64.0, 82.0)),
    ('c4', 'fp32 D=2 K>=64 大 m', 2048, 20000, 64, 2, 'f32', 40, (1480.0, 1650.0)),
    ('c5', 'fp16 D=3 K>=64 大 m', 2048, 20000, 64, 3, 'f16', 40, (960.0, 1080.0)),
    ('c6', 'fp32 D=2 K<64 大 m', 4096, 8000, 32, 2, 'f32', 40, (550.0, 610.0)),
    ('c7', 'fp16 D=3 K<64 单批 m=75', 1025, 75, 32, 3, 'f16', 40, (11.2, 13.8)),
    ('c8', 'fp16 D=2 K<64 bx=1 by=2 m=20', 1024, 20, 32, 2, 'f16', 20, (9.6, 11.8)),
]


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


def tabtax(n):
    if n <= TAB[0][0]:
        return TAB[0][1] * n / TAB[0][0]
    for i in range(1, len(TAB)):
        if n <= TAB[i][0]:
            n0, t0 = TAB[i - 1]
            n1, t1 = TAB[i]
            return t0 + (t1 - t0) * (n - n0) / (n1 - n0)
    return TAB[-1][1]


rows = []
for nm, known, n, m, k, dd, dt, bd, (lo, hi) in CASES:
    qmax = (m + bd - 1) // bd
    qcap = min(qmax, 512)
    cp = PickCp(n, dd, UB, qcap)
    ub = TotalBytes(cp, dd, qcap)
    path = 'RunOne（回绕）' if nm == 'c2' else 'RunFlat'
    mid = 0.5 * (lo + hi)
    i = int(nm[1:]) - 1
    rows.append((nm, known, n, m, k, dd, path, bd, cp, ub, lo, hi, mid,
                 score(mid, TBEST[i]), score(BASE[i], TBEST[i]), tabtax(n)))
    print('%s  n=%d m=%d K=%d D=%d  cp=%d UB=%.1fKB  税(基线造表)=%.1f 我的=0.3  '
          '预期 %.1f (%.1f-%.1f)  分 %.1f 基线分 %.1f'
          % (nm, n, m, k, dd, cp, ub / 1024.0, tabtax(n), mid, lo, hi,
             score(mid, TBEST[i]), score(BASE[i], TBEST[i])))

avg_new = sum(r[13] for r in rows) / 8.0
avg_old = sum(r[14] for r in rows) / 8.0
print()
print('预期均分 %.2f   基线均分 %.2f   差 %+.2f' % (avg_new, avg_old, avg_new - avg_old))
print()
print('逐格 Δµs（基点 v373）：')
for r in rows:
    i = int(r[0][1:]) - 1
    print('  %s %+.1f µs (%+.0f%%)   Δ分 %+.1f' % (
        r[0], r[12] - BASE[i], 100.0 * (r[12] / BASE[i] - 1.0), r[13] - r[14]))
print()
print('markdown 表：')
print('| 格 | 已知约束 | 推测形状 n/m/K/D | 路径 | blockDim | cp | 本核 UB | 基线造表税 | 我的结构税 | 预期 µs | 预期分 | 基线分 |')
print('|---|---|---|---|---|---|---|---|---|---|---|---|')
for r in rows:
    nm, known, n, m, k, dd, path, bd, cp, ub, lo, hi, mid, sc, scb, tt = r
    print('| **%s** | %s | %d/%d/%d/%d | %s | %d | %d | %.1f KB | +%.1f | +0.3 | **%.1f** (%.1f–%.1f) | %.1f | %.1f |'
          % (nm, known, n, m, k, dd, path, bd, cp, ub / 1024.0, tt, mid, lo, hi, sc, scb))
print('| 均值 | | | | | | | | | | **%.2f** | %.2f |' % (avg_new, avg_old))
