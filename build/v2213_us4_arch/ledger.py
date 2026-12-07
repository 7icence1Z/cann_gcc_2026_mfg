# -*- coding: utf-8 -*-
"""v2213-us4-arch / ledger.py  ---  c1/c7 (m=75, D=3, n in (384,448]) 的三轴 cycle 账本.

只读常量全部带出处；输出是 Markdown 片段，供 REPORT.md 直接引用。
不写 ops/，不碰任何既有文件。纯 stdlib。
"""
import io, math, os

CYC_NS   = 0.5544          # 1 cycle = 0.5544 ns  [FACTS, 判题机标定]
def us(c):  return c * CYC_NS / 1000.0
def cyc(u): return u * 1000.0 / CYC_NS

# ---------------- 判题机真值锚点 ----------------
T0 = [(1, 3.547, "v579-bd1probe 空核"),
      (20, 5.090, "v623-entryfloor 空核(c1 单格)"),
      (40, 12.357, "同族 6b08453f...")]
T0_BEST, T_BEST_C1, T_BEST_C7 = 3.547, 5.130, 5.197   # tbest 同一窗口
C1_NOW, C7_NOW = 6.890, 7.057                          # v2202-c5-cidfold
M = 75
PREP_D3 = 1.020            # 薄路径 prep [MODEL: us4_5us/DESIGN §2.2, design_us4_notab_prep §1]
PREP_GATHER = 0.888        # 其中 3xGather 解交错
GATHER_CPL  = 1.19         # Gather cycle/lane  [v1460 作者实测 1600c/448lane]
FLAT_COMP   = 88           # 压实 GatherMask 每查询每块（若按"每lane"律则 = 1.19*448=533）
BODY_NQ4    = 0.780        # = 6.890 - 5.090 - 1.020
SCALAR_UB   = 7.4          # UB 标量读 [OPLAW §2]
T0_SLOPE    = (T0[1][1] - T0[0][1]) / 19.0   # 0.0812 us/block（已被 B=16/12/8 实测推翻，仅作对照）

def score(t, tb):          # AGENTS §0.7(b) 四步
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

