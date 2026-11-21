# -*- coding: utf-8 -*-
"""04:2x 更正：§14/§15 里 ubEnd 用了 L1027 那句**陈旧注释**的 164608，实算是 92480。

不改结论（写端仍是"K>=12 的格子没开攒批"），但三条硬数要换，并且要把"写端这条线今晚不许碰"
的**门禁理由**写进去（AGENTS：UB->GM DataCopyPad 改动必须有真机 OUTBIN 逐字节对拍，devlab 现 401）。
"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(REPO, *a)
R = lambda p: io.open(p, encoding="utf-8").read()
W = lambda p, s: io.open(p, "w", encoding="utf-8", newline="").write(s)

NEW14 = """## 14. 2026-11-22 04:1x 起 —— 稠密臂的"攒批写端"只在 `nq*kk <= 4096` 时开（04:2x 已更正算错）

`RadiusPut2`（L973）只有两条路：

```cpp
if (sk.burst) { sk.Put(s, vi, vj); return; }                 // 攒进 UB，chunk 末几次 DataCopyPad
RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);            // 逐槽：o0[s]=vi / o1[s]=vj 两次 GM 标量写
```

`sk.burst` 由 `RadiusGridScan` 每 chunk 算一次（L1152）：

```cpp
bool bs = wOK
       && (nslot <= (int64_t)WSLOT)                          // ← 闸 A：nslot = nq * kk，WSLOT = 4096
       && (a0 <= sbase) && (b0 >= sbase + nslot) && (a1 <= sbase) && (b1 >= sbase + nslot)
       && (((sbase * 8) & 31) == 0) && (((nslot * 8) & 31) == 0)
       && ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
```

### 14.1 🔴 更正：`ubEnd` 是 **92 480 B**，不是 164 608

L1027 那句注释（`DD=2 NB=4864 → 164608`）是**旧设计**的读数，被当成现值用了。按 `DD=3/NB=2048/QM=512/fp32`
逐字节重算（`QM = GRID_QMAX = 512`，L893/L994）：

```
oMK 0(288→320) | c0 320 | c1 8512 | c2 16704 | d2 24896 | tt 33088 | oIX 41280 | oIXB 49472
RAW 57664(+24576) | QY0 82240 | QY1 84288 | QY2 86336 | QCT 88384 | QFL 90432 (+2048) ⇒ ubEnd = 92480
⇒ oW0 = 92480, oW1 = 125248, wEnd = 158016 ≤ 188*1024 ⇒ **wOK = TRUE**
```

⇒ **闸 B（`wOK`）是开的**；真正关着的是**闸 A**：`nq*kk <= 4096`，而 `nq <= QM = 512`
⇒ **`kk <= 8` 才可能开**（整 chunk）。`kk >= 12` 的格子（c3/c4/c5 都是 `K>=64`）**永远是逐槽标量写**。

### 14.2 这解释了 v372 的一个悬案

`v372-burstsink`（历史最高 25.48）与 `v373-ntab` 在 c4 上读数 **1571.8 / 1572.4**（差 0.04%）——
不是"攒批对 c4 无效"，而是**攒批在 c4 上根本没进过门**（`K>=64 ⇒ nslot = 512*K >> 4096`）。
⇒ 「写端对 c4/c5 无效」这条历史结论**从未被真正检验过**，它测的是 fail-closed 的空跑。

### 14.3 但这条路今晚**不许碰**（硬门禁，不是保守）

AGENTS.md 第 170–172 炮的判决：写端 `DataCopyPad` 改动的失败模式是**UB 源基址对齐**与**尾段覆盖论证**，
两次都是 `_suite_vec` 29/29 + 真机编译 rc=0 **双门全绿仍 WA**
⇒ 明文要求「此类改动上机前必须有一次**真机 OUTBIN 逐字节对拍**，否则不许发」。
而 devlab 现在 **401 不可用** ⇒ **今晚任何写端改动都无法满足这条门禁**。
⇒ 写端正解（按 K 缩 `QSTEP` 让 `nq*kk <= 4096`，或用"每查询一段"的小攒批）**留给真机恢复后的第一发**，
并且必须先算清那 8 倍块重载的账。

## 15. 每查询成本模型（把读数反解成一张账单，供明天排期用）

