# -*- coding: utf-8 -*-
"""FACTS.md §12.13：v848 / v850 / v851 —— 三个机制的定量兑现，以及「死代码只在边缘」这条可复用套路。"""
import pathlib

ADD = """
### 12.13 ★★★ 2026-11-25 03:29–04:33：**三格同时变好的合包 ＋ `v799` 回归补完 ＋ 一类新发现的「边缘专用死代码」**

#### (1) `v848-clamp-gridpair`（sid `6b05e5a585ad43bbe0bc4143`）⇒ 今晚最好的包，衍生均分 **32.76**

`v839`（clamp 盒距）＋ `v847`（grid 臂外提/成对取出）合包，两个机制落点不相交。8/8 Pass、prec 全 1。

| | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 |
|---|---|---|---|---|---|---|---|---|
| v810 | 9.273 | 7.603 | 72.171 | 659.090 | 310.223 | 423.958 | 9.577 | 7.810 |
| **v848** | 8.820 | 7.247 | 73.238 | **639.572** | **302.629** | **395.271** | 9.203 | 7.590 |
| 归一后 Δ | 窗口 | 窗口 | 窗口 | **−1.9%** | **−1.0%** | **−3.0%** | 窗口 | 窗口 |

同刻 `tbest` 下：`v810` 31.75 / `v839` 31.82 / **`v848` 32.76** / `v847` 32.78。
逐格分（v848）：42.80 / 46.29 / 33.18 / 16.76 / 21.26 / 14.88 / 41.50 / 45.39。

#### (2) `v850-cells-pair`（sid `6b05ecad85ad43bbe0ca9c62`）⇒ cells 写回兜底：**c5 −5.2%、c4 中性**

`v799` 重写 cells 臂时丢的**第二个**优化（第一个是 grid 臂的，`v847` 已补）：`v784` 的 `RadiusCellExact`
写回循环本来有 `base = i*a.k` 外提 + `u.hits.ReinterpretCast<int64_t>()` 成对取出，`v810` 变成每次命中
重算 int64 乘、每次 `GetValue` 只取一个。

读数（8/8 Pass、prec 1）：c5 302.629 → **295.315（−2.4% 原始 / −5.2% 归一）** ✓；
c4 639.572 → 650.163（+1.7% 原始，同发窗口 c1 +4.6% / c8 +5.8% ⇒ **归一 −1.1%**，中性）。

**为什么 c5 有、c4 没有**：写回有两条路，上面的「整行两次 DMA」快路要求 `count==0 && nh>=k && k<=256`。
c4 的 `k=64`、每格候选中位数 > k ⇒ 多数行走快路；c5 的每格候选**密度 <12.5%**（`v842` 实测）⇒ 大量行 `nh<k` 走兜底。
⇒ **同一个代码改动在不同格上热度差 5 倍，判据必须逐格读，不能只看均分。**

#### (3) `v851-taildup`（sid `6b05f3b685ad43bbe0d7b3d7`）⇒ **c3 −4.8%（−2.9% 归一），纯删除已执行指令**

`RadiusVecGateScan` / `…Half` 的每块 prologue 无条件执行 `Duplicate(c0/c1[/c2], VEC_FAR, VEC_CH)`。
源码注释自己写明它的唯一职责是：尾块 `valid < VEC_CH` 时 `Gather` 只写到 `round(valid)`，
剩下的通道必须 poison 成 `VEC_FAR`（inf），否则会漏命中。⇒ **满块时 `Gather` 写满 `VEC_CH` 通道，
这几条是死代码**，而 `nIter = n/VEC_CH + hasTail` ⇒ 除最后一块外全是满块。

读数：c3 73.238 → **69.706（−4.8% 原始 / −2.9% 归一）**，其余七格全在窗口内（c1 +2.1 / c2 −2.1 / c7 +1.9 / c8 +5.1，
窗口 +1.9%），8/8 Pass、prec 1。c3 分 33.18 → **34.58（+1.40 ⇒ 均分 +0.175）**。

成本换算：每块省 2（DD=2）/ 3（DD=3）条 `VEC_CH`-lane 向量 op ⇒ 按 0.25 cycle/lane 合 512~768 cycle/块；
c3 是块数最多的那格，所以只有它读得出来（c1/c2/c7/c8 的向量算术本来就被 DMA 掩盖，`v637-gmfloor` 早已实测）。

⚠️ **本地门禁对这条无覆盖**：把守卫改成 `if (false)`（即尾块也不 poison）后 `_suite_vec` 仍然 29/29 PASS
（没有任何 fixture 走到 `valid < VEC_CH` 且还没被前面的块填满的路径）⇒ **本机制的等价性是靠数据流论证的
（满块时 Gather 覆盖全部通道 ⇒ Duplicate 结果被完全覆盖），不是靠门禁。以后凡动尾块相关代码，`_suite_vec` 的 PASS 不可信。**

#### (4) ★ 可复用套路：「边缘专用死代码」

本夜 0.175 分来自一条**只在循环最后一次迭代才需要**的工作被无条件执行。本内核里同形态的候选还有：

| 位置 | 是否死代码 | 判定依据 |
|---|---|---|
| `RadiusVecGateScan*` 的每块 `Duplicate(VEC_FAR)` | ✅ **已删（v851）** | 只有尾块 `Gather` 覆盖不全 |
| `RadiusCellLoad` 的标量尾循环（`len & ~7` 之后） | ❌ 不是 | 每 slab 都可能非 8 的倍数 |
| `RadiusCellExact` 的 `Duplicate`/`Cast` 整行填充 | ❌ 不是 | 快路本身就是整行宽度 |
| `RadiusVecGateScan` 的 A/B 两组 gate（`gg[gb]` / `gg[gb+128]`） | ⚠️ **是冗余但不是死代码** | 两组是"对 `WholeReduceMax` 归约形态的不确定性对冲"，OR 起来保证门是超集。删一组能省 ~2/9 的向量算术（c3 约 −5%），但**一旦单组是子集就漏命中 ⇒ WA**，且本地 shim 不建模 `WholeReduceMax` 的归约形态 ⇒ 门禁证不了。**不做。** |

#### (5) `v799` 回归审计的最终结论

逐函数对照 `v784-utable32` vs `v810`：`RadiusVecGateScan` / `RadiusVecGateScanHalf` / `RadiusScanQuery` /
`RadiusScanBlock` / `RadiusRunRangeBlocked` **逐字节相同**（唯一差异是造表的 int32 向量写法，那是已实测 RE 的方向，
故意退回标量）。**丢失只发生在那两个命中取出循环里**，已分别由 `v847`（grid 臂）与 `v850`（cells 臂）补回。
⇒ **教训**：任何"重写某条臂"的提交，都要与它替换掉的旧版**逐函数**对照，重点看内层循环里的
①行基址外提 ②批量取值（一次 V→S 取两个）③只在边缘分支才需要的工作。
"""

p = pathlib.Path("FACTS.md")
t = p.read_text(encoding="utf-8")
assert "### 12.13" not in t
if not t.endswith("\n"):
    t += "\n"
p.write_text(t + ADD, encoding="utf-8", newline="\n")
txt = p.read_text(encoding="utf-8")
bad = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
print("FACTS.md", len(txt.encode("utf-8")), "B  ctrl:", bad)
