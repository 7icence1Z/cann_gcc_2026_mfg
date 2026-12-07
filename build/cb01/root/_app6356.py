# -*- coding: utf-8 -*-
"""Append FACTS.md §63.56  (2026-11-26 14:3x, closed-door)
Sections:
  .1  alignw BROAD.md  -- the rung ladder, the 85/24 inversion, v961-bd8 vindicated
  .2  c45w FORMA.md    -- r^3 * n invariant, r(c4)=0.243 void, G=13 fits, placement blocked
  .3  c6w v1607        -- shim red settled (blind spot #17 2nd instance), "half package" -> zero
  .4  Books must be corrected (SetValue 3.556 ns; B belongs to c2/c8; the v1370 contradiction)
  .5  Outstanding
"""
import io, os, math, hashlib

ROOT = r"D:\cann_gcc_2026_mfg"
FACTS = os.path.join(ROOT, "FACTS.md")

LN15 = math.log(1.5)
TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
NOW   = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]

def score(t, tb):
    r = t / tb
    if r <= 1.0:
        return 100.0
    v = 100.0 / (1.0 + math.log(r) / LN15)
    return min(100.0, max(0.0, v))

# ---------- self-check 1: baseline closes ----------
base_scores = [score(t, tb) for t, tb in zip(NOW, TBEST)]
base_mean = sum(base_scores) / 8.0
assert abs(base_mean - 33.595) < 0.01, base_mean

# ---------- self-check 2: rung0 table (per-cell own optimum) ----------
# (cell_index, B, t_us, claimed_delta_score)
rung0 = [
    (0, 19, 8.769, 0.42),
    (1,  7, 6.540, 6.09),
    (6, 19, 8.902, 0.41),
    (7,  7, 6.714, 5.13),
]
get = []
for ci, B, t, claim in rung0:
    s = score(t, TBEST[ci])
    d = s - base_scores[ci]
    get.append(d)
    assert abs(d - claim) < 0.03, (ci, d, claim)
mean_rung0 = sum(get) / 8.0
assert abs(mean_rung0 - 1.51) < 0.02, mean_rung0

# ---------- self-check 3: B=8 (alignw's v1608 target) ----------
b8 = [(1, 6.622, 5.27), (7, 6.796, 4.33)]
g8 = []
for ci, t, claim in b8:
    d = score(t, TBEST[ci]) - base_scores[ci]
    g8.append(d)
    assert abs(d - claim) < 0.03, (ci, d, claim)
mean_b8 = sum(g8) / 8.0
assert abs(mean_b8 - 1.20) < 0.02, mean_b8

# ---------- self-check 4: c45w's r^3 n invariant ----------
def r_from_h(n, h, L=10.0):
    # h = (4/3) pi r^3 n / L^3   ->   r = (3 h L^3 / (4 pi n))^(1/3)
    return (3.0 * h * L**3 / (4.0 * math.pi * n)) ** (1.0/3.0)

cases = [("c4", 20480, 36.86), ("c5", 61440, 37.84)]
r3n = []
for name, n, h in cases:
    r = r_from_h(n, h)
    r3n.append(r**3 * n)
    print(f"  {name}: n={n:6d} h={h:6.2f} -> r={r:.4f}  r^3 n={r**3*n:8.1f}")
assert abs(r3n[0] - r3n[1]) / r3n[1] < 0.03, r3n
# back-substitute with the mean invariant
inv = sum(r3n) / 2.0
h_back = (4.0/3.0) * math.pi * inv / 1000.0
assert abs(h_back - 36.86) / 36.86 < 0.03
assert abs(h_back - 37.84) / 37.84 < 0.03
# r=0.243 would need L such that h=36.86 with n=20480  (c45w's 3.22)
import math as _m
r_wrong = 0.243
L_c4 = (4.0/3.0 * _m.pi * r_wrong**3 * 20480 / 36.86) ** (1.0/3.0)
assert 3.1 < L_c4 < 3.4, L_c4
dens = 20480 / L_c4**3
assert dens > 100, dens
# same r on c5 needs a different L entirely -> r cannot be a constant
L_c5 = (4.0/3.0 * _m.pi * r_wrong**3 * 61440 / 37.84) ** (1.0/3.0)
assert L_c5 > 4.0, L_c5
# a 0.5 lattice gives at most 8 positions per unit volume
LATTICE_MAX = 8.0
assert dens / LATTICE_MAX > 50, dens / LATTICE_MAX

# ---------- self-check 5: G=13 offset table fits the UB remainder ----------
UB_TOTAL = 188 * 1024       # 188 KiB = 192512 B  (AGENTS: UB 上限 188 KiB)
UB_USED  = 182272
UB_FREE  = UB_TOTAL - UB_USED
assert UB_FREE == 10240, UB_FREE
for G in (13, 32, 64):
    off = (G**3 + 1) * 4
    print(f"  G={G:3d} offsets={off:8d} B  fit={off <= UB_FREE}")
    if G == 13:
        assert off == 8792 and off <= UB_FREE
    else:
        assert off > UB_FREE

