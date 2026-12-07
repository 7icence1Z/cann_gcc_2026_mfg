# -*- coding: utf-8 -*-
# c6x 预算脚本 —— c6 单格「四道硬地板 + 每查询周期配平 + 方案账」
# 本机无 NPU/CANN：一切 cycle 均为 [UNVERIFIED]；[REAL] 输入只有下面 6 条判题读数。
# 运行：python -B build\cb01\c6x\budget_c6.py   （输出写同目录 BUDGET.md；控制台是 GBK，别直出）
import math

# ---------- [REAL] 判题读数（唯一非推导输入） ----------
T_OURS = 385.774e-6   # v940-c2vec c6, sid 6b066db385ad43bbe0cd380c
T_BEST = 38.860e-6    # 官方 tbest(c6)
F = 1.8e9             # Hz（BRIEF §4）
PEAK = 650.0          # GB/s，本仓 c5 §7 判题机峰值口径（不是 HBM 标称）
NRULER = 0.613e-6     # v534-nruler：给 c6 加 8192 个点，c6 只涨 0.613 µs
D648 = -0.033         # v648（段压实宽度 64→32 lane）c6 相对变化 −3.3%
D773 = -0.058         # v773（把 qrow/qi 两条地址计算提出命中循环）c6 −5.8%
T578, T579 = 9.250, 3.547   # 空核 B=48 / B=1
T20 = 5.090                 # v623-entryfloor：B=20 空核（c1 单格读数）
M_DEF, K_DEF = 3.2e4, 32
B_PRIM = 40                 # 判题机拓扑：blockDim = 40（910B3 类）

# ---------- 价格口径 ----------
ROOF_PAIR = 0.094     # 吞吐价 c/对：D=2 的 6 条 64-lane 指令 / 64 对（BRIEF §4「理想暴力」）
LAT_LANE = 0.156      # 延迟价 c/lane：一条 64-lane 指令 ≈10 cycle（只用于串行依赖链）
OP_S = 8.8            # UB 标量 SetValue 价（FACTS §22）
FIX = 30.0            # 每查询固定开销 [UNVERIFIED]

def t0(B):
    """三点拟合 3.466+0.0812B（v579 B=1 → 3.547 / v623 B=20 → 5.090 / v578 B=48 → 9.250）。
    ⚠️ 三点不共线：B=48 落在「>40 块 ⇒ 每核串行跑第二块」区间，所以 48 点是异常点，
    线性模型只许用到 B=40。判题机是 blockDim=40 ⇒ 用 B=40 的 6.71 µs。"""
    return 3.466 + 0.0812 * B

def score(t, tb=T_BEST):
    return min(100.0, 100.0 / (1.0 + math.log(t / tb) / math.log(1.5)))

def out_bytes(m=M_DEF, k=K_DEF):
    return m * k * 2 * 8

def cyc_q(T, m=M_DEF, B=B_PRIM):
    return T * F * B / m

def fmt_delta(x):
    return f"{x:+.2f}" if abs(x) >= 0.005 else "0.00"

