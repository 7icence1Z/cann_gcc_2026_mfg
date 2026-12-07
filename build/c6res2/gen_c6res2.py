# -*- coding: utf-8 -*-
"""c6 191.5us 拆账 + 点集 UB 驻留判定 + m(c6) 独立估计。
只读判题读数/源码行号，全部输出写 build/c6res2/。不碰 ops/、不碰既有 build/ 脚本。"""
import hashlib
import os

OUT = os.path.dirname(os.path.abspath(__file__))

F = 1.803e9          # Hz, 判题机 AIV 主频 [读数]
T_US = 191.500       # us, c6 基线 [读数]
TBEST = 30.931       # us, c6 tbest [读数]
NCORE = 40           # [读数]
C_WALL = T_US * 1e-6 * F          # 每核实际经过的 cycle

# ---------- 价律 [读数] ----------
P_VEC = 73.0         # 每条向量 op 发射槽地板（与宽度无关）
P_GMS = 73.0         # GM 标量读
P_UBS = 7.4          # UB 标量访问
P_BAR = 1.04         # PipeBarrier<PIPE_ALL>
P_REP = 2.28         # 单 repeat（2048 lane 的 1/32）—— 只用于「窄 op 免发射费」反口径

# ---------- 形状 [反推，不是读数] ----------
N = 1960             # c6 n（n*D=3920 float 贴 UB 顶反推）
D = 2
KK = 32              # 属性表 max_num_neighbors
AL = 2048            # Tile4 点窗宽 = ceil(N/64)*64
NB_T4 = 2048         # GrdChunk<DD>::NB，无条件
NQCH = 32            # qchunk
HITS = 1.23          # 每查询命中数（SHAPE_TABLE 末列 18660/15232）

FIX = []
FIX.append(("发射/入口 t0(40)", 12.357e-6 * F, "读数", "v623/v579 三点拟合 t0(40)=t0(20)+7.267"))
FIX.append(("建 ix 表 1024 次 int64 同址 UB 写", 1024 * P_UBS, "读数+模型", "v2202 L1376-1385 `for(;e+1<NB;e+=2) ix64.SetValue`，NB=2048 ⇒ 1024 次；×7.4"))
FIX.append(("解交错掩码 2 条 Duplicate", 2 * P_VEC, "模型", "RadiusBuildDeintMask：0x55555555 / 0xAAAAAAAA 各 1 条"))
FIX.append(("点集 DMA 1 发 + 解交错 2 条 GatherMask", P_VEC + 2 * P_VEC, "读数+模型", "v2202 L1367-1368 / L1446-1449（每段重复，见 §2.3）"))

p = {}   # 每查询项
p["y 平面 2×GM 标量读"] = (2 * P_GMS, "读数+模型", "v2202 L1421-1430 `yf[0]/yf[1]`，每查询地址不同")
p["qy 2×UB 标量写"] = (2 * P_UBS, "模型", "L1429-1430 SetValue(q,...)")
p["扫描 4 条向量 op"] = (4 * P_VEC, "读数+模型", "2 条 Adds(d2,tt) + 每 2 查询 4 条 Mul/Mul/Add/CompareScalar")
p["压实 GatherMask(sel) 1 条"] = (P_VEC, "读数+模型", "L1545 GatherMask(selt,ix,mkt,nvu)")
hm = HITS * P_UBS + 0.5 * HITS * P_UBS + P_UBS   # SetValue/GetValue 各一半 + jm.SetValue
p["逐命中取池 %.2f 次" % HITS] = (hm, "模型", "L1551-1600 poolc.SetValue / sel2.GetValue，K=32 未填满")
p["段末整行装配 7 条向量 op"] = (7 * P_VEC, "读数+模型", "L1612-1636 Duplicate/GatherMask/Cast ×2 组 + Duplicate(qi)")


def solve(hits_scale=1.0, y_price=None, asm_price=None):
    """给定三个可争议价的替代值，解 nq。返回 (Cq, nq, m, fix_sum, parts)"""
    q = {}
    for k, (v, tag, why) in p.items():
        q[k] = [v, tag, why]
    if y_price is not None:
        q["y 平面 2×GM 标量读"][0] = 2 * y_price
    if asm_price is not None:
        q["段末整行装配 7 条向量 op"][0] = 7 * asm_price
    q["逐命中取池 %.2f 次" % HITS][0] = hits_scale * (HITS * P_UBS + 0.5 * HITS * P_UBS + P_UBS)
    am = (2 * P_VEC + 2 * P_VEC + 2 * P_VEC + P_VEC + 8 * P_BAR) / NQCH
    q["段级摊销（1/32）"] = [am, "模型", "解交错 2 + 尾填 2 + 落盘 2 + jm Duplicate 1 + 8 道屏障，除 32"]
    cq = sum(v[0] for v in q.values())
    fix = sum(x[1] for x in FIX)
    nq = (C_WALL - fix) / cq
    return cq, nq, nq * NCORE, fix, q


