# -*- coding: utf-8 -*-
"""c3 算法级重设计的 cycle/µs 预算模型（纯算术，不碰 NPU、不碰判题）。

口径
  F  = 1.803 GHz（用户给定）⇒ 1 µs = 1803 cyc
  真机读数一律来自台账，不重测：
    ours(c3, v468) = 71.334 µs   (sid 6b01693485ad43bbe0ae3f42, 8/8 Pass, 均分 23.49)
    tbest(c3)      = 35.377 µs   (官方实时)
    entry floor    = 9.163 µs    (v471-earprobe 空核，判题机同一会话)
    SetValue       = 4.9 ns      (ENTRY_DECOMP ntab=1024 真机斜率)
    d2 五趟        = 410 cyc/2048 点·对 (F16_THROUGHPUT 微台，真机)
    d2+cmp+mask    = 24.4 µs     (c3v2 REPORT 逐行反解，与本文件 410 口径差 1.4×)
    UB 有效带宽    = 232 B/cyc   (两条独立推算同值)
    v467           = 命中路 row0 改 chunk 头 Muls 预铺，c3 73.751 vs 72.637 ⇒ +1.11 µs（8/8 Pass）
  c3 形状（普查 s=23 = 1+2+4+16 反解 + host qblk 注释双证）：
    D=2, fp16, K=64, 单批(!seg), n≈5800(重建值，未钉死), m=1210, 40 核
"""
import math

F_US = 1803.0          # cyc per µs
TBEST = 35.377         # µs
OURS = 71.334          # µs
M, K, CORES, NB = 1210, 64, 40, 2048
N = 5800               # 重建值：semcheck c3true 用 n=5800，非实测
P_TOT = 2585           # v438-pchunk 真机 P（查询×块 内层迭代数）
D2_C3V2_US = 24.4      # c3v2 反解的 "d2+CompareScalar+GatherMask"

pairs = P_TOT / CORES          # 每核内层迭代数 64.62
nq = M / CORES                 # 每核查询数 30.25
slots = M * K / CORES          # 每核输出槽数 1936
blocks = math.ceil(N / NB)     # 每核块循环次数（x 只搬 blocks 次，不是 pairs 次）
cyc = OURS * F_US

def us(c): return c / F_US
def score(t): return 100.0 / (1.0 + math.log(t / TBEST) / math.log(1.5))
def dmean(dt): return (score(dt) - score(OURS)) / 8.0

# ---------- 1. 现行预算（每核，cyc） ----------
entry = 9.163 * F_US                      # 实测
tab   = 1024 * 4.9e-3 * F_US              # 1024 次 int64 SetValue
d2    = 410 * pairs                       # 微台斜率
prol  = (blocks * 560 + 400)              # DataCopy+Cast+2Dup+2Gather+flush, 232B/cyc 计
cmpmask = 71 * pairs                      # CompareScalar 32 + GatherMask 39 ≈ 71 cyc/对
resid_hi = cyc - (entry + tab + d2 + cmpmask + prol)                  # d2 用微台 410 cyc/对
resid_lo = cyc - (entry + tab + prol + D2_C3V2_US * F_US)             # d2+cmp+mask 用 c3v2 口径
budget = [("入口/派发/tiling", entry, "实测 v471 空核"),
          ("造表 1024×SetValue", tab, "4.9 ns/项 实测斜率"),
          ("d2 五趟（410 cyc/对，微台）", d2, "F16_THROUGHPUT 实测"),
          ("CompareScalar+GatherMask", cmpmask, "232 B/cyc 计"),
          ("块前序+落盘 DMA", prol, "232 B/cyc 计"),
          ("**未解释残差**（命中环/屏障/标量往返）", resid_hi, "减法残差；v467 已否掉其中'逐槽标量吞吐'那一支")]

