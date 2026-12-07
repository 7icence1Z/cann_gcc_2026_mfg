# -*- coding: utf-8 -*-
"""PLANE_BREAKEVEN 的算术底座（纯算术，零平台）。输出 markdown 表，供 NOTES 抄录。"""
import math

G = 1.19                    # cycle/element  (FACTS §17.1 / §49.1，三路独立)
P_B = 1317.0 / 8192.0       # cycle/byte   (1317 cycle / 2048 fp32 lane = 8192 B)
LIMB = 188 * 1024           # UB 闸门

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

CELL = {
    # name: dict(DD, esz, bulk, loads, nq, t, tbest)
    'c4': dict(DD=2, esz=4, bulk=2048, loads=46, nq=25757/40.0, t=585.741, tb=85.356),
    'c5': dict(DD=3, esz=2, bulk=2048, loads=33, nq=5100/40.0,  t=266.638, tb=67.390),
}
for k, c in CELL.items():
    c['D']      = P_B * c['bulk'] * c['DD'] * c['esz']      # 一次交织 DataCopy 的价
    c['Gat']    = c['DD'] * c['bulk'] * G                    # 一次 DD 路 Gather 的价
    c['W']      = c['D'] + c['Gat']                          # 一次装载的全部去交错工作量
    c['body']   = c['t'] * 1.8e3 / c['nq']                   # cycle / 查询
    c['Wq']     = c['W'] * c['loads'] / c['nq']              # 折成 cycle / 查询
    c['s0']     = score(c['t'], c['tb'])

print("== 单次装载的账面（bulk=2048 整点） ==")
print("| 格 | DD/精度 | 交织 DataCopy `D` | DD 路 Gather | 合计 `W` | `W`/查询 | 占机身 | 机身 cycle/查询 |")
print("|---|---|---|---|---|---|---|---|")
for k, c in CELL.items():
    print("| %s | %d/%s | %.0f | %.0f | **%.0f** | %.0f | **%.1f%%** | %.0f |" % (
        k, c['DD'], 'fp32' if c['esz'] == 4 else 'fp16', c['D'], c['Gat'], c['W'],
        c['Wq'], 100 * c['Wq'] / c['body'], c['body']))

print()
print("== 盈亏平衡 `c`（一个 strided DataCopyPad 搬 bulk 个块） ==")
for k, c in CELL.items():
    cb1 = G                                            # 口径 i：只记 Gather 消失
    cb2 = (c['D'] + c['Gat']) / c['DD'] / c['bulk']    # 口径 ii：连 DataCopy 一起记
    print("%s: 口径i %.4f cycle/块 (=%.0f/2048块) · 口径ii %.4f cycle/块 (=%.0f/2048块)" % (
        k, cb1, cb1 * 2048, cb2, cb2 * 2048))
print("共通：口径ii 的解析式 c* = (1 + P_B*esz*DD/DD)*bulk*... = 见下")
for k, c in CELL.items():
    print("  %s: 每块字节 = %d*%d*%d = %d B ⇒ 扇区膨胀后 %.2f cycle/块（带宽地板）" % (
        k, c['DD'], c['esz'], 1, c['DD'] * c['esz'],
        c['DD'] * c['esz'] * P_B))
print("    ⇒ DD=2 fp32 地板 1.29 vs 平衡 1.83（余量 1.4×）；DD=3 fp32 地板 1.93 > 1.83（结构性死）")

print()
print("== 三条曲线（口径 ii，W 含 DataCopy） ==")
hdr = "| c/块 | 口径 | c4 省 cycle/查询 | c4 省 | c4 新 µs | c4 分 | c4 Δ均分 | c5 省 cycle/查询 | c5 省 | c5 新 µs | c5 分 | c5 Δ均分 | 合计 Δ均分 |"
print(hdr)
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for cblk, lab in ((G / 4, 'Gather/4'), (G / 2, 'Gather/2'), (G, '= Gather')):
    row = ["%.4f" % cblk, lab]
    tot = 0.0
    for k in ('c4', 'c5'):
        c = CELL[k]
        sv = c['Wq'] - c['loads'] * c['DD'] * c['bulk'] * cblk / c['nq']
        frac = sv / c['body']
        t2 = c['t'] * (1.0 - frac)
        s2 = score(t2, c['tb'])
        tot += s2 - c['s0']
        row += ["%.0f" % sv, "%.1f%%" % (100 * frac), "%.1f" % t2, "%.2f" % s2, "%+.3f" % ((s2 - c['s0']) / 8)]
    row.append("%+.2f" % (tot / 8))
    print("| " + " | ".join(row) + " |")