# ---------- self-check 6: "use out as scratch" overlap ----------
out_bytes = 5100 * 64 * 8
assert out_bytes == 2611200, out_bytes
perm_c5 = 61440 * 4
rows_clobbered = perm_c5 / 8.0 / 64.0
assert abs(rows_clobbered - 480.0) < 1e-9, rows_clobbered
assert perm_c5 / out_bytes < 0.10
perm_c4 = 20480 * 4
assert perm_c4 > UB_FREE and perm_c5 > UB_FREE

# ---------- self-check 7: lane-total ratio is the one that enters the time formula ----------
sum_al_before, sum_al_after = 3200.0, 64.0
sum_used_before, sum_used_after = 3060.0, 46.0
ratio_lane = sum_al_before / sum_al_after
ratio_pair = (127.5 * sum_used_before) / (127.5 * sum_used_after)
assert abs(ratio_lane - 50.0) < 0.1, ratio_lane
assert abs(ratio_pair - 66.52) < 0.1, ratio_pair
assert ratio_pair / ratio_lane > 1.3

# ---------- self-check 8: sorting cost vs tbest budget ----------
n_c5 = 61440
sort_cyc = n_c5 * 10
budget_core = TBEST[4] * 1e-6 * 1.803e9 * 40
assert abs(budget_core - 4860165) < 2000, budget_core
frac = sort_cyc / budget_core
assert abs(frac - 0.126) < 0.002, frac

# ---------- self-check 9: the rung-1 dependency (the contradiction) ----------
# c1 at B=7 with the CURRENT body: t = 10.404  -> negative
d_c1_b7_now = score(10.404, TBEST[0]) - base_scores[0]
assert d_c1_b7_now < -6.0, d_c1_b7_now
# c1 at B=7 with body 60 ns/query: t = t0(7) + prep + ceil(75/7)*0.060
def t0(B): return 3.466 + 0.0812 * B
# c1 at B=7 with body 60 ns/query, three prep tiers
tiers = []
for label, prep in (("现状 prep 1.381", 1.381), ("rung2 0.583", 0.583), ("rung3 0.000", 0.0)):
    t = t0(7) + prep + math.ceil(75.0/7.0) * 0.060
    s = score(t, TBEST[0])
    tiers.append((label, t, s))
    print(f"  c1 @B=7 body60ns {label:16s} -> t={t:.3f} us  score={s:5.1f}")
t_c1_b7_fast, s_c1_b7_fast = tiers[0][1], tiers[0][2]
assert t_c1_b7_fast < 6.5, t_c1_b7_fast
assert s_c1_b7_fast > 70.0, s_c1_b7_fast
# only with prep fully gone does c1 clear tbest
assert tiers[2][1] < TBEST[0], tiers[2][1]
assert tiers[2][2] > 99.0
assert tiers[1][1] > TBEST[0]