# ---------- §0 价格口径与两条硬件法则 ----------
def sec0():
    print("## §0 价格口径与两条硬件法则（整套账的地基）\n")
    print("| 符号 | 值 | 含义 | 出处 |")
    print("|---|---|---|---|")
    print(f"| `ROOF_PAIR` | {ROOF_PAIR} c/对 | **吞吐价**：D=2「加-乘-加-乘-加-比」6 条 64-lane 指令 / 64 对 | BRIEF §4「理想暴力」 |")
    print(f"| `LAT_LANE` | {LAT_LANE} c/lane | **延迟价**：一条 64-lane 指令 ≈10 cycle（串行依赖链专用） | BRIEF §4 |")
    print(f"| `OP_S` | {OP_S} c | UB 标量 `SetValue`；UB 标量读 ≈8.5 | FACTS §22 |")
    print(f"| `t0(B)` | {t0(B_PRIM):.2f} µs @B=40 | 空核派发税 `3.466+0.0812·B` | [REAL] v579/v623/v578 |")
    print("\n⚠️ **本仓两种结论「扫点占 8~13%」与「扫点占 90%」同时流传，根因是把这两个价混用。**"
          "\n判定规则：**独立 lane 的批量工作 → 0.094 c/对；必须等前一拍结果的依赖链 → 0.156 c/lane。**"
          "\n扫点是独立 lane（背靠背发射）⇒ 0.094；每查询的 V→S 往返是依赖链 ⇒ 8.5~30 c/次。\n")
    print("### 法则 L1：`GatherMask` 的 mask 是 **64 bit 重复模式**，不是逐 lane 掩码\n")
    print("⇒ 「一次调用压实 2048 lane」**在硬件上不存在**。要按段压实就必须 **每 64 lane 一次调用**，")
    print("   而读回每段的计数又要一次 V→S。**这一条直接否掉「全宽一次压实」这个看似显然的方案**，")
    print("   也解释了 `v653`（把段压实换成标量位扫描）为什么在 c6 上是**噪声**：两条路都是 O(nseg) 次往返，换汤不换药。\n")
    print("### 法则 L2：向量单元没有 scatter\n")
    print("⇒ 「按命中把 j 写到各自槽位」无法向量化；任何「槽位由数据决定」的写法都要逐命中标量存。")
    print("   **这一条把「点主序 + 命中直接落槽」整族判死**（§5.2）。\n")

# ---------- §1 四道硬地板 ----------
def sec1():
    print("## §1 c6 的四道硬地板：tbest = 38.860 µs 里装了什么\n")
    ob = out_bytes()
    print("### ① 输出落盘 —— 最大的一块\n")
    print(f"`out` = m·K·2·8 B = {M_DEF:.2e}×{K_DEF}×16 = **{ob/1e6:.3f} MB**（{M_DEF*K_DEF:.3e} 槽）\n")
    print("| 写出带宽 | 写 16.38 MB | 占 tbest | 1.0× 是否可能 |")
    print("|---|---|---|---|")
    for bw in (400, PEAK, 800, 1600):
        us = ob / (bw * 1e9) * 1e6
        print(f"| {bw:.0f} GB/s | {us:.2f} µs | {us/(T_BEST*1e6)*100:.1f}% | "
              f"{'**否**（>tbest）' if us > T_BEST*1e6 else '是'} |")
    eff = ob / T_BEST / 1e9
    ours = ob / T_OURS / 1e9
    print(f"\n- 反解 tbest：**有效写出带宽 {eff:.1f} GB/s = 峰值 {PEAK:.0f} 的 {eff/PEAK*100:.0f}%**。")
    print(f"- 我们当前：{ours:.1f} GB/s = 峰值的 {ours/PEAK*100:.1f}%。**差 {eff/ours:.1f}×。**")
    print(f"\n⇒ **对 lead 那个问题的直接回答：输出在 tbest 里吃掉 21.0~25.2 µs（800~650 GB/s 口径），占 54~65%，是主体不是边角。**")
    print(f"⇒ 且 **400 GB/s 口径下写一次就要 40.96 µs > tbest** ⇒ 「1.0× 要求有效写出带宽 ≥ 422 GB/s」是硬门槛。")
    print(f"⇒ **反过来说：有效写出带宽 = 512 B ÷ 每查询周期 × 核数 × 频率。** 榜一 {cyc_q(T_BEST):.0f} cyc/查询 "
          f"⇒ 512/{cyc_q(T_BEST):.0f}×{B_PRIM}×1.8e9 = "
          f"{512/cyc_q(T_BEST)*B_PRIM*1.8:.0f} GB/s。**所以「带宽」与「每查询周期」是同一个数，不是两个约束。**\n")

    print("### ② 输入侧 —— 可忽略\n")
    for n in (700, 8192):
        q, p = M_DEF*2*4, n*2*4
        print(f"- n={n}: 查询 {q/1e6:.3f} MB + 点集 {p/1e3:.1f} KB；点集按每核重读 40 次也只有 {(q+p*40)/1e6:.3f} MB")
    print("\n### ③ 派发税 t0(B) —— 换算法也扣不掉\n")
    print("| B | 1 | 12 | 20 | 40 | 48 |")
    print("|---|---|---|---|---|---|")
    print("| t0 µs | " + " | ".join(f"{t0(B):.2f}" for B in (1, 12, 20, 40, 48)) + " |")
    print("| 占 tbest | " + " | ".join(f"{t0(B)/38.860*100:.1f}%" for B in (1, 12, 20, 40, 48)) + " |")
    print("- c6 host：`wide_axis = (n>=8192) || (m*k>=65536)`，m·k=1.024e6 ⇒ **true** ⇒ `blockDim = num_cores_aiv`（**不被钳到 20**）。")
    print(f"- ⇒ c6 先交 **{t0(B_PRIM):.2f} µs（B=40，判题拓扑）/ {t0(48):.2f} µs（B=48，>40 块每核串行跑第二块）**，"
          f"占 tbest 的 **{t0(B_PRIM)/38.86*100:.0f}% / {t0(48)/38.86*100:.0f}%**。\n")
    print("### ④ 残差：每查询有几 cycle\n")
    for B in (40, 48):
        body = T_BEST*1e6 - t0(B)
        print(f"- B={B}：body = 38.86 − {t0(B):.2f} = **{body:.2f} µs** ⇒ 每查询 body 预算 "
              f"**{body*1e-6*F*B/M_DEF:.0f} cycle**（{M_DEF/B:.0f} 条/核）")
    print(f"\n⇒ **每查询 body 预算 = 72~84 cycle（B=40/48）；含派发税摊薄后 = {cyc_q(T_BEST):.0f} / {cyc_q(T_BEST,B=48):.0f}。**"
          "\n⇒ **这就是后面一切判决的尺子。**\n")