`GRID_QMAX = QM = 512`、`NB = 2048`（c4/c5）/`512`（c6，v425 派发：`DD==2 && !FP16 && k<64`）。
`c4 = 1343 µs`、`c5 = 936`、`c6 = 457`。

每核成本 ≈ `chunks × blocks × nq × C`，`chunks = ceil(m_per_core / 512)`。逐项：

| 项 | 指令 | 量级（2048 lane ≈ 32 lane-步/op） |
|---|---|---|
| 向量数学 `Adds/Mul` ×5（DD=2）或 ×8（DD=3） | 5~8 条 | 160~256 cyc |
| `CompareScalar` | 1 条 | ~32 cyc |
| `PipeBarrier<PIPE_V>` | — | ~10 cyc |
| `GatherMask` + 出参 `selv` | 1 条 | ~100 cyc（含 V→S 写回） |
| `PipeBarrier<PIPE_ALL>`（v522 打的就是这条） | — | 50~150 cyc |
| 命中抽取 `sel.GetValue(r)` + `RadiusPut` ×2 GM store | 每命中 ~40 cyc | 命中数 × 40 |

⇒ 单 (块,查询) 的成本里**没有一项占绝对多数** ⇒ c4/c5/c6 **不存在"再砍一刀就翻倍"的微观动作**。
反解 `c4: 1343 µs = 2.55e6 cyc`，若 `chunks=2`、`blocks=3` ⇒ `C ≈ 830 cyc`，与上表加总（~575~700）同量级 ✓。

## 16. 结论：稠密三格只能靠"少算点对"

`c4` 的 `tbest = 103.9 µs` ⇒ 197k cyc。即便按本仓宣称的 roofline 0.156 cyc/点对，
榜首也只可能处理了 ~1.3e6 个点对，而我们处理 ~1.6e7 ⇒ **榜首少算了 13 倍的点对**。
微观优化（屏障/预取/旗标）最多拿 10~20%，**拿不到 13 倍**。

⚠️ 而分组 AABB 剪枝的账**也算不出 13 倍**（见 `build/research/night/INDEX_PLAN.md` §2）：
今天 830 cyc 里只有 ~190 cyc 是"点对数学"，其余是压缩/写端/循环开销 ⇒ 剪枝上限 1.4~1.5×。
⇒ **明天真正要回答的是"能不能把 (压实 + 写端) 从每查询一次降到每批一次"**，
而且写端那半必须等真机（§14.3）。
"""

p = P("build", "research", "armmap", "REPORT.md")
s = R(p)
i = s.index("## 14.")
s = s[:i] + NEW14
W(p, s)
print("§14-16 corrected")

# NEXT_DAY 的第 3 条要改
p2 = P("build", "research", "night", "NEXT_DAY.md")
t = R(p2)
old = """3. **攒批写端从来没开过**：`nslot = nq*kk <= WSLOT=4096`（`nq <= 512` ⇒ 只有 `kk<=8` 能过）**且**
   `wOK`（`wEnd = 230144 > 188 KB`）也 false ⇒ 本夜 8 个格子全部是**逐槽两次 GM 标量 store**。
   见 §14。要在真机上看到攒批，必须把粒度从"每 chunk"降到"每查询"。"""
new = """3. **攒批写端只在 `kk<=8` 时开**：闸 A `nslot = nq*kk <= WSLOT=4096`（`nq <= QM=512`）⇒ `kk>=12` 恒 false；
   闸 B `wOK` 其实是**开的**（`ubEnd` 实算 **92480**，不是旧注释的 164608，`wEnd=158016 < 188 KB`）。
   ⇒ c3/c4/c5（`K>=64`）**永远是逐槽两次 GM 标量 store**，且 v372 在 c4 上与 v373 打平（1571.8/1572.4）
   证明的是"攒批在 c4 上没进过门"，不是"攒批无效"。见 §14、§14.1、§14.2。
   ⚠️ **今晚不许碰写端**：AGENTS 明文要求此类改动必须有真机 OUTBIN 逐字节对拍，devlab 现 401（§14.3）。"""
assert old in t
W(p2, t.replace(old, new, 1))
print("NEXT_DAY item 3 corrected")