CQ, NQ, M, FIXSUM, PARTS = solve()
MUST = 14 * P_VEC                                   # 5 扫描类 + 7 装配 + 2 次 y 标量读
CEIL = 40.0 * (C_WALL - FIXSUM) / MUST              # 价律 A 下 m 的硬上界


def us(cyc):
    return cyc / F * 1e6


# ---------- 打分：四步 ----------
import math
L15 = math.log(1.5)


def score(t, tbest=TBEST):
    return 100.0 / (1.0 + math.log(t / tbest) / L15)


BASE = score(T_US)


def need(delta_single, tbest=TBEST):
    """单格要涨 delta_single 分所需的 t（四步反解）"""
    target = score(T_US, tbest) + delta_single
    lvl = 100.0 / target - 1.0
    ratio = math.exp(lvl * L15)
    return ratio * tbest


TIERS = [
    ("基线（本页口径）", T_US, "v2202 记录读数；v2474 已到 180.897，见注"),
    ("点集「核级常驻」上限", T_US * (1 - 0.0074), "本页 §3 算出的唯一「驻留」收益"),
    ("v2471 y-DMA 窗口校正后落点", T_US * (1 - 0.050), "已判：符号为正、幅度不足"),
    ("行装配 7→4 条（若可行）", T_US * (1 - 0.179), "v838 家族已判负 +8.4us ⇒ 不可行"),
    ("发炮线 +0.5 均分", need(4.0), "单格 +4 分 ⇒ 均分 +0.5"),
    ("旧账口径 −43.3%", T_US * (1 - 0.433), "AGENTS §0.2 的反解值"),
    ("−50%", T_US * 0.5, "参考档"),
]

# ---------- 行 ----------
rows = []
for name, cyc, tag, why in FIX:
    rows.append((name, cyc, tag, why))
for name in PARTS:
    cyc = PARTS[name][0] * NQ
    rows.append((name, cyc, PARTS[name][1], PARTS[name][2]))
tot = sum(r[1] for r in rows)

lines = []
A = lines.append
A("# c6 · 191.5 µs 拆账 / 点集 UB 驻留判定 / `m(c6)` 独立估计")
A("")
A("> 交付物 ①②③④⑤ 同在本页，机读表见 `c6res2_account.tsv`，生成器 `gen_c6res2.py`。")
A("> **本页没有任何一次执行**：`[读数]` = 判题机已有读数或源码字面量；`[模型]` = 本页由读数推出来的。")
A("> 血统：`ops/radius/v2202-c5-cidfold`（记录提交）与 `ops/radius/v2474-t4tab`（当前最快 c6）。")
A("")
A("---")
A("")
A("## 0 五句话")
A("")
A("1. **`8 632 cycle/核` 是单位错**：`191.5 µs × 1.803 GHz = %s cycle` 就是**每核**经过的周期数（40 核并发跑满这 191.5 µs）；" % f"{C_WALL:,.1f}".replace(",", " "))
A("   `÷40` 之后得到的 `%s` 不是任何物理量。本页两个单位列都给，**所有单价必须对 `%s` 比，不能对 `%s` 比**。" % (f"{C_WALL/40:,.1f}".replace(",", " "), f"{C_WALL:,.0f}".replace(",", " "), f"{C_WALL/40:,.0f}".replace(",", " ")))
A("2. **c6 点集早已整份驻留 UB**（按 32 查询一段的粒度），容量占 8.3 %：「整体搬进 UB」**不是杠杆**，")
A("   把「段级驻留」升级成「核级一次」的**上限是 %.4f µs（%.2f %%）**。" % (T_US * 0.0074, 0.74))
A("3. 191.5 µs 的最大一项是 **段末整行装配：7 条 32-lane 向量 op = %s cycle/查询 = %.2f µs = %.2f %%**，"
  % (f"{7*P_VEC:.0f}", us(7 * P_VEC * NQ), 7 * P_VEC * NQ / C_WALL * 100))
A("   不是扫描。扫描（含压实）只占 %.2f %%。" % ((4 * P_VEC + P_VEC) / CQ * (1 - FIXSUM / C_WALL) * 100))
A("4. **`m(c6)` 独立估计 = %.2f×10⁴**（价律全信），误差带 `[%.2f, %.2f]×10⁴`，同口径硬上界 %.2f×10⁴；"
  % (M / 1e4, M / 1e4, 12754 / 1e4, CEIL / 1e4))
A("   团队沿用的 `15 232` **高于该带**，它不是量出来的（§4 说明它需要什么额外假设才成立）。")
A("5. **建议：c6 单发无路。** 三条理由逐条可查（§5），现存未闭项加起来 ≤ 3 %%，而发炮线要 −%.1f %%。"
  % ((1 - need(4.0) / T_US) * 100))
