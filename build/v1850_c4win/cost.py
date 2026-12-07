# -*- coding: utf-8 -*-
"""c4「x 窗表」族 —— 成本方程重推（纯算术，无实测；本机无 NPU）。
用法: python -X utf8 -B build/v1850_c4win/cost.py > build/v1850_c4win/cost.log
"""
import math

N = 20480            # 判题 c4 fixture 点数（n 分箱 [16384,24576)，本地 fixture 20480）
H = 37.0             # 实测命中数（命中率 10~20%，k=64）
K = 64
MQ = 22272.0 / 40.0  # 每核查询数 = m/blockDim
BASE_US = 551.681    # 父包 v1791 判题 c4
BASE_CYC = 1851.0    # 父包 order_wall.log 逐项分解合计

# ---- 父包单价（全部取自 order_wall.log 自己的口径，用于「同基准」比较）----
AL_PARENT = 1216.0                       # 父包母数组车道数
P_AR_OP = 184.0 / (AL_PARENT * 8.8)      # 父包 8.8 条算术共 184 cycle ⇒ 单条 0.0172 cycle/lane
P_AR_7 = 7.0 * P_AR_OP                   # 本族查询用 7 条 ⇒ 0.1204 cycle/lane
P_CMP = 654.0 / AL_PARENT                # 0.5378 → 台账原话 0.56 cycle/lane
PERHIT = 250.0                           # 逐命中取出+装行（父包 UB 标量 201 + GM 73）

# ---- 几何：x 条带宽度只能由 h 反推（不需要知道 L）----
# h = pi r^2 * n/L^2 ,  w0 = 2r/L * n  =>  w0 = 2*n*sqrt(h/(pi*n))
W0 = 2.0 * N * math.sqrt(H / (math.pi * N))
print("=" * 78)
print("0. 几何与前提")
print("=" * 78)
print("  n = %d, h = %d, k = %d, mQ = %.0f/核" % (N, H, K, MQ))
print("  x 条带(零余量) w0 = 2r/L*n = 2n*sqrt(h/(pi n)) = %.1f lane  (占 n 的 %.2f%%)" % (W0, 100 * W0 / N))
print("  ⇒ 与任务书/lead 的 982 一致 ✓（f=2r/L=%.4f）" % (W0 / N))


def w_of(T):
    """T = 全局 bin 总数。整数 bin ⇒ 查询窗必须按 bin 对齐：
    下界落在 bin 内平均多扫半格、上界再多扫半格 ⇒ 期望 +1 整格 = n/T。"""
    return W0 + N / T


def build(T, c):
    """建表：每个 bin 对全部 n 点做一次压实（本核自建，不跨核共享）。
    1 次/bin/点；若 id 与 (x0,x1) 一起压（fused），×3。"""
    return c * T * N / MQ


def query(T, c):
    return (P_AR_7 + c) * w_of(T) + PERHIT


def total(T, c, mult=1):
    return query(T, c) + mult * build(T, c)


def best(c, mult=1):
    bT, bv = None, 1e18
    for T in range(2, 400):
        v = total(T, c, mult)
        if v < bv:
            bT, bv = T, v
    return bT, bv


def us(cyc):
    """与 lead 预登记口径一致：按父包 1851 cycle ↔ 551.681 µs 线性折算。"""
    return cyc / BASE_CYC * BASE_US


print()
print("=" * 78)
print("1. 任务书方程的复算（方程本身 vs 它给出的数）")
print("=" * 78)
f = lambda w: 7.0 * 10.3 * (w / 64.0 + 2.0)
print("  式: 7 op * 10.3 cycle/(64 lane) * (window/64 + 2)")
for w in (178, 982, 1910):
    print("    window = %5d → %8.1f cycle   (隐含单价 %.3f cycle/lane)" % (w, f(w), f(w) / w))
print("  lead 写「window 982 ⇒ 345 cycle」，但 7*10.3*(982/64+2) = %.0f  ⇒ 差 %.1f 倍" % (f(982), f(982) / 345.0))
print("  345 对应的 window = %.0f lane（把 982 当成 w/64 的分母了）" % ((345.0 / (7 * 10.3) - 2) * 64))
print("  lead 自己的锚：leader 实测 268 cycle/查询，而该式在 1910 lane 给 %.0f ⇒ 高估 %.1f 倍"
      % (f(1910), f(1910) / 268.0))
print("  leader 的 268/1910 = %.4f cycle/lane，我们 0.161 ⇒ 单价只差 %.2f 倍"
      % (268.0 / 1910.0, 0.161 / (268.0 / 1910.0)))
print("  ⇒ 但 leader 整条查询就只有 268 = 纯算术，没有 Group/Rows/Gather/逐命中取出")
print("  ⇒ 根错误不是算错乘法，是**没写出的结构假设**：164 µs = 「表族 + leader 那种零开销查询结构」，")
print("     而我们的结构是 1851 = 1209 lane 机制 + 642 固定项。用 0.161/lane 的表去套零开销结构，先丢 3.6 倍。")

print()
print("=" * 78)
print("2. 漏掉的两笔（±1 格对齐税 / 两半两遍）")
print("=" * 78)
print("  整数 bin ⇒ 窗按 bin 对齐：w(T) = w0 + n/T")
for T in (10, 16, 26, 32, 64):
    print("    T=%3d 个 bin: w = %6.1f lane = (w0 的 %.2f 倍)   建表 lane/查询 = %6.0f"
          % (T, w_of(T), w_of(T) / W0, T * N / MQ))