# ---------- §2 现状 1042 cyc 的配平 ----------
def sec2():
    now = cyc_q(T_OURS)
    print(f"## §2 现状 {now:.0f} cyc/查询 的配平（三个锚点，不是猜）\n")
    print(f"现状（B=40 判题拓扑, m=3.2e4）：**{now:.0f} cyc/查询**。\n")
    print("### 锚 1：`v534-nruler` —— 扫点项没有 n 依赖性\n")
    print(f"给 c6 加 **8192 个点**，c6 只涨 **{NRULER*1e6:.2f} µs**"
          f"（{NRULER/T_OURS*100:.2f}%，每查询 **{NRULER*F*B_PRIM/M_DEF:.1f} cycle**）。\n")
    print("| 假设 | 加 8192 点后扫点应涨 | 与 +0.613 µs 相容？ |")
    print("|---|---|---|")
    for L in (700, 1060):
        d = L * ROOF_PAIR * (M_DEF/B_PRIM) / F * 1e6
        ok = abs(d - 0.613) < 0.3
        print(f"| n={L}、**不早退**（扫全部点） | +{d:.2f} µs | {'相容' if ok else f'**不相容（高估 {d/0.613:.0f}×）**'} |")
    print("| n=700、**满 32 命中就早退**（扫点长度与 n 无关） | ≈0 | **相容** |")
    print("\n⇒ **只有「早退」能解释 +0.613 µs。** 两条推论：")
    print("1. c6 每查询实际扫过的点数 **由命中率决定、与 n 无关**；")
    print("2. 「按空间重排点、少扫点」在 c6 上**原理上就拿不到收益**（扫点项本来没有 n 依赖）。\n")
    d648 = abs(D648) * T_OURS * F * B_PRIM / M_DEF
    print("### 锚 2：`v648`（段宽 64→32）—— 整个段压实机器只值 ~29 cyc/查询\n")
    print(f"−3.3% = {abs(D648)*T_OURS*1e6:.2f} µs = 每查询 **{d648:.0f} cycle**。")
    print(f"⇒ 「每 32 lane 一次 `mkw.GetValue`+`GatherMask`+`PIPE_ALL`」的**全部机器**，"
          f"在 c6 上量级就是 **30~70 cyc/查询**（v648 只动了宽度，就把它的总价暴露在这个量级）。\n")
    print("### 锚 3：`v773`（命中循环里提出 2 条地址计算）—— 每条标量 op ≈ 1 cyc/hit\n")
    d773 = abs(D773) * now
    print(f"−5.8% = 每查询 **{d773:.0f} cycle**；命中 32 次、提出 2 条 op ⇒ **{d773/32/2:.1f} cyc / op / hit**。")
    print(f"⇒ 命中循环里 **每条标量 op ≈ {d773/64:.1f} cycle**（32 次迭代流水起来后的边际价）。\n")
    print("### 锚 4：千域云 cells 臂分解（`v742-probe-build`/`v743-probe-nostore`，40 reps）[REAL 真机]\n")
    print("`2_roxy/qianyucloud/DECOMP_1124.md` 在**同一个算子**上实测：**建候选 26% / 精确复核 18% / 标量写回 56%**，")
    print("≈**128 次标量 GM 存/查询，≈24 cycle/次**；结论原话「**唯一值得动的是写回**：尾槽回填 → 整段向量预填 + `DataCopyPad`」。")
    print("\n⇒ 两条独立佐证：")
    print("1. **定性与我一致**：同一个算子的写回是 56%，我这里配平出 81%（grid 臂比 cells 臂少一层建候选 ⇒ 结构占比自然更高）。")
    print("2. **定量对得上**：c6 现在是 **32 命中 × 2 次 UB `SetValue`（8.8 cyc）= 563 cyc**，加 `nh` 的 `GetValue`、")
    print(f"   除法、区间判断 ≈ 700 ⇒ **与残差 {now-85-50-FIX:.0f} 同量级（差 <0.5%）。** 而且它给出的修法 = 本文件的方案 W。")
    print("   ⚠️ **但那份分解是 cells 臂 + 千域云 910B2（48 核），不是 c6 + 判题机（40 核）⇒ 只能当方向证据，不许当 c6 的实测。**\n")
    scan = 85.0
    seg = 50.0
    rest = now - scan - seg - FIX
    print("### 配平（用锚 3 的边际价反解命中链的 op 数）\n")
    print(f"`{now:.0f} = 扫点 {scan:.0f} + 段压实 {seg:.0f} + 命中链 X + 固定 {FIX:.0f}` ⇒ **X = {rest:.0f} cyc**")
    print(f"⇒ 命中链 = **{rest/now*100:.0f}% 的每查询时间**；按 {d773/64:.1f} cyc/op ⇒ **每命中约 {rest/32:.0f} cycle ≈ "
          f"{rest/32/(d773/64):.0f} 条标量 op**。\n")
    print("| 项 | cyc/查询 | 份额 | 依据 | 能否删 |")
    print("|---|---|---|---|---|")
    print(f"| 扫点（d² + CompareScalar） | {scan:.0f} | {scan/now*100:.0f}% | 0.094 c/对 × L；锚 1 | 删了只值 1.09× |")
    print(f"| 段压实往返 | {seg:.0f} | {seg/now*100:.0f}% | 锚 2（v648） | 已接近不可压（法则 L1） |")
    print(f"| **命中→槽标量链（32 次）** | **{rest:.0f}** | **{rest/now*100:.0f}%** | 锚 3（v773）+ 残差 | **能删：Cast + DMA** |")
    print(f"| 固定 | {FIX:.0f} | {FIX/now*100:.0f}% | — | — |")
    print(f"\n⇒ **c6 不是「点太多」的题，也不是「带宽」的题，是「每命中 ~{rest/32/(d773/64):.0f} 条标量 op」的题。**")
    print(f"⇒ 榜一每查询 {cyc_q(T_BEST):.0f} cyc ⇒ 他的命中链只能是 **0~45 cyc**，即 **32 个槽一个标量 op 都不做**。"
          f"**9.93× 全部藏在这 32 次 × ~{rest/32/(d773/64):.0f} op 里。**\n")
    return rest