A("")
A("---")
A("")
A("## 1 交付物① · c6 在 `radius()` 里的真身路径")
A("")
A("### 1.1 `v2202` 与 `v2474` 的 c6 路由**逐字节相同**（不是「不同，立刻报告」那种情况）")
A("")
A("- 路由块：`v2202` L3332-3370 / `v2474` L3502-3540，**行偏移恒 170**，谓词逐字相同；")
A("- host：两包 `op_host/radius.cpp` md5 都是 `3a9117f4cbec71b55c9dc38203abcd38`（22 801 B）⇒ **tiling key 同源**；")
A("- 两包唯一差异在 `RadiusTile4Scan` 内部：建表 1024 次 `SetValue` → 8 次 `SetValue`+8 条 `Adds`（v2474 L1386-1405）。")
A("")
A("### 1.2 路径表（c6 = `D=2 / fp32 / !seg / bx=by=1`）")
A("")
A("| 顺序 | 臂 | v2202 行号 | 进入条件（c6 视角） | c6 是否进 | 本臂 `NB/al/as/Tb` |")
A("|---|---|---|---|---|---|")
A("| 1 | `RadiusSmallDirect` | L3336-3338 | **模板参数 `SMALL_US`**（L3332 签名，编译期） | **否**：c6 是 ms 格，host 给 `SMALL_US=0` ⇒ 这一臂在 c6 的 TU 里**根本没编译**（`if constexpr`） | — |")
A("| 2 | `RadiusQueryCells` | L3339-3344 | `!SMALL_US ∧ bx==1 ∧ by==1 ∧ armWorth` | **否（算术可证）**：`armWorth = n·0.109125 − 1400 − n·128/m`；`n<8192 ⇒ n·0.109125 < 894 < 1400` ⇒ **对任何 `m` 恒假**（与 `k` 无关） | — |")
A("| 3 | `RadiusUbDirect` | L3346-3348 | `!SMALL_US ∧(!USE_CSR ∨(!FP16 ∧ DD=2))` ∧ 内部 7 道门 | **否**：c6 满足外层，但内层要求 `kk∈[1,32] ∧ (kk&7)≠0`；§1.3 的 A/B 反推出 `k%8==0` ⇒ 内层拒 | `alN=2048`, `CH=4096`, `GRP=16`, `kpad=32` |")
A("| 4 | `RadiusRunSegVec` | L3349-3350 | `seg ∧ bx>1` | **否**（c6 `!seg`） | — |")
A("| 5 | **`RadiusTile4Scan<2,false>`** | **L3355** | `!FP16 ∧(!seg ∨ bx==1) ∧ n≥256` ∧ 12 道门 | **是** | **`NB=2048`, `al=2048`, `as=8 B`, `Tb=2`**（L1476 `tbMax=min(tbc,2)`, `tbc=4096/al=2`）, `nvu=1960`, `nblk=1`, `qchunk=32`, `PST=32`, `MST=32`, `cnslot=1024`, `wEnd≈130 176 B`（v2335 血统读数，占 188 KiB 的 66 %） |")
A("| 6 | `RadiusGridScan<2,false>` | L3357 | 同一 `if` 内、Tile4 返回 false 才到 | 否（Tile4 的 fallback） | `NB=512`（L822：`DD==2 ∧ !FP16 ∧ k<64`）|")
A("| 7 | `RadiusVecGateScan` | L3358 | 同上 | 否 | — |")
A("")
A("符号定义（c6 上算出来的值）：`NB` = 每核点缓冲的块长（`GrdChunk`）；`al` = 一块覆盖的 lane 数 = `ceil(n/64)·64` = **2 048**；")
A("`as` = 交错平面地址步长 = `DD·4` = **8 B**（同一对 (x,y) 相邻）；`Tb` = 一条查询最多吃几块 = `min(tbc,2)` = **2**（`tbc = 4096/al = 2`）。")
A("")
A("### 1.3 为什么敢钉 Tile4：一条判题 A/B 的「只有这两格动了」")
A("")
A("`v2474-t4tab` 只改 `RadiusTile4Scan` 里的建表，判题读数（sid `6b129fff85ad43bbe0202869`）：")
A("")
A("| 格 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 |")
A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
A("| 对基线 `v2335` | +6.6 % | +4.7 % | **−4.4 %** | −1.2 % | −1.4 % | **−3.8 %** | +2.2 % | +2.7 % |")
A("")
A("- `RadiusTile4Scan` 被 `if constexpr (!USE_CSR)` 包着（L3354/L3363）⇒ c4/c5（`USE_CSR=1`）**编译期就没有这个函数**，改动对它们只可能通过体积/布局产生间接效应。")
A("- µs 四格虽然也是 `USE_CSR=0`，但它们在 L3336 先试 `RadiusSmallDirect`；**若它们也执行 Tile4，这一发就该跟着变快，读数却是 +2.2~+6.6 %（变慢）** ⇒ 它们没走 Tile4。")
A("- 于是「会执行到 Tile4」的格只剩 c3 与 c6，而判题结果**恰好只有这两格显著下降**（−4.4 % / −3.8 %）。")
A("- 该 A/B 的机制（1024 次 `SetValue`）**只存在于 `RadiusTile4Scan` 里** ⇒ c6 若不在 Tile4，读数应当是「0 变化」，且同一发窗口是**正**的 ⇒ c6 的 −3.8 % **逆向**于窗口，不能用漂移解释。")
A("- 交叉排除：`v2467-nb4k-c3` 只改 `RadiusGridScan` 的 `NB`（2048→4096），c6 读数 +1.02 %（窗口量级）⇒ **c6 不在 GridScan**。")
A("- **顺带钉住 `k mod 8`**：UbDirect 的内层门要求 `(kk & 7) != 0`。c6 既然走 Tile4，就有 `k ∈ {8,16,24,32}`；")
A("  加上属性表 `max_num_neighbors=32` ⇒ `k = 32`。这条是 A/B 推出来的，**比属性表独立**。")
A("")
A("### 1.4 三条必须纠正的前提")
A("")
A("1. **`NB = 512` 那档与 c6 无关。** 512 在 `RadiusGridScan` 的局部 `NB`（v2202 L822）。c6 所在 Tile4 取")
A("   `GrdChunk<DD>::NB = 2048`（v2202 L1272／v2474 L1272），**无条件、与 `k` 无关**；c6 上 `al=2048`, `nblk=1`, `12 段/核`。")
A("2. **「cells 臂 return、`RadiusGridScan` 从不进 ⇒ c6 命中行写为 0」是旧 host 路由。** 那一发（`v1710-idrow2`）")
A("   跑的是 `CELLS=40 / GRID=0` 的 host，ms 四格被**强制**送进 cells。现行 `armWorth` 对 c6 恒假（上面算术），")
A("   **不是**「c6 走 cells」，而是「c6 连 cells 的资格都没有」。行写为 0 的结论仍然对，理由不同。")
A("3. **「每核 `packet+slab = 4096 float` 已贴顶」不是 c6 的机制。** 那句来自 `v1702-bd20all`（cells 臂时代，")
A("   `blockDim 40→20` 时 c6 RE）；Tile4 没有 `packet/slab`，它的点集缓冲是 `oRAW = NB·DD·4 = 16 384 B`（v2474 L1311）。")
A("   c6 每核的工作集是 `n·D = 3 920 float`（整份点集），**不是 `n/40` 分片**——见 §3。")
A("")
A("---")
A("")
A("## 2 交付物② · 每核预算分解（`%s cycle`，不是 8 632）" % f"{C_WALL:,.0f}".replace(",", " "))
A("")
A("### 2.1 两个单位列")
A("")
A("| 项 | cycle/核（真实） | µs | 占 191.5 µs | ÷40 归一列（你原式） | 证据 |")
A("|---|---:|---:|---:|---:|---|")
for name, cyc, tag, why in rows:
    A("| %s `[%s]` | %.1f | %.3f | %.2f %% | %.1f | %s |"
      % (name, tag, cyc, us(cyc), cyc / C_WALL * 100, cyc / 40, why))
