# -*- coding: utf-8 -*-
"""c6 剪枝可行性审计：所有数字一律现算，不抄文档。"""
import math

F   = 1.803e9          # A2 AIV 主频
B   = 40               # c6 blockDim（wide_axis: m*k>=65536）
M   = 52028            # budget/REPORT §3，两种尺子夹逼
TB  = 38.860           # tbest c6
T   = 385.774          # 我们 c6
L15 = math.log(1.5)

def score(t, tb=TB):
    return 100.0 / (1.0 + math.log(t / tb) / L15)

def cyc_per_q(t, m=M, b=B, f=F):
    return t * 1e-6 * b * f / m

print("== 0 校核 ==")
print(f"score(TB)={score(TB):.3f}  score(T)={score(T):.3f}  (期望 100 / 15.01)")
print(f"us -> cyc/q : {cyc_per_q(T):.1f}   1% 提速值均分/8 = {(score(T*0.99)-score(T))/8:+.4f}")
print(f"到 2x 的分数 : t={T/2:.1f} -> {score(T/2):.2f}  delta 均分 {(score(T/2)-score(T))/8:+.3f}")
for frac in (0.45, 0.40, 0.35, 0.30):
    tt = T*frac
    print(f"  提速到 {1/frac:.2f}x (t={tt:7.1f}) score={score(tt):6.2f} 均分{'+' if score(tt)>score(T) else ''}{(score(tt)-score(T))/8:.3f}")

print("\n== 1 输出 / 写带宽地板 ==")
for k in (8, 9, 12, 16, 18):
    out = M*k*16
    print(f"k={k:2d}: out={out/1e6:6.2f} MB  floor@400GB/s={out/400e9*1e6:5.2f} us"
          f"  floor@342GB/s={out/342e9*1e6:5.2f} us"
          f"  tbest/floor@400={TB/(out/400e9*1e6):.3f}x  我们@400={T/(out/400e9*1e6):.3f}x")

print("\n== 2 逐查询算术：整段扫描 vs 单块 ==")
for n in (4097, 6144, 8192):
    nb = math.ceil(n / 512)
    for c in (0.0156, 0.029, 0.048):
        full = nb * 6 * 512 * c          # 6 条 (DD=2)
        one = 1 * 6 * 512 * c
        print(f"n={n:5d} nblk={nb:2d} lane价{c:.4f}: 全扫={full:7.1f}  单块={one:6.1f}"
              f"  (实测机身 {cyc_per_q(T):.0f})  全扫/实测={full/cyc_per_q(T):.2f}x")

print("\n== 3 反解『对手 250 候选』 ==")
tpq = cyc_per_q(TB)
print(f"tbest = {tpq:.2f} cyc/查询 (含 33 us 级写 DMA 摊薄)")
for c in (0.0156, 0.029, 0.036, 0.048):
    lanes = tpq / c
    print(f"  lane价{c:.4f} -> {lanes:6.0f} lane-槽 / 6 条 = {lanes/6:6.0f} 个候选;"
          f" 我们单块 512 -> 我们已在此档")

print("\n== 4 块级 AABB / 任何轴对齐划分的必败性 ==")
for rho in (0.031, 0.05, 0.10):
    for blk in (512, 2048):
        skip = (1 - rho) ** blk
        print(f"rho={rho:.3f} blk={blk:4d}: P(块内无命中)={skip:.3e} -> 可跳过率")

print("\n== 5 早退下界 vs 我们的扫点量 ==")
for k in (12, 16):
    for rho in (0.031, 0.05):
        L = k / rho
        print(f"k={k} rho={rho:.3f}: 第 k 个命中位置 L={L:6.0f} 点"
              f"  -> 需扫块数={math.ceil(L/512)}  我们=1 块(512)  比值={math.ceil(L/512)}")

print("\n== 6 point-major（m>>n）对子量 ==")
for n in (4097, 6144, 8192):
    for rho in (0.031, 0.05):
        pairs = M * rho * n
        print(f"n={n:5d} rho={rho:.3f}: 每点被 {M*rho:6.0f} 条查询需要 -> 对子={pairs:.3e}"
              f"  标量1cyc/对 -> 每核 {pairs/B/F*1e6:7.1f} us")
        break
print("  对照：grid 臂 每查询 1 块 = 512 lane -> 总 lane = %.3e, @0.029 -> 每核 %.1f us"
      % (M*512, M*512*6*0.029/B/F*1e6))

print("\n== 7 剪枝的收益上限（只动算术项，其余不动） ==")
base = cyc_per_q(T)
for cand in (320, 250, 184, 128, 64):
    al = math.ceil(cand/64)*64
    save_vec = (512-al)*6*0.029
    nseg0, nseg1 = 512//32, al//32
    save_mask = (nseg0-nseg1)*0.8          # 边际价（v773/v648 口径），不是 8.5
    d = save_vec + save_mask
    print(f"候选 {cand:4d} -> al={al:4d}: 省向量 {save_vec:5.1f} + 省分段 {save_mask:5.1f}"
          f" = {d:5.1f} cyc/q  t={T*(base-d)/base:7.1f} us  均分{(score(T*(base-d)/base)-score(T))/8:+.3f}")

print("\n== 8 cells 臂对 c6 的估算（用 poolcount 实测 used≈g*n/nc） ==")
for nc in (80, 240):
    g = 2.46
    used = g*8192/nc
    al = math.ceil(used/64)*64
    v = 6*al*0.029
    build = 8192*nc/M*2.2
    print(f"nc={nc:3d} used={used:5.0f} al={al:4d}: 向量{v:5.1f} 建表{build:5.1f}"
          f" 合计~{v+build:5.1f} cyc/q vs grid {base:.0f}")