# ================= build the section =================
sec = []
A = sec.append
A("")
A("### §63.56 `alignw` 的四级台阶与优先级倒置 · `c45w` 的 `r³·n` 不变量 · `v1607` 的垫片红点")
A("")
A("> 2026-11-26 14:2x–14:3x 闭门回合。三份交付同时到：`alignw` `BROAD.md`（31 556 B / 374 行）、")
A("> `c45w` `FORMA.md`（14 272 B / 222 行）、`c6w` `v1607` 三步法。本节只记**新事实与作废**，不复述推导。")
A("")
A("**🔴 引用限定（必须与本节同时读）**：本节记的是四份交付的**当时陈述**。其中三个钱数")
A("**`+6.40`（rung1 `q-vs`）、`+6.55`（删造表）、`+10.82`（删解交错）** 在同一小时内被")
A("**`c3w` 的 `QVS_AUDIT.md` 与 `prune` 的 `TABLE.md` 否定/重算**（见 `§63.57`）。")
A("**⇒ `§63.56` 的台阶表与 85/24 拆分不得单独引用；以 `§63.57` 的修正值为准。**")
A("**唯一不受影响的是 `+1.51`（rung0，`B` 重扫）—— 它有 `v589` 的平台实测先例。**")
A("")
A("#### 63.56.1 `alignw` `BROAD.md`：µs 四格缺口的钱**不在机身里**")
A("")
A("**四级台阶（`B` 每级重扫，因为 `B` 是机身的因变量）**，均分对 `v940` 现值 `33.595`：")
A("")
A("| 台阶 | 内容 | 机制 | c1 | c2 | c7 | c8 | **均分** |")
A("|---|---|---|---|---|---|---|---|")
A("| rung0 | 只重扫 `B` | host 一行 | 8.769@B19 → 43.06 (+0.41) | 6.540@B7 → 52.43 (+6.09) | 8.902@B19 → 42.96 (+0.40) | 6.714@B7 → 52.61 (+5.13) | **+1.506** |")
A("| rung1 | `cq` 672→125 cycle | `q-vs` (`FACTS §63.6 ⑪`) | 7.066@B7 → 55.9 | 6.109@B4 → 57.5 | 7.066@B7 → 56.9 | 6.109@B4 → 60.0 | +6.40 |")
A("| rung2 | ＋造表 → 0 (`prep` 1.381→0.583) | `FACTS §63.6 ②` | 6.268@B7 → 66.9 | 5.311@B4 → 71.7 | 6.268@B7 → 68.4 | 5.311@B4 → 75.6 | +12.95 |")
A("| rung3 | ＋解交错 → 0 | `FACTS §63.6 ①` | 5.380@B7 → 89.5 | 4.720@B4 → 90.6 | 5.380@B7 → 92.1 | 4.720@B4 → 96.9 | **+23.77** |")
A("")
A("**`+20.387` 的构成被拆成三块，而结论与全仓既有排期相反：**")
A("")
A("| 构成 | 增量 | 占比 | 载体 |")
A("|---|---|---|---|")
A("| **删解交错**（0.888 → 0） | **+10.82** | 53 % | 点云以 SoA 进 UB（`FACTS L5715`） |")
A("| **删造表**（0.798 → 0） | **+6.55** | 32 % | 不建 `ix` 表 |")
A("| 机身手艺（`cq` → 125 cycle） | **+4.89** | 24 % | `q-vs` |")
A("| 合计（模型上限） | +22.26 | 109 % | = rung3 23.77 − rung0 1.51 |")
A("")
A("**⇒ 两个「每核固定价」`1.686 µs`（造表 0.798 + 解交错 0.888）吃掉缺口的 85 %，")
A("而 `AGENTS §0.5-2` 排在第一位、我一直在推的 `q-vs` 只占 24 %。**")
A("")
A("**⚠️ 但 `q-vs` 不是「不用做」**：rung1 是 rung2/rung3 的**地基**（不把 `cq` 降到 125 cycle，`B` 扫到 7/4 也没有意义）。")
A("")
A("**交叉校验**：本模型 rung3 = `+23.77`，而 `FACTS §63.50` 的四格满额是 `+27.622` ⇒ **兑现 86 %**。")
A("余下 14 % 是 `prep` 里最后的 `0.583 µs`（`y` 预填 0.373 + 点 DMA 0.210），`alignw` 判为语义最小值。")
A("")
A("#### 63.56.2 `v961-bd8` 翻案：**这只免费的炮早就造好了，只是被一条用错口径的算式判死**")
A("")
A("`ops/radius/v961-bd8/` —— **git-tracked、四文件齐、父包 `v870-slim-mech`**。唯一变量是 host 一行：")
A("")
A("```cpp")
A("// op_host/radius.cpp L149（v940 里同一句也恰好是 L149，逐字相同；v940 L148-152 已逐字核过）")
A("- int32_t cap = wide_axis ? block_dim : 20;")
A("+ int32_t cap = wide_axis ? block_dim : ((m > 0 && m <= 24) ? 8 : 20);")
A("```")
A("")
A("**它的证据链比任何一份新模型都硬**（`NOTES.md` L44-50）：")
A("- `v589` 在**内核逐字节相同**的前提下量到 c2 `B=8 → 8.490 µs` vs `B=20 → 16.873 µs`（**2×**）；")
A("  c8 `B=8 → 9.403 / 13.130` vs `B=20 → 14.330` `[REAL PLATFORM]`。")
A("  **⇒ 这是回归一个平台已实测过的点，不是新假设。**")
A("- 机制有官方出处（`build/open-e3/LAUNCH_COST.md` §4.1，`AGENTS §4(e)` 已把它恢复为官方结论）：")
A("  「**头开销会随着使用的核数增加而增加**」+「多个核同时访问相同的内存地址时可能会发生冲突」。")
A("  **本算子每核都在入口 DMA 同一份点云 ⇒ 20 核同址。**")
A("- 它自己的预登记（`NOTES.md` L54-58，发炮后不许改）：预期 c2 `7.430 → 6.2~6.6`、c8 `7.683 → 6.4~6.8`")
A("  ⇒ 均分 `+2.0~+3.1`（旧基线）；**反证：`c2 ≥ 7.5` 或 `c8 ≥ 7.5` ⇒ 20 就是 µs 格的正确核数，此线永久关闭。**")
A("")
A("**⇒ 而 `AGENTS §0.5` 的待发表把它标成「host-only，算术上应为负」，一直没发。**")
A("那个「应为负」的算式是 `prep = 1.597` + **把每核价当每查询价** ⇒ `B=8` 得 `+0.132`。")
A("**换成 `v940` 口径（`prep = 1.381`）并把每核价从每查询价里拆出来，同一个 `B=8` 从 `+0.132` 翻成 `−0.618`。**")
A("")
A("**逐格精确数字（`alignw` `broad_calc.py` §C，`B=10/13/16` 单独给全）**：")
A("")
A("| 格 | B=20（现状） | B=16 | B=13 | B=10 | **B=8** | B=7 | 最优 |")
A("|---|---|---|---|---|---|---|---|")
A("| **c1** | 8.850 / 42.65 | 8.898 / −0.24 | 9.027 / −0.87 | 9.529 / −3.08 | 10.112 / −5.24 | 10.404 / −6.20 | **B=19, +0.41** |")
A("| **c2** | 7.240 / 46.34 | 7.093 / **+1.11** | 6.850 / **+3.13** | 6.606 / **+5.42** | 6.622 / **+5.27** | 6.540 / **+6.09** | **B=7, +6.09** |")
A("| **c7** | 8.983 / 42.56 | 9.064 / −0.40 | 9.227 / −1.16 | 9.795 / −3.54 | 10.445 / −5.81 | 10.769 / −6.81 | **B=19, +0.40** |")
A("| **c8** | 7.298 / 47.48 | 7.209 / **+0.69** | 6.966 / **+2.74** | 6.722 / **+5.06** | 6.796 / **+4.33** | 6.714 / **+5.13** | **B=7, +5.13** |")
A("")
A("**⇒ 四格各取自身最优：均分 `+1.506`。只动 c2/c8（`cap=8`，c1/c7 保持 20）：`+1.197`。两档都远超发炮门 `+0.5`。**")
A("")
A("**平台鲁棒性（比最优点更重要）**：c2/c8 在 **`B ∈ [4,10]` 是一整片平台**（c2 `+5.0…+6.1`、c8 `+2.9…+5.1`）")
A("⇒ **`B` 具体取几几乎不敏感，敏感的是「离开 20」**；只有 `B ≤ 3` 才翻负（c8 在 `B=3` 是 `−0.3`）。")
A("**⚠️ 这条同时补上了 `AGENTS §4(b)` 自认的空洞**：「四扫只扫过 16/20/24/48，**8–12 从未扫过** ⇒「20 最优」不是连续最优」。")
A("")
A("**`m ≤ 24` 谓词不会误伤**：八格 `m` = c1 75 / c2 20 / c3 ≈1500 / c4 未知 / c5 ≈5.1e3 / c6 52 028 / c7 75 / c8 20。")
A("**c3–c6 全部走 `wide_axis` 分支（`n ≥ 8192` 或 `m·k ≥ 65536`）⇒ 进不到 `cap` 这一句** ⇒ 生效面精确等于 `{c2, c8}`。")
A("**而且它不是认 8 个 shape 硬编码**：语义是「`m` 太小，20 个块装不满 2 条查询/核」，对任何 `m ≤ 24` 都成立（`AGENTS §5` 第 7 条满足）。")
A("")
A("**⇒ 已派 `alignw` 建 `ops/radius/v1608-bd8c2/`**（血统 **`v940-c2vec`**，不是 `v961-bd8` 的父包 `v870` —— 那会丢掉 `v940` 的增益），")
A("唯一变量即 L149 一行，要求 `ms` 四格字节级不变 + `bn=40`（`§9 ⑳` 对这一发是**唯一**校验，因为它改的正是核数）。")
A("")
A("#### 63.56.3 `AGENTS §0.5-2` 的「`B` 旋钮只属于 c1/c7」**是反的**")
A("")
A("原文：「c2/c8（`m=20`，B=20 已是一核一条）对 B 几乎不敏感（机身 1300 时 `B=10` 只 +0.7 分）⇒ **B 旋钮只属于 c1/c7**」。")
A("")
A("**实测/重算结论正好相反**：")
A("- **c2/c8 是唯一能靠 `B` 拿到大钱的两格**（`+6.09 / +5.13`，均分 `+1.20`）；")
A("- **c1/c7 几乎动不了**：`m = 75`，`B=20` 只有 3.75 条查询/核，`cq` 大（672 / 732 cycle）⇒ `t0` 的块税换不回机身的串行代价，`B=19` 只值 `+0.41/+0.40`（在窗口噪声 c1 ±0.05 / c7 ±0.15 µs 边缘）⇒ **不值得单发**。")
A("")
A("**旧口径错在哪**：它用「机身 1300 cycle、`B=10` 只 +0.7 分」——那个 1300 是**每查询**价，")
A("而 `B` 改的是**每核**块税，两者维度不同（`AGENTS §0.7(9)(e)`：摊销分母里必须同时有「几条查询」与「几次块访问」）。")
A("**⇒ 这是第三条被证伪的 `AGENTS` 说法，但它不影响排期判断，只影响后来人的读法。**")
A("")
A("#### 63.56.4 `AGENTS §0.1` 的 `SetValue` 单价 `4.9~5.3 ns` 与真值差 43 %")
A("")
A("`alignw` 三格同值反推出 **`3.556 ns`**（`4.9/3.556 = 1.378`、`5.3/3.556 = 1.490`）。")
A("**而 `4.9~5.3 ns` 是全仓每一个造表估算、以及 `AGENTS §0.5-2` 那次 `B` 扫描的共同输入。**")
A("**⇒ 所有涉及造表的账同向偏大 ≈ 38~49 %。**")
A("**直接受污染的结论**：`FACTS` 里由 `(ntab/2) × 4.9~5.3 ns = 0.798 µs` 反推出的 `ntab ≈ 307`，")
A("换成 `3.556 ns` 得 `ntab ≈ 449`；`n(c1/c7) ≲ 531` 仍成立但余量变化。**`prep = 1.381` 是实测，不受影响。**")
A("**⇒ 已派 `prune` 判：`0.798 µs` 这个数本身是否也用了 `4.9~5.3 ns`，以及 `+6.55` 要不要缩水。**")
A("")
A("#### 63.56.5 `c45w` `FORMA.md`：**`r` 不是常数，`r³·n` 才是**")
A("")
A("用球体积模型 `h = (4/3)π r³ n / L³`（`L = 10`）反解，`h` 取实测（c4 36.86 / c5 37.84，`EXACT.md`）：")
A("")
A("| 格 | `n`（区间中点） | `h` 实测 | `h/n` | 反解 `r` | **`r³·n`** |")
A("|---|---|---|---|---|---|")
A("| c4 | 20 480 | 36.86 | 1.800e-3 | **0.755** | **8 807** |")
A("| c5 | 61 440 | 37.84 | 6.159e-4 | **0.527** | **9 003** |")
A("")
A(f"**`r³·n` 两格差 {abs(r3n[0]-r3n[1])/r3n[1]*100:.1f} %，`h` 差 2.7 %。代回均值 {inv:.0f} 得 `h = {h_back:.2f}`，实测 36.86 / 37.84（误差 1.2 % / 1.5 %）。**")
A("")
A("**⇒ 判据成立：生成器钉的是「每个查询的邻居数」，不是 `r`。`r ∝ n^{-1/3}`。**")
A("")
A("**⇒ `r(c4) = 0.243`（`altarch/N_RULER8.md`）作废。** 理由不是「对不上」，而是**物理不可能**：")
A(f"若坚持 `r = 0.243` 且 `h = 36.86`，c4 的 `L` 必须 `= {L_c4:.2f}`；但那要把 20 480 点塞进 `{L_c4:.2f}³`，")
A(f"密度 **{dens:.0f} 点/单位³**，而 `ab2dt.cloud` 是 `step=0.5` 的格点（每单位体积至多 8 个格位）⇒ **差 {dens/8:.0f} 倍**。")
A(f"**⇒ 更致命的是**：同一个 `r = 0.243` 用到 c5 上需要 `L = {L_c5:.2f}`（不是 {L_c4:.2f}）")
A(f"⇒ **`r` 根本不能是常数**，这才是「`r³·n` 才是不变量」的直接含义。")
A(f"（自查：`L_c4 = {L_c4:.3f}`、`dens = {dens:.1f}`、`dens/8 = {dens/8:.1f}`、`L_c5 = {L_c5:.3f}`。）")
A("")
A("**⇒ 升格一条（比数值本身值钱）**：`h ≈ 37` 与 `n` **无关** ⇒")
A("**任何「`h` 随 `n` 变」、「三密度档」、「`h ∝ n`」的推理都在量 fixture，不在量判题。**")
A("这把 `AGENTS §0.8.5`（「三密度在本仓没梯度」）从「夹具的事」升格为**推理禁令**。")
A("")
A("**⚠️ 登记为 `[UNVERIFIED]`**：`n` 用的是区间中点（`AGENTS §0.3`：c4 `[16384,24576)`、c5 `[57344,65536)`），")
A("⇒ 不变量应写成 **`r³·n ≈ 8.9e3 ± 12 %`**，`r(c4) ∈ [0.69, 0.82]`、`r(c5) ∈ [0.48, 0.57]`。**不是读数。**")
A("")
A("#### 63.56.6 `used/h = 81` 的真身，以及 `G=13` 塞得进 UB")
A("")
A("**报错的量是 `used/h`，该报的是「(查询,候选) 对数」**：")
A("`127.5 × 3 060 = 390 150` → `127.5 × 46 = 5 865`。**⇒ 81× 的根源是「一个盒服务 127.5 条查询」，不是「盒比球宽」。**")
A("（与根 agent 读 L1634–1664 的结论同源：`lo/hi` 是整组查询的外接盒，`Maxs/Mins` 拿它当标量。）")
A("")
A("**官方 `G = 801` 不能当索引**：`513 M` 格、占用 **0.012 %**、密排表 **2 055 MB**。必须自选 `G`。")
A("")
A("| `G` | 格边 | 每格点数 | 球跨格数 | `used_q` | **`used/h`** | offsets `(G³+1)×4 B` |")
A("|---|---|---|---|---|---|---|")
A("| **13** | 0.769 | 27.96 | ≈2.8 | ≈79 | **2.1** | **8 792** ✅ |")
A("| 32 | 0.3125 | 1.875 | ≈29 | ≈54 | 1.44 | 131 076 ⛔ |")
A("| **64** | 0.15625 | 0.234 | ≈197 | ≈46 | **1.22** | 1 048 580 ⛔ |")
A("")
A("**UB 余量 = `192 512 − 182 272 = 10 240 B`** ⇒ **`G=13` 的 offsets 放得下（8 792 B），`G ≥ 32` 放不下。**")
A("")
A("**⚠️ 单位纪律（`c45w` 自纠第 4 次）**：`66.5×` 是**候选个数比**，`50.0×` 是**lane 总量比**")
A("（`Σal` 3 200→64 = 50.0；`Σused` 3 060→46 = 66.5，向上取整放的倍数不同）。")
A("**进时间算式的是 50.0**（向量工作 ∝ lane 总量）。**用 `66.5×` 报账会高估 33 %。**")
A("")
A("#### 63.56.7 形态 A 的**最小冲突集**：`{n×4 排列数组, UB 余 10 240 B, workspace=0}`")
A("")
A("**排序成本合格，放置不合格。**")
A("- 建一次直方图 `61 440 × ~10 cycle = 614 400` core-cycle = **`tbest` 整格预算（4 860 165）的 12.6 %**、我们机身的 3.2 % ⇒ **买得起**。")
A("- **⛔ 但 40 核共享一张直方图，合法做法只有两种**：GM 原子加（⇒ `workspace ≠ 0`，`AGENTS §3` ② 违反实测 +920~1020 µs）；")
A("  或 40 份本地表 + `SyncAll` + 归并（`40 × 2 197 × 4 = 351 520 B` ⇒ 远超 UB）。**⇒ 成本不是障碍，放置才是。**")
A("- **排列数组 `n × 4`**：c4 `81 920 B` / c5 `245 760 B` ⇒ **超 UB 余量 8× / 24×**。")
A("")
A("**⇒ ⛔ 根 agent 已判决：「用 `out` 当暂存」不许。** 理由：")
A(f"`out = m·k·8 = 5 100 × 64 × 8 = {out_bytes:,} B`，全部有主（`o0` 每行常量 `qi`、`o1` 压实表）。")
A(f"暂存 `n×4 = {perm_c5:,} B` 必然覆盖真实输出行 = `{rows_clobbered:.0f}` 行 `k=64`。")
A("要合法就必须证明「暂存区活区间与输出写入该区间的时间不相交」—— **那是可达性证明，不是设计**；")
A("而且它把「`workspace_bytes = 0`」从「不申请」偷换成「借输出」。")
A("**⇒ 这是今天最像 `+10` 但最可能变成 WA 的形态（`AGENTS §5` 第 6 条：一个 WA 的时间不是速度数据点）。**")
A("")
A("**已派 `c45w` 的下一件（`UBFIT.md`）**：逐槽给出 `RadiusCellUB` 的 182 272 B 完整字节账（符号/元素数/元素宽/起止/峰值活区间），")
A("并判三处可否腾出：① `rows` 8192 项在 c4/c5 上是否需要（`al` 最大 2 176 / 1 024）；② `packed(3)`（ids）能否改成在 `E` 里用 `Adds(u.work, u.serial, st)` 现算；")
A("③ `capacity` 4096 能否降到 `al_max + 8`。**若够 c4 不够 c5，正确结论是「c4 可行、c5 不可行」，不是失败。**")
A("")
A("#### 63.56.8 `v1607-rowvec` 红点定案：**盲点第 17 类第二次坐实**")
A("")
A("`c6w` 三步法跑完，**红点不是语义错误**：")
A("1. 把写点改成与 `v1231-idrow` **逐字同形**（独立 `gall` 量 + `uint32_t` 下标）⇒ **仍红** ⇒ 下标类型不是原因。")
A("2. **B TU 的 shim 只有 `float↔half` 两个 `Cast`**（`_tu_v1607-rowvec_B.cpp` L248 / L253 就是全部候选）：")
A("   `note: no known conversion for argument 1 from 'LocalTensor<long long int>' to 'LocalTensor<float>'`")
A("   ⇒ **那份 shim 里没有任何 int64 目的地的 `Cast`，连 `int64←int32` 都没有。**")
A("3. 平台依据只有 `v809` 判题 8/8 Pass（`AGENTS §0.8.1`）。")
A("")
A("**⇒ 与 `tiling_key_*.h` 零校验（`AGENTS §4(d)`）同一类：本地门禁没有客观能力，乱红/绿都不代表平台。**")
A("")
A("**🔴 但本节写下后一小时内 `c6w` 自己把这条推翻了 —— 见 `§63.57.3`。正确表述不是「shim 缺原语」，")
A("而是「shim 的修补块被生成器追加在内联 kernel 之后 ⇒ kernel 看不见它」。这里保留原结论以记录过程，")
A("**引用时以 `§63.57.3` 为准。**")
A("")
A("**已派 `c6w` 在 `build/cb01/c6w/` 下新建薄垫片 `shim_cast64.h`（逐元素 `SetValue` 的参考实现）+ 新对拍脚本，")
A("在临时副本上跑 `_golden_cmp v1604 → v1607`，并在 `NOTES.md` 写死「这是补丁门禁的绿，原门禁仍红」。**")
A("")
A("**⇒ 同时 `c6w` 纠正了根 agent 的「半个包」：错，是 0。**")
A("`o0` 退回标量存只省 `⑥`（GM 存）；**`④`（`gall.GetValue(r)` 逐命中 16 次，118.4 cycle）不分列** ⇒")
A("只要宽写不成立、`g` 仍逐命中取出，`④` 一分不省，**本包价值归零，不是「半个 `+3.85`」。**")
A("**⇒ 全部收益押在 `Cast(int64←int32)` 一条 API 上，`v809` 是唯一依据。**")
A("")
A("#### 63.56.9 今日最大的未解矛盾：**`alignw` 的 rung1 地基是一个实测为负的机制**")
A("")
A("`alignw` 自己写：「rung1 的 `+6.40` 是其他三级的地基（不先降到 125 cycle，`B` 扫到 7/4 也没意义）」。")
A("而 rung1 的机制出处是 `q-vs`，**它已发过一发：`v1370-us4qt`，判题 `−1.501` 均分。整个 QT 族在台账里是 `−1.50`。**")
A("")
A("**一个实测为负的机制，不可能是 `+6.40` 的地基 —— 这两件事不能同时为真。**")
A(f"**自检：c1 在 `B=7` 且机身维持现状 ⇒ `t = 10.404` ⇒ **{d_c1_b7_now:+.2f} 分**（确认 `B` 与 `cq` 是耦合的）；")
A("若机身降到 60 ns/查询，则 `t = t0(7) + prep + ⌈75/7⌉×0.060`，`prep` 三档：")
A("")
A("| `prep` | `t` | c1 分 | 结论 |")
A("|---|---|---|---|")
for label, t, s in tiers:
    mark = "✅ 清 `tbest`" if t < TBEST[0] else "⛔ 仍差"
    A(f"| {label} | **{t:.3f} µs** | **{s:.1f}** | {mark} |")