A("| **合计** | **%.1f** | **%.3f** | **100.00 %%** | **%.1f** | 由 `nq = %.2f/核` 闭合 |"
  % (tot, us(tot), tot / 40, NQ))
A("")
A("**闭合方式**：固定项（发射+建表+掩码+点 DMA）= `%.1f cycle`（%.2f %%）；其余 `%.1f cycle` 由 `nq` 条查询按上表单价摊掉 ⇒ "
  % (FIXSUM, FIXSUM / C_WALL * 100, C_WALL - FIXSUM))
A("`nq = %.2f/核`，`C_query = %.1f cycle`，`m = 40·nq = %.0f`。**残差 %.1f cycle（%.4f µs）**，来自取整。"
  % (NQ, CQ, M, tot - C_WALL, us(tot - C_WALL)))
A("")
A("### 2.2 把 8 632 拆开（按你要求的单位，逐项给）")
A("")
A("`8 631.9 = 557.0(发射) + 189.4(建表) + 3.6(掩码) + 5.5(点 DMA) + 1070.6(y 标量读) + 108.5(qy) + 2141.3(扫描) + 535.3(压实) + 154.4(命中) + 3747.2(行装配) + 119.0(摊销)`")
A("")
A("括号里是 ÷40 后的数 —— 它**只能当「占全机报价的 1/40 份额」读**，不能跟 73/7.4/15.5 这些单价直接比。")
A("把它当「每核每查询的预算」用，会让每个单价虚高 40 倍，这正是本页要纠的那一处。")
A("")
A("### 2.3 这张账对不上时的处置（必须写明）")
A("")
A("- 本表**能闭合**，但闭合的前提是 `m` 由账反解（`nq=%.2f`），而 `m(c6)` 从未被量过（AGENTS §0.3）。" % NQ)
A("- 若判题机实际 `m = 15 232`（团队沿用值），则 `C_query` 只能是 `%.1f`，比本表低 `%.1f`（%.1f %%）。" % ((C_WALL - FIXSUM) / 380.8, CQ - (C_WALL - FIXSUM) / 380.8, (1 - (C_WALL - FIXSUM) / 380.8 / CQ) * 100))
A("  此时**至少有 2 组单价必须更低**：y 的 2 次 GM 标量读（146）与 7 条 32-lane 装配 op（511）。")
A("  这两组恰好是 v2471 判过的那组（y）和 v838 判过的那组（窄 op 装配）⇒ **缺口不是新信息，是这两条老账的价**。")
A("- 单价、行号、`n/NB/al` 都在表里，任何一条被推翻，整表按「该项 ÷ 新价」重算，别只挑一项改。")
A("")
A("---")
A("")
A("## 3 交付物③ · 点集是否已全驻留 UB")
A("")
A("### 3.1 容量：是")
A("")
A("`n·D = 3 920 float = 15 680 B`，Tile4 的点缓冲 `oRAW = NB·DD·4 = 16 384 B`，UB 自限 `188 KiB = 192 512 B`，")
A("`wEnd = 130 176 B`（66.4 %）。即便 `n` 顶到 8191，点集也只有 `16 382 float = 64 KB`，**放得下**。")
A("")
A("### 3.2 机制：已是事实，只差「跨段复用」")
A("")
A("- Tile4 每段（32 条查询）在段首把**全量** `x` 搬进 `oRAW`（v2474 L1375-1381，`pvalid·DD` float），段内 32 条查询反复扫同一块，")
A("  再在段首解交错成 `c0/c1` 两个平面（L1469/1472 两条 `GatherMask`）。⇒ **段内 100 % 驻留**。")
A("- 跨段：循环体是 `for qoff(12段){ for nbase(1块){ 搬 x；解交错；扫 32 条查询 } }` ⇒ 同一份点集每核被**重搬 11 次**、")
A("  重解交错 11 次。")
A("- 「搬进 UB 能省多少」= 11×(1 发 DMA %s + 2 条 GatherMask %s) + 段级屏障 ≈ **%.0f cycle/核 = %.3f µs = %.2f %%**。"
  % (P_VEC, 2 * P_VEC, 11 * (P_VEC + 2 * P_VEC) + 40, us(11 * (P_VEC + 2 * P_VEC) + 40), 11 * (P_VEC + 2 * P_VEC) + 40 / C_WALL * 100 if False else (11 * (P_VEC + 2 * P_VEC) + 40) / C_WALL * 100))