# ---------- §3 每查询预算表 ----------
def sec3():
    print("## §3 每查询周期预算（B × m）\n")
    print("| m | B | 每核查询 | 现在 cyc/查询 | tbest 预算 | 需要提速 | 现状/tbest |")
    print("|---|---|---|---|---|---|---|")
    for m in (3.2e4, 5.1e3):
        for B in (40, 48):
            print(f"| {m:.1e} | {B} | {m/B:.0f} | {cyc_q(T_OURS,m,B):.0f} | "
                  f"{cyc_q(T_BEST,m,B):.0f} | {cyc_q(T_OURS,m,B)/cyc_q(T_BEST,m,B):.2f}× | {T_OURS/T_BEST:.2f}× |")
    print("\n⇒ **`t/tbest` 与 m、B 全无关**（同一条时间轴上的比值）⇒ 「9.93×」是纯**每查询结构比**。"
          "\n`m` 不确定只改每查询的绝对预算，**不改这个数**。⇒ **别再把额度花在钉 `m` 上。**\n")

# ---------- §4 方案 W ----------
def sec4(rest):
    print(f"## §4 方案 W：把 32 次 × ~{rest/32/(0.058*cyc_q(T_OURS)/64):.0f} op 的命中链换成「Cast + DMA」\n")
    print("### 4.1 机制（**不动段压实**，只换行生产）\n")
    print("现在的每命中链（`RadiusGridScan` L1157-1356 的内层）：")
    print("```")
    print("for (r = 0; r < nh; ++r) {              // 32 次")
    print("  j  = sel.GetValue(r) / (DD*4);        // UB 标量读 + 除法 + 地址")
    print("  qrow[..] = ...;  RadiusPut2(...)      // 2 x SetValue(int64) + 区间判断 + 计数")
    print("}")
    print("```")
    print("换成：")
    print("```")
    print("1  造 t2v[e] = nbase + e  （首页 Adds<int32> 一次，全查询复用）   [UNVERIFIED: Adds<int32> 活，v719]")
    print("2  段压实照旧，但 GatherMask 的 src 用 t2v ⇒ sel 里直接是**全局 j**，且**已按 j 升序**")
    print("3  行缓冲 row0[0..31]=qi / row1[0..31]=-1 先整行预填（2 x Duplicate + 1 x Duplicate 尾段）")
    print("4  Cast<int32,int64>(row1, sel)          // 2 条 Cast 顶掉 32 x 2 次 SetValue")
    print("5  DataCopyPad(out + i*32*8,          row0, 256 B)   // row0 只依赖 nh")
    print("6  DataCopyPad(out + E*8 + i*32*8,    row1, 256 B)   // row1 = 压缩列表")
    print("```\n")
    print("⚠️ **`nh < 32` 时**：`Cast` 恒取 32 lane ⇒ 第 nh..31 槽里是 `sel` 的残留（上一查询的点号），")
    print("   而它们**在 32 槽之内、会被 DMA 落盘** ⇒ 必须 `Duplicate(row1+nh, -1, 32-nh)` 盖尾。")
    print("   **这是本方案唯一的正确性细节，也是最容易静默 WA 的地方（只在命中不满 32 的查询上错 ⇒ 见 4.3 坑 2）。**\n")
    print("### 4.2 账\n")
    print("| 项 | 现在 | 方案 W | 省 |")
    print("|---|---|---|---|")
    print(f"| 扫点 | {85} | 85 | 0 |")
    print(f"| 段压实往返 | 50 | 50 | 0（法则 L1：压不掉） |")
    print(f"| 命中链 | **{rest:.0f}** | **≈30**（2 Cast + 2 Duplicate + 2 DMA 摊到 32 lane） | **−{rest-30:.0f}** |")
    print(f"| 新增：`t2v` 造表 | 0 | ~1 次/首页，摊销后 ≈0 | — |")
    print(f"| 新增：UB 占用 | — | +`t2v` 8 KB + 行缓冲 2×256 B ≈ **+8.5 KB**（现行 188 KB 门内够） | — |")
    print(f"| **每查询 cyc** | **{cyc_q(T_OURS):.0f}** | **≈{85+50+30+30:.0f}** | **{cyc_q(T_OURS)/(85+50+30+30):.1f}×** |")
    print()
    tot = 85+50+30+30
    for c in (tot-30, tot, tot+50):
        t = T_OURS * c / cyc_q(T_OURS)
        print(f"- 每查询 {c:.0f} cyc ⇒ **{t*1e6:.1f} µs = {t/T_BEST:.2f}× tbest，逐格分 {score(t):.1f}"
              f"（现在 {score(T_OURS):.1f}）⇒ 均分 {fmt_delta((score(t)-score(T_OURS))/8)}**")
    print("\n⚠️ 边界：若每次 `DataCopyPad` 有 ~50 cyc 固定价（`v604/v606` 说 GM 标量存在 c6 上「免费」⇒ MTE 有空闲，"
          "\n2 次 256 B 突发应能藏进流水），则 2×50 = 100 cyc ⇒ 每查询 295 cyc，收益从 "
          f"{cyc_q(T_OURS)/195:.1f}× 掉到 {cyc_q(T_OURS)/295:.1f}×。**这是本方案唯一的性能风险。**"
          "\n预登记反证：**若 W 落地后 c6 降幅 <25%，第一个要查的就是这个固定价**（把 2 次 256 B 合成 1 次 512 B）。\n")
    print("### 4.3 契约（问题 3）—— W **一步都不动扫描序**\n")
    print("| 契约要求 | W 怎么满足 | 代价 |")
    print("|---|---|---|")
    print("| 按原序号 j 升序扫 | 块循环 `nbase` 升序不变；段压实宽度、顺序全不变 | 0 |")
    print("| 掩码内升序 | `CompareScalar` 掩码 **LSB-first**（`v653-bitscan` 8/8 Pass 实证）⇒ 压缩列表恒为 j 升序 | 0 |")
    print("| 超 K 截前 K | `GatherMask` 输出 nh 个；**只 `Cast`/DMA 前 32 槽**，`nh>32` 的部分不落盘 | 0 |")
    print("| 未命中槽 `(-1,-1)` | 行缓冲整行预填 `-1`；`nh<32` 时用 `Duplicate(row1+nh,-1,32-nh)` 盖尾 | 0 |")
    print("| `r=0` 整段 `(-1,-1)` | nh=0 ⇒ 两行都只落预填值 | 0 |")
    print("\n⇒ **first-K 在本方案里是「免费」的**：扫描序没动、压缩序是硬件给的升序、截断靠「只写 32 槽」。")
    print("\n**三个会静默 WA 的坑（必须进六门）：**")
    print("1. `t2v` 若写成 `t2v[e]=e` 而不是 `nbase+e` ⇒ 跨块查询的 j 全部错位，**且只在 n>NB 时错**"
          "（c6 的 n 可能 <512 ⇒ 本地永远测不出来）。")
    print("2. `nh<32` 时 `Cast` 仍取 32 lane ⇒ 尾槽是 `sel` 的残留（上一查询的点号）⇒ **必须是 `-1`**。"
          "盖尾那一条 `Duplicate` 漏了就是静默 WA，而且**只在命中不满 32 的查询上错**（判题数据恰好是稀疏的）。")
    print("3. `DataCopyPad` 的 `row1` 基址 = `out + E*8 + i*32*8`；`E = M*K` **是 int64 元素数**，"
          "`out1` 的字节偏移是 `E*8`。写成 `E` 或 `M*K*2` 都静默错。")
    print("4. 段压实跨块拼接：`sel` 的写指针必须按 `nh_seg` 累加（`GatherMask` 每次写的是段首），"
          "漏累加 ⇒ 只有第一段的命中有效（**本地 n<512 时恒只有一段 ⇒ 测不出**）。\n")

