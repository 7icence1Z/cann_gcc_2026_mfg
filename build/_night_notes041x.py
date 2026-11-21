# -*- coding: utf-8 -*-
"""04:1x 补记：攒批在稠密臂上永远是关的（两条闸都关），以及每查询成本模型。

两件事都只写文档，不动任何包。
"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(REPO, *a)
R = lambda p: io.open(p, encoding="utf-8").read()
W = lambda p, s: io.open(p, "w", encoding="utf-8", newline="").write(s)

# ---------------------------------------------------------------- §14 攒批两条闸
p = P("build", "research", "armmap", "REPORT.md")
s = R(p)
assert "## 14." not in s
s += """

## 14. 2026-11-22 04:1x —— **稠密臂的"攒批写端"从来没打开过**，而且是两条闸各自关着

`RadiusPut2`（L973）只有两条路：

```cpp
if (sk.burst) { sk.Put(s, vi, vj); return; }                 // 攒进 UB，最后几次 DataCopyPad
RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);            // 逐槽：o0[s]=vi / o1[s]=vj 两次 GM 标量写
```

`sk.burst` 由 `RadiusGridScan` 每 chunk 算一次（L1152）：

```cpp
bool bs = wOK
       && (nslot <= (int64_t)WSLOT)                          // ← 闸 A
       && (a0 <= sbase) && (b0 >= sbase + nslot) && (a1 <= sbase) && (b1 >= sbase + nslot)
       && (((sbase * 8) & 31) == 0) && (((nslot * 8) & 31) == 0)
       && ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
```

**两条闸在今天的布局下都是关的：**

| 闸 | 定义 | 现状 | 结论 |
|---|---|---|---|
| A `nslot <= WSLOT` | `nslot = nq * kk`，`nq <= GRID_QMAX = 512`（L893），`WSLOT = 4096` | `kk = 8` 时 `512*8 = 4096` 才刚好；**`kk >= 12` 恒 false** | **K≥12 的格子永远逐槽标量写** |
| B `wOK` | `wEnd = ((ubEnd+63)&~63) + 2*WSLOT*8 <= 188 KB` | `ubEnd = 164608` ⇒ `wEnd = 230144` ⇒ **false** | 连 `kk <= 8` 的格子也关 |

⇒ **本夜所有格子（c1–c8）的写端都是"每槽两次 GM 标量 store"**，`sk.burst` 三年来一直是 false。
v372-burstsink（历史最高 25.48）能赢，是因为那个时代的布局 `ubEnd` 小得多、两闸都开。

**这解释了为什么"写端族"后来全部读不出东西**：我们后来一直在**关着的写端**上改参数
（v381/v382/v383/v384 都在改 buffer 宽度/尾段/`DataCopyPad` 形状），而闸从来没开过。

**如果要重开，先把账算清楚**（`WSLOT` 是 int64 双行 ⇒ 一个槽 16 B）：
`ubEnd` 164608 ⇒ 可用余量 `188*1024 - 164608 = 27904 B` ⇒ `WSLOT <= 872`。
再叠加闸 A：`nq * kk <= 872`，`nq <= 512` ⇒ **只有 `kk = 4` 的格子能开**。
⇒ 想真正用上攒批，必须**改攒批的粒度**（从"每 chunk"降到"每查询"），
每查询 `kk` 个槽 = `kk*16 B`，`kk <= 512` 时 ≈ 8 KB，完全放得下 —— 这是一条真设计，不是调参。
但注意：逐槽标量写换成 `DataCopyPad` 后，`row0` 全是 `i`、`row1` 是散点号，
**必须先在 UB 里把这两行拼出来**（Duplicate + Gather 成 int64），
而 int64 的向量通路本仓**从未上过真机**（AGENTS：int64 向量填充/`Cast` 一律别碰）⇒ 风险高、不是今晚的事。

## 15. 每查询成本模型（把读数反解成一张账单，供明天排期用）

设 `GRID_QMAX = 512`、`NB = 2048`（c4/c5）/`512`（c6，v425 派发：`DD==2 && !FP16 && k<64`）。
`c4 = 1343 µs`、`c5 = 936`、`c6 = 457`。

每核成本 ≈ `chunks × blocks × nq × C`，其中 `chunks = ceil(m_per_core / 512)`。
把 `C`（每（块，查询）成本）按代码逐项列出来：

| 项 | 指令 | 量级（64 lane/cycle，2048 lane） |
|---|---|---|
| 向量数学 `Adds/Mul` ×5（DD=2）或 ×8（DD=3） | 5~8 条 | 160~256 cyc |
| `CompareScalar` | 1 条 | ~32 cyc |
| `PipeBarrier<PIPE_V>` | — | ~10 cyc |
| `GatherMask` + 出参 `selv` | 1 条 | ~100 cyc（含 V→S 写回） |
| `PipeBarrier<PIPE_ALL>`（v522 打的就是这条） | — | 50~150 cyc |
| 命中抽取 `sel.GetValue(r)` + `RadiusPut` ×2 GM store | 每命中 ~40 cyc | 命中数 × 40 |

⇒ 单 (块,查询) 的成本里**没有一项占绝对多数**，所以 c4/c5/c6 **不存在"再砍一刀就翻倍"的微观动作**。
反解 `c4: 1343 µs = 2.55e6 cyc`，若 `chunks=2`、`blocks=3` ⇒ `C ≈ 830 cyc`，与上表加总（~575~700）同量级 ✓。