A("  按带宽口径（`15 680 B / 231.5 B/cycle`）更低：11 次 ≈ 745 cycle = 0.22 %。**两种口径都 <1 %。**")
A("")
A("### 3.3 判定")
A("")
A("**「点集已全量驻留 UB」为真（段粒度）⇒ 「把点集整体搬进 UB」这条杠杆作废。**")
A("而且它的物理上限 `0.74 %` 是「重搬/重解交错」的省，**一条 lane 都省不掉**：扫描仍然要碰 `n·D = 3 920` 条 lane，")
A("`n=1960 < al=2048` ⇒ 任何预筛**连一个 block 都跳不掉**（§5 理由②）。")
A("")
A("### 3.4 这条结论的证伪条件（要写死）")
A("")
A("- 若 `n ≥ 4096`（`n` 只是反推，不是读数），`csr_shaped` 会把 c6 送进 `RadiusGlobalCSR`，本页 §1/§3 全废。")
A("  但 `v2474` 的 A/B（§1.3）指向 Tile4，而 Tile4 只在 `USE_CSR=0` 时被编译 ⇒ `n<4096`。**两条证据互相锁死。**")
A("- 若 `k(c6) % 8 ≠ 0`（即 `k∈[9,31]` 非 8 倍数），c6 会先被 `RadiusUbDirect` 拿走。UbDirect 的点集驻留**更强**")
A("  （`c0/c1` 一次搬、全程复用，`m` 条查询共用一个缓冲），但它没有那 7 条行装配 op、也没有 1024 次建表 ⇒")
A("  **与 v2474 的 −3.8 % 矛盾**，故取 Tile4。两条路都驻留 ⇒ **结论对 `k` 不敏感**。")
A("- **隐含假设 `ignore_same_index = false`**（属性表 c6 那列为 0）。若它为真，`RadiusUbDirect` 与 `RadiusTile4Scan` **都**有 `!ignSame` 门 ⇒")
A("  c6 会掉到 `RadiusGridScan`（`NB=512`），则 §2 的整张账、§3 的驻留结论全部作废。这是本页最需要一枚读数钉住的假设；")
A("  现有反证只有 `v2467`（改 GridScan 的 `NB`，c6 +1.02 %）+`v2474`（改 Tile4，c6 −3.8 %）两条 A/B。")
A("")
A("---")
A("")
A("## 4 交付物④ · `m(c6)` 独立估计")
A("")
A("做法：由 §2 的拆账反解 `nq`，再 `×40`。**这是估计，不是读数**（AGENTS §0.3：`m(c4/c5/c6)` 未测）。")
A("")
A("| 口径 | 可争议的价 | `C_query` | `nq/核` | `m = 40·nq` |")
A("|---|---|---:|---:|---:|")
A("| **A 价律全信**（本页主口径） | 窄 op 与宽 op 同价 73；y=2×73 | **%.1f** | **%.1f** | **%.0f** |" % (CQ, NQ, M))
cq_b, nq_b, m_b, _, _ = solve(y_price=30.0)
cq_c, nq_c, m_c, _, _ = solve(y_price=30.0, asm_price=P_REP)
cq_a2, nq_a2, m_a2, _, _ = solve(asm_price=P_REP)
A("| B 只让 y 免发射费 | y 顺序读命中行缓冲 ⇒ 30 | %.1f | %.1f | %.0f |" % (cq_b, nq_b, m_b))
A("| C 再让 7 条装配 op 免发射费 | 装配 op 按 repeat 计 2.28 | %.1f | %.1f | %.0f |" % (cq_c, nq_c, m_c))
A("| D 只让装配 op 免发射费 | y 仍 146 | %.1f | %.1f | %.0f |" % (cq_a2, nq_a2, m_a2))
A("")
A("⚠️ C/D 两档**不是 `m` 的估计**，而是「价律对窄 op 失效」时的反事实：那一档一旦成立，§2 里 43 % 的装配行就只剩 16 cycle，")
A("本页 §5 的排序全部重写。把它们列出来是为了把「价律」这个依赖显式化，不是给 `m` 放宽误差带。")
A("")
A("**取用**：`m(c6) = %.2f×10⁴`（口径 A）。误差带 **`[%.2f, %.2f]×10⁴`**（A/B 两种 y 价之差），"
  % (M / 1e4, M / 1e4, m_b / 1e4))