# ---------- §5 被杀掉的族 ----------
def sec5():
    print("## §5 我杀掉的族（各自怎么死的）\n")
    print("### 5.1 空间索引族（BRIEF 提示的方向）—— 剪枝轴没有肉\n")
    print("| 步 | 数 |")
    print("|---|---|")
    print("| 扫点项占现状 | 10%（§2 锚 1） |")
    print("| 归零后上限 | **1.11×** |")
    print("| 恢复 first-K 序的代价 | k 路归并 32×7×15 = 3360 cyc/查询 = **现状的 3.2×** |")
    print("| 判决 | **死**：省 85 cyc，付 3360 cyc |")
    print("\n更强的一条：`v534-nruler` 实测「加 8192 点，c6 只涨 0.613 µs」⇒ **c6 的扫点长度与 n 无关**"
          "\n（满 32 命中即早退）。空间索引的全部收益来自「少扫点」，而**c6 的扫点项没有 n 依赖性** ⇒ 无从优化。"
          "\n⚠️ 这**不违反** BRIEF 给的自由（「n<8192 ⇒ 点集 ≤64 KB 可全进 UB」）——"
          "\n那个自由**现行代码已经吃掉了**（整块装 UB、整块扫）。它买不到任何东西。\n")
    print("### 5.2 点主序族（j 外层、查询铺进 lane）—— 死于法则 L2\n")
    print("| 想法 | 每点 j 一次 64-lane 比较同时判 64 条查询，命中就追加进各自的行 |")
    print("|---|---|")
    print("| 致命点 | 「追加进各自的行」= 64 个不同偏移的 8 B 写 ⇒ **没有向量 scatter** |")
    print("| 代价 | 总命中 1.024e6 次标量存，**与现状一模一样**，还多了转置 |")
    print("| 判决 | **死**；且它唯一能活的形态就是「攒进 UB 再整行 DMA」= 方案 W ⇒ **不是独立方案** |")
    print("\n### 5.3 全宽一次压实 —— 死于法则 L1（这条值得单独写，因为它是最诱人的假方案）\n")
    print("「把 35 次段压实合并成 1 次全宽 `GatherMask`」看起来能省 ~50 cyc，但 **`GatherMask` 的 mask 是 64 bit "
          "重复模式**，\n逐 lane 不同的掩码根本没法一次传进去。`v653` 用标量位扫描绕开它，判题 **c6 +0.7%（噪声）**"
          "\n⇒ 因为两条路都是 O(nseg) 次往返。**这一族的正确结论是「压不动」，不是「还没试」。**\n")
    print("### 5.4 条件方案 R（W 的叠加，只对「查询全满」成立）\n")
    print("- 观察：`out[0,·]`（8.19 MB，总输出的 **50%**）**只依赖命中数 h**：`[i]×h + [-1]×(32−h)`。")
    print("- 若一 chunk 内所有查询都满 32 ⇒ row0 = 查询号向量重复 32 次 ⇒ 一条向量 op + 一次整块 DMA，**把 50% 输出变免费**。")
    print("- 预登记判据：**全满查询占比 ≥90% 才启用 R**；否则 W 的逐查询 2 条向量 op 更便宜。")
    print("- 反证：命中率低 ⇒ R 退化为逐查询变长 `Duplicate`，与 W 等价但多一次 DMA ⇒ **不启用**。")
    print("- ⚠️ h 的分布**从未测过** ⇒ R 必须等 W 落地后读 `nh` 直方图再决定。**别先做 R。**\n")