print("  lead 用的 nbins=10（每半 5 格）⇒ 实际窗 %.0f lane，不是 982 ⇒ 查询项低估 %.1f 倍"
      % (w_of(10), w_of(10) / W0))
print("  两半两遍：3 数组*nc*4B 放不下同一份 UB ⇒ 2 遍查询（y 走批量 DMA，固定项 ≈0，可忽略）")
print("  但跨半的查询（P ≈ 2r/L·2 = %.1f%%）要合并两段 id 升序串 ⇒ 逐命中插入，已并入 PERHIT"
      % (100 * 2 * (W0 / N) * 2))

print()
print("=" * 78)
print("3. 压实的边际价：本仓有五套互不相容的读数（这是整个族的胜负手）")
print("=" * 78)
PRI = [
    (0.17, "§29.1 celltab 台账：Exact GatherMask+selv = 88 cycle / (2.00次*256lane)"),
    (0.34, "§12.24 v858/v859 双发 A/B（全仓唯一直接测：28.4/28.85 µs/遍 ⇒ 88 cycle@256lane）"),
    (0.56, "lead 方程 + order_wall.log（654/1216）；§0.7(c) 已警告「闭环≠单价对」"),
    (1.19, "§17.1 permute 类拟合价（2048 lane ≈ 2477 cycle）"),
]
for c, src in PRI:
    T, v = best(c)
    print("  c_cmp=%.2f → 最优 T=%3d（每半 %2d 格），pred %.0f cycle/查询 = %6.1f µs (%+.1f%%)"
          % (c, T, T // 2, v, us(v), 100 * (us(v) / BASE_US - 1)))
    print("        %s" % src)

print()
print("=" * 78)
print("4. 同基准表（父包自己的 0.56 口径 + 父包自己的算术单价）")
print("=" * 78)
print("  T(bin)  w(lane)   build   query   total    µs    vs 父包")
for T in (4, 8, 16, 26, 32, 48, 64, 96):
    b = build(T, P_CMP)
    q = query(T, P_CMP)
    v = b + q
    print("  %4d   %7.1f   %6.0f  %6.0f  %6.0f  %6.1f   %+6.1f%%" % (T, w_of(T), b, q, v, us(v), 100 * (us(v) / BASE_US - 1)))
T, v = best(P_CMP)
print("  最优 T=%d（每半 %d 格）⇒ %.0f cycle = %.1f µs (%+.1f%%)"
      % (T, T // 2, v, us(v), 100 * (us(v) / BASE_US - 1)))
for mult, tag in ((2, "两相建表（先数后写）"), (3, "fused：id 与 x0,x1 同遍压")):
    T, v = best(P_CMP, mult)
    print("  ×%d %s ⇒ T=%d，%.1f µs (%+.1f%%)" % (mult, tag, T, us(v), 100 * (us(v) / BASE_US - 1)))

print()
print("=" * 78)
print("5. 判定阈值：要过 460 µs / 判据 17%，c_cmp 必须多便宜")
print("=" * 78)
for gate in (460.0, 551.681 * 0.83):
    need = gate / BASE_US * BASE_CYC
    lo, hi = 0.01, 2.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        _, v = best(mid)
        if v > need:
            hi = mid
        else:
            lo = mid
    print("  过 %.1f µs（=%.0f cycle/查询）需 c_cmp ≤ %.3f cycle/lane" % (gate, need, lo))
print("  实测 0.34 / 台账 0.56 / 拟合 1.19 ⇒ 本机无法判定，但**唯一直接双发实验给 0.34**")
print("  ⇒ 按 0.34 押注：%.1f µs（过 %d 门）；按 0.56 押注：%.1f µs（负）"
      % (us(best(0.34)[1]), 460, us(best(0.56)[1])))
print("  ⇒ 判别量 = 建表段 µs（建表 lane 是父包压实的 1.9 倍，够读出 0.34 vs 0.56）")

print()
print("=" * 78)
print("6. UB 台账（能不能放下，决定是不是必须切两半）")
print("=" * 78)
nc_cap = 13056
arr = 3 * nc_cap * 4
build_peak = (1024 * 4 * 2) + (1024 * 4) + (3 * 1024 * 4) + (1024 // 8)
query_peak = (1024 * 4) * 2 + (16 * K * 4) * 2
print("  3 个数组 (Sid/Sx0/Sx1) x nc_cap %d x 4B      = %7.0f B = %.1f KB" % (nc_cap, arr, arr / 1024))
print("  建表段峰值（CH=1024: raw/ix/x0c,x1c,idc/mask） = %7.0f B = %.1f KB" % (build_peak, build_peak / 1024))
print("  查询段峰值（NBQ=1024 d2+sel, 16xK 行缓冲 x2） = %7.0f B = %.1f KB" % (query_peak, query_peak / 1024))
tot = arr + max(build_peak, query_peak)
print("  峰值合计（两段不共存）= %.1f KB / 188 KB，余量 %.1f KB" % (tot / 1024, (188 * 1024 - tot) / 1024))
print("  ⇒ n 门: 每半 ≤ nc_cap ⇒ n ≤ %d（超出走 fail-closed 旋转标记，不许静默跑错）" % (2 * nc_cap))
print("     判题 n 分箱 [16384,24576) ⇒ 覆盖 %d~%d = %.0f%% 区间" % (16384, min(2 * nc_cap, 24575), 100.0 * (min(2 * nc_cap, 24575) - 16384) / (24576 - 16384)))