A("同口径（y=2×73）下的硬上界 **`%.2f×10⁴`** —— B 的 `%.2f` 略高于它，只因 B 把 y 降到 30 而公式里 y 仍按 73 计，两者不矛盾。"
  % (CEIL / 1e4, m_b / 1e4))
A("")
A("硬上界只依赖「每查询**必须有**的 14 条 op」，不依赖任何其余项的最优性：")
A("")
A("`must = 5 条扫描类 op×73 + 7 条装配 op×73 + 2 次 y 标量读×73 = %.0f cycle/查询`" % MUST)
A("⇒ `nq ≤ (%.0f − %.0f)/%.0f = %.1f` ⇒ `m ≤ %.0f`。" % (C_WALL, FIXSUM, MUST, (C_WALL - FIXSUM) / MUST, CEIL))
A("")
A("**与团队沿用值 `15 232` 的关系**：它高于 A/B 两档，要求 `C_query ≤ %.1f` —— 比 A 低 `%.1f` cycle。"
  % ((C_WALL - FIXSUM) / 380.8, CQ - (C_WALL - FIXSUM) / 380.8))
A("把 y 全免（−%.0f）还不够，还要再免掉约 `%.1f` 条 73-cycle op。⇒ **`15 232` 不是「量出来的」，它需要「y 免 + 约 2 条窄 op 免」的混合口径。**"
  % (2 * P_GMS - 2 * 30.0, (CQ - (C_WALL - FIXSUM) / 380.8 - (2 * P_GMS - 2 * 30.0)) / P_VEC))
A("**依赖假设**：① 每核 `nq = m/40` 均分（本地门在**指定的** `m=15232` 形状上验过 `Σnq=m`，那是循环论证）；")
A("② 每查询命中数 `1.23`（来自 `SHAPE_TABLE` 末列，非读数）；③ `n=1960`（反推）。")
A("")
A("⇒ **本节的可用结论**：`m ≤ %.2f×10⁴`（价律 A）是硬的；`15 232` 不是硬数，只与「y 免 + 约 2 条窄 op 免」相容。"
  % (CEIL / 1e4))