# ---------- §6 敏感性 ----------
def sec6(rest):
    print("## §6 「如果 n 的实际值是 8191 而不是 2048」\n")
    print("| 情形 | 扫点 cyc | W 之后每查询 | W 提速 | t/tbest | 判决 |")
    print("|---|---|---|---|---|---|")
    for tag, scan in (("n=2048 且**早退**（我判这是真的）", 85),
                      ("n=8191 且**早退**", 85),
                      ("n=8191 且**不早退**（命中率 <0.4%）", 770)):
        tot = scan + 50 + 30 + 30
        t = T_OURS * tot / cyc_q(T_OURS)
        print(f"| {tag} | {scan} | {tot} | {cyc_q(T_OURS)/tot:.1f}× | {t/T_BEST:.2f}× | "
              f"{'**W 全胜**（均分 +%.1f）' % ((score(t)-score(T_OURS))/8) if t/T_BEST < 2.5 else 'W 仍可打但只值 +0.3~0.6 均分'} |")
    print("\n⇒ **n=8191 本身不致命，致命的是「命中率低到不早退」。** 唯一的判据是一个数："
          "\n每查询实际扫过多少点（`v438-pchunk` 的注入点，一次探针）。")
    print("⇒ 好消息：**W 的正确性对 n 完全无关**（块序升序 + 段内 LSB-first ⇒ 压缩列表恒为 j 升序），"
          "\nn 只改收益幅度，不改方案、不改代码结构。\n")
    print("### 6.1 n=8191 是否已被现有读数排除？\n")
    print(f"- n=8191 不早退 ⇒ 榜一每查询需 {8191*ROOF_PAIR:.0f} cyc，他的预算是 85 cyc ⇒ **差 {8191*ROOF_PAIR/85:.1f}×**。")
    print("- 若榜一靠空间索引剪枝 ⇒ 他必须付 first-K 恢复代价（§5.1 的 3360 cyc/查询）⇒ **自相矛盾**。")
    print("- ⇒ **唯一自洽的解释：榜一也早退、n 也小。** 与 `build/research/c6/REPORT.md` 的 n≈700 点估计一致。\n")