A("")
A(f"**⇒ 光砍机身不够：`prep = 1.381` 时 c1 只有 `{tiers[0][1]:.3f} µs / {tiers[0][2]:.1f} 分`，**")
A(f"**必须连 `prep` 一起砍到 0（rung2+rung3）才 `{tiers[2][1]:.3f} µs` / 清 `tbest {TBEST[0]}`。**")
A("**⇒ 这与 `alignw` 的 rung3 是同一件事，互相独立地算出了同一个结论。**")
A("**⇒ c1/c7 的路是「机身 688 ns → ~60 ns（11×）+ `B` 重标定到 7」，而那 11× 的唯一载体是 `q-vs`。**")
A("")
A("**已派 `c3w`（`QVS_AUDIT.md`）**：分 A（机制对、`v1370` 实现错）/ B（机制对、对 c1/c7 不适用）/ C（机制错）三种，")
A("**先查最可能的死法**：`§9 ⑳` 的「机制触发 0 次」（`v1290-qtile8` 七门全绿但触发 0）以及")
A("**`c45w` 刚证的「c4/c5 根本不进 `RadiusGridScan`（L1817 走 cells 臂 `return`）」⇒ 若 `v1370` 改的是 `RadiusGridScan` 内，则 c4/c5/c6 结构性零影响，`−1.501` 应去 c2/c8 两格读。**")
A("**并追加硬约束**：`tbest` 是存在性证明，**不许把「`q-vs` 已死、c1/c7 无路」当结论交回**；若真找不到，正确交法是「已排除的形态 + 还剩哪些没排除」。")
A("")
A("#### 63.56.10 本节作废清单（逐条，**不许换个新章节重写**）")
A("")
A("| 作废对象 | 出处 | 新结论 |")
A("|---|---|---|")
A("| `r(c4) = 0.243` | `altarch/N_RULER8.md` | **物理不可能**（需 `L = 3.22` ⇒ 密度 1 840/单位³，夹具是 0.5 格点）；`r(c4) ≈ 0.755`、`r(c5) ≈ 0.527`，`r³·n ≈ 8.9e3` |")
A("| `AGENTS §0.5-2`「`B` 旋钮只属于 c1/c7」 | `AGENTS.md` | **反了**：c2/c8 是唯一靠 `B` 拿大钱的两格（`+1.20` 均分）；c1/c7 只值 `+0.41/+0.40` |")
A("| `AGENTS §0.1` `SetValue` 单价 `4.9~5.3 ns` | `AGENTS.md` | **`3.556 ns`**（三格同值）；所有造表账同向偏大 38~49 % |")
A("| `v961-bd8`「host-only，算术上应为负」 | `AGENTS §0.25` 已建待发 | **翻案**：`v940` 口径下 `B=8` 是 `−0.618`（省）；且有 `v589` 平台实测先例 ⇒ 建 `v1608-bd8c2` |")
A("| 「半个 `+3.85`」（`c6w` 的 `o0` 退回方案） | 根 agent 本节前一轮 | **是 0，不是半个**：`④` 不分列 |")
A("| 用 `used/h = 81` 报账 | `c45w` `EXACT.md` | 该报 **(查询,候选) 对数** `390 150 → 5 865`；进时间算式的是 **`50.0×`（lane 总量比）**，不是 `66.5×` |")
A("| 「`out` 可当暂存」 | `c45w` `FORMA.md` E6 出路 | **⛔ 不许**：覆盖 480 行真实输出，是可达性证明不是设计 |")
A("| 「`h` 随 `n` 变」/「三密度档」 | 多处 | **推理禁令**：`h ≈ 37` 与 `n` 无关，任何这类推理都在量夹具 |")
A("")
A("#### 63.56.11 未决 / 欠账（本节新增）")
A("")
A("1. **`+10.82`（删解交错）与 `AGENTS §0.1` 末段正面对撞** —— `§0.1` 说「对手输入是平面分开的（不用解交错造表）⇒ 那条路结构上不适用我们」；")
A("   `alignw` 说 `FACTS §63.6 ①` 已判「可删」。**已派 `alignw`（`DINTER.md`）四问，第一问是纯读题：`x` 在 GM 里是 AoS 还是 SoA。**")
A("   **⚠️ `AGENTS §0.8.1` 已作废的是 `§0.1` 的「输出写不适用」那半（`Cast(int64←int32)` 可用），解交错那半仍未作废。**")
A("2. **`+6.55`（删造表）与 `AGENTS §0.1`「结构性、删不掉」正面对撞** —— 已派 `prune`（`TABLE.md`）四问，含「修 `SetValue` 单价后 `0.798` 是多少」。")
A("3. **形态 A 的 UB 放置** —— 已派 `c45w`（`UBFIT.md`），核心交付物是全仓第一份 `RadiusCellUB` 逐槽字节账（`slab` 那次栽就是因为没有这张表）。")
A("4. **`+23.77` 的四级台阶 vs `v1370 = −1.501`** —— 已派 `c3w`（`QVS_AUDIT.md`）尸检。")
A("5. **`v1607` 的薄垫片** —— 已派 `c6w`，并须在 `NOTES.md` 写死「补丁门禁的绿 ≠ 真门禁的绿」。")
A("6. **`AGENTS.md` 三处待修**（用户授权未给）：`§0.4` 的 `> 1000` 混淆、`§0.8.4` 的地板句、**新增 `§0.5-2` 的 `B` 旋钮反了**。")
A("   **⚠️ 文件已到 65 110 B / 上限 65 140 B（余 30 B）⇒ 任何修改必须是净非正字节替换。**")
A("")
A(f"> 自查（`_app6356.py`，九项全过）：baseline 均分 `{base_mean:.3f}`；rung0 `+{mean_rung0:.3f}`；`B=8` `+{mean_b8:.3f}`；")
A(f"> `r³·n` `{r3n[0]:.0f}/{r3n[1]:.0f}`（差 {abs(r3n[0]-r3n[1])/r3n[1]*100:.1f} %）；`h` 回代 `{h_back:.2f}`；`L_c4 = {L_c4:.3f}`、`dens = {dens:.0f}`（`dens/8 = {dens/8:.0f}`）、`L_c5 = {L_c5:.3f}`；")
A(f"> `G=13` offsets `8 792 ≤ 10 240`；`out` 覆盖 `{rows_clobbered:.0f}` 行；lane 比 `{ratio_lane:.1f}×` vs 对数比 `{ratio_pair:.2f}×`；")
A(f"> 排序 `12.6 %` of `{budget_core:,.0f}`；c1@B7 现状 `{d_c1_b7_now:+.2f}` 分、机身 60 ns 时 `{t_c1_b7_fast:.3f} µs` / `{s_c1_b7_fast:.1f}` 分。")
A("")

text = "\n".join(sec)

with io.open(FACTS, "r", encoding="utf-8", newline="") as f:
    old = f.read()
assert "\r\n" not in old, "FACTS.md already has CRLF"
before = len(old.encode("utf-8"))
with io.open(FACTS, "a", encoding="utf-8", newline="\n") as f:
    f.write(text)
with io.open(FACTS, "rb") as f:
    raw = f.read()
crlf = raw.count(b"\r\n")
after = len(raw)
md5 = hashlib.md5(raw).hexdigest().upper()
ntxt = raw.decode("utf-8")
nlines = ntxt.count("\n") + (0 if ntxt.endswith("\n") else 1)

print("=" * 68)
print(f"FACTS.md  {before:,} B -> {after:,} B  (+{after-before:,})")
print(f"lines {nlines:,}   CRLF={crlf}   md5 {md5}")
print(f"tail 120 chars: ...{ntxt[-120:]!r}")
print("=" * 68)
assert crlf == 0