A("**副产品**：若实测 `m > %.2f×10⁴`，则「窄 op 收 73 发射地板」这条价律在 c6 上**被判假**，§2 里 43 %% 那行随之作废。"
  % (CEIL / 1e4))
A("")
A("---")
A("")
A("## 5 交付物⑤ · 建议")
A("")
A("### 5.1 结论：**c6 单发无路**")
A("")
A("三条理由，每条都可单独查：")
A("")
A("**① 43.4 % 的那行是 `v838` 家族，已判负。** 段末整行装配要按序排出 `(i, id)` 对，就得付「逐命中向量化取出」的那几条 op；")
A("`v838` 的「预填 −1 + 常量长度 `DataCopyPad`」正是这个形态，c4 判题 **+8.4 µs**（AGENTS §0.7(d)/§0.8 第 1 条）。")
A("把它从 7 条压到 4 条（预填整段 + 用 `Adds` 现造 `qi` 常量表 + `count=pos` 的 `Cast`）在本页账上值 −17.9 %，")
A("但那条负读数说明**这个形态在真机上不兑现**；而同族不许再发。")
A("")
A("**② 扫描那 34 % 是「跳不掉的 op 数」，不是「点太多」。** `n=1960 < al=2048` ⇒ 每条查询只覆盖 **1 个 block**。")
A("在 `max(73, bytes/231.5)` 的价律下，扫 1960 个点和扫 200 个点**都是 73 cycle/op**，")
A("⇒ 任何预筛/空间索引对 c6 的收益**恒等于「能不能把 op 数从 5 降到 4」**，与剪枝率无关。")
A("这条比「三次实现都失败」更硬：**它说明空间索引整族对 c6 结构性无效**，不是实现没写好。")
A("")
A("**③ 12.4 % 的 y 路已经判过了。** `v2471-c6ydma`（唯一变量 = 每段 1 发 DMA 换掉每查询 2 次 GM 标量读）判题 `c6 = 186.677`，")
A("对基线 188.027 是 **−0.72 %**，落进它自己预登记的「反证 / 符号为正幅度不足」档（`≥185` 或 ≤2 %）。")
A("同发的 c3（fp16 分支未动）是 `66.527` vs 基线 `63.763` = **+4.3 %** —— 若拿它当窗口尺，y 路的真实兑现约 **−5 %**，")
A("即模型值 146 cycle 的 1/3。**两种读法都远低于发炮线，且不许同族再发。**")
A("")
A("### 5.2 现存「未闭」项的总和")
A("")
A("| 项 | 上限 | 状态 |")
A("|---|---:|---|")
A("| 点集核级常驻（§3） | −0.74 % | 本页算的新上限，**唯一真正未闭的一条** |")
A("| 建表（1024 次 SetValue） | −2.2 % | `v2474` 已取走 |")
A("| y 路 | −12 %（模型）/ −5 %（窗口校后） | `v2471` 已取 |")
A("| 行装配 7→4 | −17.9 %（模型） | `v838` 家族已判负 |")
A("| 扫描/预筛 | ≤ −34 %（且只在能减 op 数时） | 单 block ⇒ 结构性 0 |")
A("| **合计（不含已判负项）** | **≤ −3 %** | ⇒ 均分 `+0.04`，离 `+0.5` 差一个数量级 |")
A("")
A("### 5.3 四步打分表（比值 → `÷0.405465` → `+1` → `100÷`，再减基线）")
A("")
A("基线 `191.500 µs` ⇒ 单格 **%.3f** 分（`tbest = %.3f`）。" % (BASE, TBEST))
A("⚠️ 你给的 `18.409` 对应 `tbest = 31.74`（反解）；下面 `Δ` 列与 `tbest` 取哪套几乎无关，绝对值差 1.2 %，别混用。")
A("")
A("| 档 | t (µs) | 比值 `t/tbest` | `÷0.405465` | `+1` | 单格分 | Δ单格 | **Δ均分（÷8）** | 状态 |")
A("|---|---:|---:|---:|---:|---:|---:|---:|---|")
for name, t, note in TIERS:
    r = t / TBEST
    l1 = math.log(r)
    l2 = l1 / L15
    l3 = l2 + 1.0
    s = 100.0 / l3
    A("| %s | %.3f | %.4f | %.4f | %.4f | %.3f | %+.3f | **%+.3f** | %s |"
      % (name, t, r, l2, l3, s, s - BASE, (s - BASE) / 8.0, note))