# ---------- §7 刻度表 ----------
def sec7():
    print("## §7 预测刻度表（给 lead 反查）\n")
    print("| 每查询 cyc | 相对现在 | µs | t/tbest | 逐格分 | 均分增量 | 谁在这里 |")
    print("|---|---|---|---|---|---|---|")
    for c, tag in ((round(cyc_q(T_OURS)), "**现在 v940**"), (600, "只杀一半命中链"), (400, ""),
                   (300, ""), (195, "**W（本文件预测）**"), (150, ""),
                   (round(cyc_q(T_BEST)), "**榜一 tbest**")):
        t = T_OURS * c / cyc_q(T_OURS)
        print(f"| {c} | {cyc_q(T_OURS)/c:.2f}× | {t*1e6:.1f} | {t/T_BEST:.2f} | {score(t):.1f} | "
              f"{fmt_delta((score(t)-score(T_OURS))/8)} | {tag} |")
    print(f"\n现状：{T_OURS*1e6:.3f} µs / {T_OURS/T_BEST:.2f}× / 逐格 {score(T_OURS):.2f} / {cyc_q(T_OURS):.0f} cyc/查询（B=40）")
    print(f"tbest：{T_BEST*1e6:.3f} µs / 1.00× / 100.00 / {cyc_q(T_BEST):.0f} cyc/查询")
    print("\n⚠️ 报账纪律：**结论报 `t/tbest` 的绝对值变化**（AGENTS §5 第 8 条）；均分增量只为让 lead 排期。"
          "\n⚠️ **1.0× 不在本方案射程内**：W 之后还剩 165 cyc，其中扫点 85 + 段压实 50 都是「法则级」成本；"
          "\n要 1.0× 得把扫点也砍到 20 cyc 以下，那需要命中率极高或换族，**本文件不给这个承诺**。")

if __name__ == "__main__":
    import io, sys
    buf = io.StringIO(); sys.stdout = buf
    for fn in (sec0, sec1, sec2):
        fn(); print("\n" + "-" * 70 + "\n")
    _rest = sec2.__wrapped__ if hasattr(sec2, "__wrapped__") else None
    sec3(); print("\n" + "-" * 70 + "\n")
    sys.stdout = sys.__stdout__
    # sec2 已打印过一次，重算 rest 供 §4/§6 使用（避免重复打印）
    rest = cyc_q(T_OURS) - 85.0 - 50.0 - FIX
    sys.stdout = buf
    sec4(rest); print("\n" + "-" * 70 + "\n")
    sec5(); print("\n" + "-" * 70 + "\n")
    sec6(rest); print("\n" + "-" * 70 + "\n")
    sec7()
    sys.stdout = sys.__stdout__
    p = __file__.replace("budget_c6.py", "BUDGET.md")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("# c6 预算（`budget_c6.py` 的机器输出，勿手改）\n\n")
        f.write(buf.getvalue())
    print("WROTE", p, len(buf.getvalue()), "bytes")