def al_of(n):   return ((n + 63) // 64) * 64
def as_of(n):   return ((al_of(n) + 255) // 256) * 256

# ---------------- 轴 A：points-in-lanes（现行） ----------------
# ops = 3*nq (逐查询 Adds) + 6 (批量 x/y/z 的 Mul,Mul,Add,Mul,Add + CompareScalar) + 3*nq (Dup/GatherMask/Adds)
def axisA(n, nq):
    al, asx = al_of(n), as_of(n)
    ops   = 6 * nq + 6
    lanes = 3 * nq * al + 6 * (nq * asx) + nq * (32 + al + 32)
    return dict(al=al, as_=asx, ops=ops, lanes=lanes,
                beats=lanes / 64.0, batches=nq)   # Tb = min(4, NBB/as) = 4 >= nq(c1)

F = (cyc(BODY_NQ4) - axisA(448, 4)['beats']) / axisA(448, 4)['ops']   # 每 op 固定价（含依赖停顿/屏障）

def prep_cyc(n):                       # Gather 随 lane 线性，表+DMA 视为常数
    return 3 * GATHER_CPL * al_of(n) + cyc(PREP_D3 - PREP_GATHER)

def t_axisA(n, B, F_=None):
    F_ = F if F_ is None else F_
    nq = -(-M // B)
    a  = axisA(n, nq)
    body = a['ops'] * F_ + a['beats']
    return nq, us(prep_cyc(n) + body), us(body)

# ---------------- 轴 B：queries-in-lanes ----------------
def axisB(n, Tc=64):
    """T<=64 条查询铺进 lane，外层走 n 个点。每点 3 次标量广播 + 9 次满宽 op。"""
    pts_beats = 9 * n                       # 9 op/点，每 op 1 beat（T<=64）
    scal      = 3 * n * SCALAR_UB           # 3 次 UB 标量读（不含发射价）
    ops       = 3 * n                       # 3 次 Duplicate
    core1     = pts_beats                                   # 纯 lane 下界
    core2     = pts_beats + scal                            # + 标量读
    core3     = core2 + ops * F                             # + 发射/依赖价
    cores     = -(-M // Tc)                 # = 2
    return dict(cores=cores, beats=pts_beats, scal=scal, ops=ops,
                core1=core1, core2=core2, core3=core3)

# ---------------- 轴 C：8x8 / 16x16 分块 ----------------
def axisC(n, nq, tile):
    """lane 总量与轴 A 完全相同（= nq*n*9）；额外付每 tile 的转置/广播。"""
    total_lanes = nq * n * 9
    tiles = (-(-n // (tile // 8))) * (nq * 8 // 8) if False else nq * (-(-n // tile))
    return dict(lanes=total_lanes, beats=total_lanes / 64.0, tiles=tiles)

out = []
P = out.append
P("# v2213-us4-arch 账本（由 build/v2213_us4_arch/ledger.py 生成，勿手改）\n")
P("`1 cycle = 0.5544 ns`；`F = %.2f cycle/op`（由 `body(nq=4,n=448)=0.780 us` 反解，**单一读数拟合，不给外推权**）\n" % F)
P("`al(448)=%d`、`as(448)=%d`\n" % (al_of(448), as_of(448)))

# ---- T1: 预算分解 ----
P("\n## T1 c1 预算分解（v2202，判题机 6.890 us）\n")
P("| 段 | us | 占 6.890 | 依据 |")
P("|---|---|---|---|")
for name, v, src in [("t0(20) 入口地板", 5.090, "[REAL] v623-entryfloor"),
                     ("prep：3xGather 解交错", PREP_GATHER, "[MODEL] 1.19 c/lane x 448 x 3"),
                     ("prep：造表 + 点/y DMA", PREP_D3 - PREP_GATHER, "[MODEL] 6 轮倍长 Adds + 5376 B"),
                     ("body：4 查询 x 30 op/batch", BODY_NQ4, "[MODEL] 残差 = 6.890-5.090-1.020")]:
    P("| %s | **%.3f** | %.1f%% | %s |" % (name, v, 100 * v / C1_NOW, src))
P("| 合计 | %.3f | 100%% | 自洽 |" % (5.090 + PREP_D3 + BODY_NQ4))
P("\n⇒ 要到 5.8 需要 `prep+body ≤ %.3f`（现值 %.3f，**要砍 %.1f%%**）；到 5.5 需要 ≤ %.3f。"
  % (5.8 - 5.090, PREP_D3 + BODY_NQ4, 100 * (1 - (5.8 - 5.090) / (PREP_D3 + BODY_NQ4)), 5.5 - 5.090))

# ---- T2: 轴 A 随 n ----
P("\n## T2 轴 A（points-in-lanes）随 n 的账，B=20 / nq=4\n")
P("| n | al | ops | lanes/batch | beats | prep us | body us | t us |")
P("|---|---|---|---|---|---|---|---|")
for n in [75, 128, 192, 256, 320, 384, 448, 512, 1024, 1536, 2048]:
    if n < M:
        continue
    nq, tt, bb = t_axisA(n, 20)
    a = axisA(n, nq)
    P("| %d | %d | %d | %d | %.0f | %.3f | %.3f | **%.2f** |"
      % (n, a['al'], a['ops'], a['lanes'], a['beats'], us(prep_cyc(n)), bb, 5.090 + tt))
P("\n⚠️ `n=448` 行 `t=6.89` 与判题机 `6.890` 是**定义自洽**（body 由该式反解），不是独立验证；"
  "`F` 是单点拟合、DMA 未建模 ⇒ **只读斜率，不读绝对值的第三位**。")
P("⇒ **分析区间的最低点就在 `n=75`（`t=%.2f`）**，仍然 > 5.8 ⇒ 「换个 `n` 就行」这条路对 c1 不成立（它的 `n` 已被 `al=448` 钉在 `(384,448]`）。"
  % (5.090 + t_axisA(75, 20)[1]))

# ---- T3: 轴 B ----
P("\n## T3 轴 B（queries-in-lanes）对轴 A（n=448）\n")
b = axisB(448)
T0_2 = 3.547 + T0_SLOPE
P("| 量 | cycle/核 | us/核 | 总时间 = `t0(2)+prep+下界` |")
P("|---|---|---|---|")
for tag, key in [("① 纯 lane（9 beat/点 x 448 点）", 'core1'),
                 ("② + 3x448 次 UB 标量读（7.4 c，不含发射价）", 'core2'),
                 ("③ + 3x448 次 Duplicate 发射价（F）", 'core3')]:
    P("| %s | %.0f | %.2f | **%.2f us** |" % (tag, b[key], us(b[key]), T0_2 + PREP_D3 + us(b[key])))
P("\n- 并行度上限 = `ceil(m/64)` = **%d 核**（75 条查询铺 64 lane 只能喂满 1 核 + 1 个残核）⇒ 20 核里的 18 核必须空转。" % b['cores'])
P("- 盈亏平衡（对 6.890 不败）：纯 lane 口径 `9n < 1407` ⇒ `n < %d`；含标量广播 ⇒ `n < %d`。"
  "c1 的 `n ∈ (384,448]` ⇒ **分别超界 %.0f 倍 / %.0f 倍**。"
  % (1407 // 9, int(1407 / (9 + 3 * SCALAR_UB)), 448 / (1407 // 9), 448 / (1407 / (9 + 3 * SCALAR_UB))))
P("- ⇒ **连「零开销广播」的理想下界（①）都只与现行打平（6.88 vs 6.89）**，任何真实的标量广播都会把它推成 10 us 以上。"
  "这就是 `v1862-us4-qpack` 判题零收益（c1 8.745 vs 8.320）的机制解释。")

# ---- T4: 轴 C ----
P("\n## T4 轴 C（8x8 / 16x16 分块）与 lane 恒等式\n")
P("| tile | 每核 lane（nq=4,n=448） | beats | tile 数/核 | 结论 |")
P("|---|---|---|---|---|")
a4 = axisA(448, 4)
for tile in (8, 16):
    c = axisC(448, 4, tile)
    P("| %dx%d | %d | %.0f | %d | lane 总量与轴 A 同阶，**额外多付 %d 次转置/广播**，且压实退化成二维 ⇒ 严格更差 |"
      % (tile, tile, c['lanes'], c['beats'], c['tiles'], c['tiles']))
P("\n- lane 恒等式：`m·n·9 = %d lane-op = %d beat`（全机不变），20 核均摊 ⇒ **%.0f beat/核 = %.0f ns**；"
  "实测 body = %.0f ns ⇒ **%.0f%% 是固定/串行开销**。"
  % (M * 448 * 9, M * 448 * 9 // 64, M * 448 * 9 / 64 / 20,
     us(M * 448 * 9 / 64 / 20) * 1000, BODY_NQ4 * 1000,
     100 * (1 - (M * 448 * 9 / 64 / 20 * CYC_NS / 1000) / BODY_NQ4)))
P("- ⇒ 三种铺法**不能减少一个 lane**，只能改固定开销；而固定开销的上限（body 的 %.0f%%）= %.0f ns，"
  "**小于 `5.8` 所需的 %.0f ns 缺口** ⇒ 铺法重排整族不可能达标。"
  % (100 * (1 - (M * 448 * 9 / 64 / 20 * CYC_NS / 1000) / BODY_NQ4),
     BODY_NQ4 * 1000 * (1 - (M * 448 * 9 / 64 / 20 * CYC_NS / 1000) / BODY_NQ4),
     (C1_NOW - 5.8) * 1000))
P("- UB 容量界：`T_max = min(4, 4096 // al)`（`AGENTS §0.7(a)`）⇒ `al=448` ⇒ **`T=4` 已是上限**，"
  "「更大的批」在 c1 上没有空间。")

# ---- T5: B 扫描 ----
P("\n## T5 B 扫描：模型值 vs 判题机实测\n")
P("| B | nq | t0 模型(0.0812/块) | t 模型 | 判题机实测 | 实测-模型 |")
P("|---|---|---|---|---|---|")
REAL = {20: 6.890, 19: 6.890, 16: 11.197, 12: 9.583, 10: 10.660, 8: 12.547, 4: None, 1: None}
for B in [1, 2, 4, 8, 10, 12, 14, 15, 16, 19, 20]:
    nq = -(-M // B)
    t0m = 3.547 + T0_SLOPE * (B - 1)
    tm = t0m + PREP_D3 + nq * (BODY_NQ4 / 4.0)
    r = REAL.get(B)
    P("| %d | %d | %.2f | **%.2f** | %s | %s |"
      % (B, nq, t0m, tm, ("%.3f" % r) if r else "—",
         ("%+.2f" % (r - tm)) if r else "—"))
P("\n⇒ 模型的极小点在 B=13~14（%.2f us），而**同区间的三个实测点全在模型之上 2.5~5.5 us** ⇒ `t0(B)` 线性插值在 B<19 已被证伪，B 轴无可用的下降方向。"
  % min(3.547 + T0_SLOPE * (B - 1) + PREP_D3 + (-(-M // B)) * (BODY_NQ4 / 4.0) for B in range(1, 21)))

# ---- T6: 地板定理 ----
P("\n## T6 地板定理（三档，全部只依赖判题机读数）\n")
floor1 = 5.090 + PREP_GATHER
floor2 = 5.090 + PREP_D3
floor3 = 5.090 + PREP_D3 + us(M * 448 * 9 / 64 / 20)
P("| 档 | 算式 | us | 能不能到 5.8 |")
P("|---|---|---|---|")
P("| F1 空 body + 空表（只留解交错） | `t0(20) + 0.888` | **%.3f** | ❌ 差 %+.3f |" % (floor1, 5.8 - floor1))
P("| F2 空 body（v2207 口径） | `t0(20) + prep` | **%.3f** | ❌ 差 %+.3f |" % (floor2, 5.8 - floor2))
P("| F3 只留纯 lane 工作 | `F2 + %.0f beat` | **%.3f** | ❌ 差 %+.3f |" % (M * 448 * 9 / 64 / 20, floor3, 5.8 - floor3))
P("\n⇒ **任何 20 块方案都 ≥ %.2f us**；`5.8` 需要 `t0 ≤ %.2f`，`5.5` 需要 `t0 ≤ %.2f`。"
  % (floor1, 5.8 - PREP_GATHER, 5.5 - PREP_GATHER))

# ---- T7: 分数换算 ----
P("\n## T7 µs → 分（AGENTS §0.7(b) 四步，c1 / c7 各一列）\n")
P("| c1 us | c1 分 | Δ均分(单格/8) | c7 us | c7 分 | Δ均分 |")
P("|---|---|---|---|---|---|")
for t in [6.890, 6.500, 6.240, 6.110, 5.800, 5.500, 5.130]:
    t7 = t + (C7_NOW - C1_NOW)
    P("| %.3f | %.2f | %+.2f/8=%+.2f | %.3f | %.2f | %+.2f |"
      % (t, score(t, T_BEST_C1), score(t, T_BEST_C1) - score(C1_NOW, T_BEST_C1),
         (score(t, T_BEST_C1) - score(C1_NOW, T_BEST_C1)) / 8.0,
         t7, score(t7, T_BEST_C7), (score(t7, T_BEST_C7) - score(C7_NOW, T_BEST_C7)) / 8.0))
P("\n（c1 与 c7 同时移动才算兑现 ⇒ 上表两列相加是双格的均分增益上限）")

os.makedirs(os.path.dirname(os.path.abspath(__file__)), exist_ok=True)
txt = "\n".join(out) + "\n"
with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "TABLES.md"),
             "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)
print(txt)