# ---------- 2. v467 的判决（已在真机上跑过，免费证据） ----------
v467_new, v464_new, v467_delta = 73.751, 72.637, 1.11
store_model_cyc = slots * 9.4             # 若 9.4 cyc/槽 成立，删掉这一半应省
store_refuted = store_model_cyc / F_US    # 预期应省（µs）
store_bound = v467_delta / store_refuted  # 实测/预期 ⇒ 真吞吐比 9.4 cyc/槽 便宜多少倍

# ---------- 3. C1″ 链式改写（只删屏障 + 台账，不减逐槽存储） ----------
c1_add = [("per-pair 台账追加 (int32 Muls, 64 道)", pairs * 40),
          ("一次表 128×int64 SetValue + 2×Duplicate", 128 * 9.4 + 70),
          ("chunk 头 hb 清零 Duplicate", 200)]
c1_add_cyc = sum(c for _, c in c1_add)
grid_min, grid_full = [], []
def c1s(g, pool_us, cost_cyc=0.0):
    """g = 残差里真能被删屏障/去标量往返拿到的比例；pool_us = 残差口径；cost_cyc = 新形态自身成本
       最小形（只降屏障）= 0 cyc；完整形（+台账/双缓冲）= c1_add_cyc"""
    net = g * pool_us * F_US - cost_cyc
    return OURS - us(net)
for p in (us(resid_lo), us(resid_hi)):
    grid_min.append((p, [c1s(g, p, 0.0) for g in (0.2, 0.3, 0.5)]))
    grid_full.append((p, [c1s(g, p, c1_add_cyc) for g in (0.2, 0.3, 0.5)]))

# ---------- 4. A2 造表广播 ----------
a2_save = us(1024 * 4.9e-3 * F_US - (69 + 2 * 1803))   # 省 1023 次建表 − 16KB DMA − 2×SyncAll(1µs)
A2 = OURS - a2_save

# ---------- 5. A3 子块早退 ----------
iter_sub, point_gain = nq * 8.6, 0.176
def a3_total(f):
    """f = 残差/对内固定那一半的占比；扩到 8.6× 迭代数"""
    return (d2 * (1 - point_gain)
            + (resid_hi) * (1 - f) * (1 - point_gain)
            + (resid_hi) * f * (iter_sub / pairs))
A3_rows = [(f, us(a3_total(f) - (d2 + resid_hi))) for f in (0.0, 0.3, 0.5)]

# ---------- 6. 下界 ----------
x_bytes = (NB * 2 * 2) + (NB * 2 * 2) + ((N - 2 * NB) * 2 * 2)   # 每核 x 读（fp16 AoS）
y_bytes = M * 4
out_bytes = 2 * M * K * 8
hbm_us = (x_bytes * CORES + y_bytes + out_bytes) / 650e9 * 1e6
isa_us = us(132238 * 6 / 64)
floor_us = 9.163 + us(d2) + us(nq * 150)
gate = max(t / 100 for t in range(3500, 9000) if dmean(t / 100) >= 0.5)