print()
print("== 实测点（v380-notab，4 B 跨步 DataCopyPad = 5~11 ns/点/平面） ==")
for ns in (5, 8, 11):
    cblk = ns * 1.8      # ns × 1.8 GHz = cycle
    row = ["%.2f" % cblk, "v380 %.0f ns" % ns]
    for k in ('c4', 'c5'):
        c = CELL[k]
        sv = c['Wq'] - c['loads'] * c['DD'] * c['bulk'] * cblk / c['nq']
        frac = sv / c['body']
        t2 = c['t'] * (1.0 - frac)
        s2 = score(t2, c['tb'])
        row += ["%.0f" % sv, "%+.1f%%" % (100 * frac), "%.1f" % t2, "%.2f" % s2, "%+.3f" % ((s2 - c['s0']) / 8)]
    tot = (score(CELL['c4']['t'] * (1 - (CELL['c4']['Wq'] - CELL['c4']['loads']*CELL['c4']['DD']*CELL['c4']['bulk']*cblk/CELL['c4']['nq'])/CELL['c4']['body']), CELL['c4']['tb'])
           + score(CELL['c5']['t'] * (1 - (CELL['c5']['Wq'] - CELL['c5']['loads']*CELL['c5']['DD']*CELL['c5']['bulk']*cblk/CELL['c5']['nq'])/CELL['c5']['body']), CELL['c5']['tb'])
           - CELL['c4']['s0'] - CELL['c5']['s0']) / 8
    row.append("%+.2f" % tot)
    print("| " + " | ".join(row) + " |")

print()
print("== 反证阈值：c 大到多少就 < +0.5 均分 / 变成负 ==")
for k in ('c4', 'c5'):
    c = CELL[k]
    # 单格 +0.5 对应的 c
    for target in (0.5, 0.0):
        lo, hi = 0.0, 100.0
        for _ in range(80):
            mid = (lo + hi) / 2
            sv = c['Wq'] - c['loads'] * c['DD'] * c['bulk'] * mid / c['nq']
            s2 = score(c['t'] * (1 - sv / c['body']), c['tb'])
            if s2 - c['s0'] > target:
                lo = mid
            else:
                hi = mid
        print("  %s 单格 Δ=%+.1f 分 ⇒ c ≤ %.3f cycle/块 (=%.0f /2048块)" % (k, target, lo, lo * 2048))

print()
print("== c4/c5 的 max 单格增益（c→0，即完全免费） ==")
for k in ('c4', 'c5'):
    c = CELL[k]
    s2 = score(c['t'] * (1 - c['Wq'] / c['body']), c['tb'])
    print("  %s: %.2f → %.2f ⇒ Δ %+.2f 分 ⇒ 均分 %+.3f" % (k, c['s0'], s2, s2 - c['s0'], (s2 - c['s0']) / 8))

print()
print("== UB 布局核算（字节） ==")
units = [('stride', 0, 8192), ('serial', 8192, 8192),
         ('plane0', 16*1024, 8192), ('plane1', 24*1024, 8192), ('plane2', 32*1024, 8192),
         ('packed0', 40*1024, 16384), ('packed1', 56*1024, 16384), ('packed2', 72*1024, 16384), ('packed3', 88*1024, 16384),
         ('raw', 104*1024, 24576), ('halves', 128*1024, 12288),
         ('dist', 104*1024, 16384), ('term', 120*1024, 16384), ('work/hits', 136*1024, 16384),
         ('mask', 152*1024, 512), ('cut0', 152*1024+512, 256), ('cut1', 152*1024+768, 256),
         ('rows', 154*1024, 16384), ('ys', 170*1024, 6144), ('counts', 170*1024+6144, 2048)]
end = max(b + s for _, b, s in units)
print("UB 末端 = %d B；闸门 %d B；余量 = %d B" % (end, LIMB, LIMB - end))

def covered(lo, hi):
    """raw / halves 是否被算术缓冲完全覆盖"""
    cov = []
    for n, b, s in units:
        if n in ('dist', 'term', 'work/hits', 'mask', 'cut0', 'cut1', 'packed3', 'plane2'):
            cov.append((b, b + s))
    pts = sorted(cov)
    merged = []
    for a, b in pts:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    free = []
    cur = lo
    for a, b in merged:
        if b <= cur or a >= hi:
            continue
        if a > cur:
            free.append((cur, min(a, hi)))
        cur = max(cur, b)
        if cur >= hi:
            break
    if cur < hi:
        free.append((cur, hi))
    return free

for n, b, s in units:
    if n in ('raw', 'halves'):
        print("  %-7s [%d, %d) 释放后真正空出来的区间 = %s" % (n, b, b + s, covered(b, b + s)))
print()
print("packet 放大可行性：capacity=packet+slab=4096 ⇒ packed(d) 占 16 KiB/槽（4 槽间距钉死）")
print("  尾部余量 %d B / 4 槽 ⇒ 每槽最多 +%d B = +%d float ⇒ packet ≤ %d" % (
    LIMB - end, (LIMB - end) // 4, (LIMB - end) // 16, 2048 + (LIMB - end) // 16))