## 16. 结论：稠密三格只能靠"少算点对"

`c4` 的 `tbest = 103.9 µs` ⇒ 197k cyc。即便按本仓宣称的 roofline 0.156 cyc/点对，
榜首也只可能处理了 ~1.3e6 个点对，而我们处理 ~1.6e7 ⇒ **榜首少算了 13 倍的点对**。
微观优化（屏障/预取/旗标）最多拿 10~20%，**拿不到 13 倍**。

⇒ **明天的主线只能是索引（少算点对），而且必须避开已封的两个坑**：
① `RadiusBucketScan`（F2）的"归并"实测零效果（v518）；② 按 `NB=2048` 块建 AABB 的跳过率恒 0.000
（一块 2048 个点铺满整个定义域 ⇒ AABB 必然与查询盒相交）。
⇒ 唯一的形态是**小桶**（每桶 16~64 点）+ **每查询只扫相交桶**。这条线要动数据布局，
一晚上做不完，但它是唯一有 10 倍量级空间的方向，必须记在最前面。
"""
W(p, s)
print("armmap §14-16 appended")

# ---------------------------------------------------------------- 明日前线
p2 = P("build", "research", "night", "NEXT_DAY.md")
if not os.path.isdir(os.path.dirname(p2)):
    os.makedirs(os.path.dirname(p2), exist_ok=True)
W(p2, """# 天亮之后的第一梯队（2026-11-22 04:1x 立）

## 0. 今晚买到的四条硬事实

1. **两个门控臂是死代码**（`RadiusVecGateScan` / `RadiusVecGateScanHalf`）：`RadiusGridScan` 只在
   `ubEnd > 188 KB` 时 `return false`，实测 164608 B ⇒ 恒返回 true。见 `build/research/armmap/REPORT.md` §13。
   ⇒ 连带作废 v519 的两条"定律"、撤发 v521-pipe、撤销"c8 走 Half 臂"的反推。
2. **造表被定价**：单表项 ≈ **17 ns**（v520 把建表跑两遍：c6 +34.92 µs = +8.3%、c4 +11.59、c5 +8.15、c3 +4.69，
   c1 只 +1.43）⇒ 建表在 c6 上值 7.6%，但**所有便宜的减法都已封**（向量原语放在那个位置 4 次 RE）。
3. **攒批写端从来没开过**：`nslot = nq*kk <= WSLOT=4096`（`nq <= 512` ⇒ 只有 `kk<=8` 能过）**且**
   `wOK`（`wEnd = 230144 > 188 KB`）也 false ⇒ 本夜 8 个格子全部是**逐槽两次 GM 标量 store**。
   见 §14。要在真机上看到攒批，必须把粒度从"每 chunk"降到"每查询"。
4. **稠密三格的微观空间已耗尽**：每（块,查询）成本 830 cyc，账单里没有单项占多数；v522 打全排空、
   v523 打块 DMA 预取，都是 10~20% 量级的动作。**c4 与 tbest 差 13 倍 ⇒ 只能少算点对。**

## 1. 第一梯队：小桶索引（唯一有 10 倍空间的方向）

- 现状：`RadiusBucketScan`（F2）的"归并"零效果（v518）；按 `NB=2048` 块建 AABB 跳过率恒 0.000。
  **两条都不是"索引没用"，而是"桶太大 ⇒ AABB 必然相交"。**
- 目标形态：每桶 16~64 点、桶按 `x0` 单轴排序或用 1 个 `x0` 前缀最大/最小做第一层剪枝，
  **每查询只扫与 `[y0-r, y0+r]` 相交的桶**；命中桶仍走现有的 `GatherMask` 压实。
- 必须先回答的问题（本地就能答，不需要真机）：c4/c5/c6 的 `r` 相对定义域有多大？
  如果 `2r` 覆盖定义域的大部分，则粗剪枝无效 ⇒ 转"按 x0 排序后二分窗口"，
  窗口宽度 `2r` 内的点数才参与 `m·n` 的那一半。
- 风险：排序在原语里没有；只能靠 host 侧或"桶计数 + 前缀和 + 稳定分桶"（两次 GM 往返）。
  预算：一整天。

## 2. 第二梯队：每查询攒批（把逐槽标量写换成一次 DataCopyPad）

- `kk <= 512` 时每查询两行 = `kk*16 B <= 8 KB`，UB 完全放得下。
- 卡点：UB 里要先用向量指令拼出 `row0`（全 `i`，`Duplicate`）与 `row1`（散点号，`Gather` 成 int64），
  而 **int64 的向量通路本仓从未上过真机**（AGENTS 明令）。
- 折中：用两个 `int32` 平面 + `Cast`？`row1` 的值域是 `[-1, n)`，`n` 可能 > 2^31？实测 n 量级未知，
  先本地把 n 的上界从 tiling 侧读出来再定。
- 预算：半天，先本地做 `_suite_vec` 门禁。

## 3. 已封，别再碰

F2 全家、`QM` 缩小、GM→UB 重读、稠密标量循环、造表截断、向量造表、块宽/NB 轴、轴交换、qbox、
AABB 预筛（大块形态）、分段早退、写端族（在**关着的闸**上做的一切）、host 侧、`MIX_AIV_1_0`、
`MulAddDst`/FMA、`zero_radius`、`PIPE_ALL→V_S` 写在**写端**那一处。
""")
print("NIGHT/NEXT_DAY.md written")