if __name__ == "__main__":
    print("== c3 语义常量 ==")
    print(f"  pairs/core={pairs:.2f}  nq/core={nq:.2f}  slots/core={slots:.0f}  blocks={blocks}")
    print(f"  ours={OURS} µs = {cyc:.0f} cyc   score={score(OURS):.3f}   tbest={TBEST}")
    print(f"  score(92.935)={score(92.935):.3f} ⇒ 拿 92.935 当分母虚高 {(score(OURS)-score(92.935))/8:.3f} 均分")
    print("\n== 1. 现行预算（每核）==")
    for nm, c, src in budget:
        print(f"  {nm:44s} {c:8.0f} cyc {us(c):6.2f} µs {100*c/cyc:5.1f}%  [{src}]")
    print(f"  {'合计':44s} {sum(c for _,c,_ in budget):8.0f} cyc {us(sum(c for _,c,_ in budget)):6.2f} µs")
    print(f"  ⇒ 未解释残差 区间 [{us(resid_lo):.1f}, {us(resid_hi):.1f}] µs"
          f"（下界用 c3v2 的 d2+cmp+mask={D2_C3V2_US} µs，上界用微台 410 cyc/对 + 71 cyc/对）")
    print("\n== 2. v467 已把'逐槽标量吞吐'这一支实测否掉 ==")
    print(f"  v467: 命中路 row0 改用 chunk 头 Muls 预铺（= 删掉 {slots:.0f} 次 u0.SetValue）")
    print(f"         c3 {v467_new} vs v464 同字节 {v464_new} ⇒ Δ {v467_delta:+.2f} µs（8/8 Pass）")
    print(f"  若 9.4 cyc/槽 成立，删这一半应省 {store_refuted:.1f} µs；实测 {v467_delta:+.2f}"
          f" ⇒ 真吞吐便宜 ≥ {store_refuted/max(v467_delta,0.01):.0f}×（即 ≤1 cyc/槽）")
    print(f"  ⇒ '命中落地 23.9 µs' 是减法残差，不是可摘的逐槽工作量；A1 的 ②③ 一并封死")
    print("\n== 3. A1″ 每对延迟落地 ==")
    print(f"  最小形（只降屏障，代码中性，+0 cyc）；完整形（+台账/双缓冲）新增 {c1_add_cyc:.0f} cyc = {us(c1_add_cyc):.2f} µs：")
    for nm, c in c1_add:
        print(f"    + {nm:44s} {c:6.0f} cyc")
    for tag, grid in (("最小形", grid_min), ("完整形", grid_full)):
        for p, ts in grid:
            row = "  ".join(f"g={g:.1f}: {t:5.1f}µs/{dmean(t):+.2f}{'✅' if dmean(t)>=0.5 else '❌'}"
                            for g, t in zip((0.2, 0.3, 0.5), ts))
            print(f"  {tag} 残差{p:5.1f}µs ⇒ {row}")
    need0 = (OURS - gate) * F_US
    print(f"  过门线需 c3 <= {gate:.2f} µs（省 {OURS-gate:.2f} µs）⇒ 最小形要 g ≥ "
          f"{need0/resid_hi:.2f}~{need0/resid_lo:.2f}；完整形要 g ≥ "
          f"{(need0+c1_add_cyc)/resid_hi:.2f}~{(need0+c1_add_cyc)/resid_lo:.2f}")
    print("\n== 4. A2 造表广播 / A3 子块早退 ==")
    print(f"  A2: 省 {a2_save:.2f} µs ⇒ c3 {A2:.1f} µs, 均分 {dmean(A2):+.2f}   (需 workspace≠0 + SyncAll)")
    for f, dlt in A3_rows:
        print(f"    A3 f={f:.1f}: 净 {dlt:+.2f} µs -> c3 {OURS+dlt:.1f} µs, 均分 {dmean(OURS+dlt):+.2f}")
    print(f"  A3 结论：符号由 f 决定，仅 f≈0 时翻正；且 v392→v470 的真机读数是 −1.66 均分 ⇒ 不发")
    print("\n== 5. 工作量下界 ==")
    print(f"  x 读/核 {x_bytes} B ×40 = {x_bytes*CORES/1e6:.2f} MB; y {y_bytes} B; 写 {out_bytes/1e6:.3f} MB")
    print(f"  HBM 单程 {hbm_us:.2f} µs @650 GB/s; 距离计算 132238 点/核 = 5.29e6 总")
    print(f"  ISA 发射下界 {isa_us:.2f} µs (6 条/64 道, 1 条/cyc); UB 五趟界 {us(d2):.2f} µs (实测已贴)")
    print(f"  ⇒ 可执行下界 ≈ {floor_us:.1f} µs (入口 9.16 + d2 {us(d2):.1f} + 落地 {us(nq*150):.1f})")
    print(f"  tbest {TBEST} = {(TBEST-9.163)/us(d2+nq*150):.2f}× (d2+落地) ⇒ 榜首贴地板；我们 {OURS} = {OURS/floor_us:.2f}×")