A("")
A("**发炮线 = 单格 `+4.000` 分 = 均分 `+0.500` ⇒ c6 必须 −%.2f %%（到 `%.2f µs`）。**" % ((1 - need(4.0) / T_US) * 100, need(4.0)))
A("c6 现存未闭项上限 −3 %% ⇒ 差 **%.1f 倍**。这不是「再想想别的旋钮」能补的，是要换算法族。" % (((1 - need(4.0) / T_US) * 100) / 3.0))
A("")
A("### 5.4 一条可执行的动作（不是发炮）")
A("")
A("**把 c6 从「待办」改成「记账」**：本页 §5.2 那张表就是它的闭线理由。若 lead 仍要给 c6 派活，只有两件事**有信息价值**、且都不该占提速额度：")
A("")
A("1. 量 `m(c6)`（一发 `Σnq` 打印或 shell 计数）：能把 §4 的口径 A/B/C 三选一钉死，并顺带判掉「窄 op 73 发射地板」这条价律；")
A("   它决定的是**全仓所有格**的记账，不只 c6。");
A("2. 量 `k(c6)`（属性打印）：能判 c6 到底在 Tile4 还是 UbDirect；若在 UbDirect，§5.2 里「行装配」那 43 % 换成「2 发 `DataCopyPad`/查询」，")
A("   结论**不变**（都在 v838/v372 的已闭区内），但 `m` 的估计会变。")
A("")
A("两条都是**仪器**，不是弹形。若必须给一个弹形：**没有**。")
A("")
A("---")
A("")
A("## 6 复现与自检")
A("")
A("```")
A("python -B build\\c6res2\\gen_c6res2.py")
A("```")
A("")
A("- 生成器只读：`ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp`（md5 `9aa1f389486ca725695c75c85960a07e`）、")
A("  `ops/radius/v2474-t4tab/op_kernel/radius.cpp`（md5 `32694787deb8caa92c9d4a453742e316`）、两包 `NOTES.md`。")
A("- 不写 `ops/`、不改 `build/` 既有脚本；本目录以外零写入。")
A("")
A("## 7 我可能错在哪")
A("")
A("1. **`n=1960` 是反推**（`n·D` 贴 4096 float 顶）。若 `n` 真在 `[4096,8192)`，c6 走 CSR，本页 §1/§3/§5 全废。")
A("2. **`m` 由本页账反解** ⇒ 「闭合」是自洽不是验证（AGENTS §0.7(c)：「反解出的乘数对自己的假设永远有效」）。")
A("3. **43 % 那行吃满 73 发射地板**：若真机对 ≤32-lane op 按宽度计价（2.28/repeat），该行塌到 16 cycle，")
A("   届时最大项变成扫描（`%.1f`），本页 §5 的排序要重写。" % (4 * P_VEC))
A("4. **`v2474` 的 −3.8 % 我只用了「机制只在该函数里」这一条推理**，没排除「c6 恰好同窗口漂移」。")
A("   同发六格中四格变慢 2~7 % 是对「漂移」的反证，但不是零风险；`v2471` 的 c3 +4.3 % 也说明窗口尺不干净。")
A("")

md = "\n".join(lines) + "\n"
mdp = os.path.join(OUT, "C6_RESIDENCY_VERDICT.md")
with open(mdp, "w", encoding="utf-8", newline="\n") as f:
    f.write(md)

# ---- 机读表 ----
tsv = ["item\tcycles_per_core\tus\tpct_of_191.5\tper_40\ttag\tevidence"]
for name, cyc, tag, why in rows:
    tsv.append("%s\t%.2f\t%.4f\t%.4f\t%.2f\t%s\t%s" % (name, cyc, us(cyc), cyc / C_WALL * 100, cyc / 40, tag, why))
tsv.append("TOTAL\t%.2f\t%.4f\t100.0000\t%.2f\t-\t-\n" % (tot, us(tot), tot / 40))
tsp = os.path.join(OUT, "c6res2_account.tsv")
with open(tsp, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(tsv))

# ---- 自检 ----
def check(path):
    b = open(path, "rb").read()
    s = b.decode("utf-8")
    crlf = b.count(b"\r\n")
    cr = b.count(b"\r") - crlf
    ctrl = [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
    rep = s.count("\ufffd")
    print("%-28s %7d B  %4d 行  md5=%s  crlf=%d  bare_cr=%d  ctrl=%d  U+FFFD=%d"
          % (os.path.basename(path), len(b), s.count("\n"), hashlib.md5(b).hexdigest(), crlf, cr, len(ctrl), rep))


print("C_WALL=%.1f  C_query=%.1f  nq=%.2f  m=%.0f  FIX=%.1f  tot=%.1f" % (C_WALL, CQ, NQ, M, FIXSUM, tot))
print("base_score=%.4f  need160=%.3f us  (-%.2f%%)" % (BASE, need(4.0), (1 - need(4.0) / T_US) * 100))
print("m_A=%.0f m_B=%.0f m_C=%.0f m_D=%.0f  hard_ceiling=%.0f" % (M, m_b, m_c, m_a2, CEIL))
check(mdp)
check(tsp)
