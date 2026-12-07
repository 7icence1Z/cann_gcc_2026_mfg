# -*- coding: utf-8 -*-
"""把 §12.9（每行成本模型）追加进 FACTS.md；幂等。"""
import pathlib

BLOCK = """
## 12.9 ★★★ cells 臂「每查询精确复核」的每行成本模型（2026-11-24 夜，驱动全夜设计）

**为什么可信**：这个模型同时复现了两条独立的判题读数——
① `v817-f2i`（用 2 次 `DataCopyPad` 换掉 74 次标量 GM 存，**但保留** 37 次标量 `GetValue`）：模型预测 **+102 cycle/行**，实测 c4 **+34 µs**；
② `v819-nostore-probe`（整段落盘删掉）：模型预测 −148 cycle/行，实测 **−15.3 µs = −2.3%**。
两条都对上 ⇒ 反解出 **c4 每核 ≈ 363 行，每行 ≈ 2250 cycle**（`659.090 µs × 1.4 GHz = 923k cycle`；扣掉建候选/分类/写回后 ≈ 818k / 363）。

### 每行（v810 `RadiusCellExact`，DD=2，候选 ≈ 250 lane、命中 ≈ 37、k = 64）逐项

| 项 | 码 | cycle/行 | 占 c4 | 能不能动 |
|---|---|---|---|---|
| `PipeBarrier<PIPE_ALL>` ×3（**L1542/L1543 背靠背重复两个**） | 行内 | **~900** | **40%** | **能**：重复的直接删；`PIPE_ALL`→`SetFlag/WaitFlag<V_S>` 只排 V→S |
| 标量 `GetValue(j)` 取 37 个 id | L1583 | ~555 | 25% | **能**（仅当 `!ignSame && count==0`：哨兵与自剔除都不可能出现 ⇒ `nacc=min(nh,k)` 直接 DMA） |
| `GatherMask`（250 lane × 1.5 cycle） | L1540 | ~375 | 17% | 难（要按行取 `nh`，压实本身是必需的） |
| `PipeBarrier<PIPE_V>` ×5 | 行内 | ~200 | 9% | **能**：行批（RB 行共享一份屏障） |
| 74 次标量 GM 存 | L1585-1586 | ~148 | 7% | 值不大（v819 已证整段只 2.3%），别单独动 |
| `CompareScalar`（≈4 iter） | L1537 | ~40 | 2% | 行批后整段一次 |

### 推论（这是今晚全部子代理的设计依据）

1. **c4 的 644 µs 里 ~91% 是这一段的每行开销**，而"有用配对"按向量 roofline（0.156 cycle/元素）只有
   `363 行 × 5 op × 250 lane × 0.156 ≈ 71k cycle ≈ 50 µs` ⇒ **结构开销是有效算术的 10 倍以上**。
2. 三刀叠加（删重复 `PIPE_ALL` + `PIPE_ALL`→flag + 行批 + 无读 DMA 写回）的目标是 **2250 → 1200~1400 cycle/行**
   ⇒ **c4 659 → 350~410 µs（1.6~1.9×）**；理论地板 ≈ 860 cycle/行 ⇒ **~223 µs（2.9×）**，地板里 `GatherMask` 占 44%。
3. **灵敏度**（当前 `tbest`，c4 17.0 分 / c5 21.0 分）：c4 −10% ⇒ **+0.68 分**；c4 −40% ⇒ **+3.6 分**（均分 +0.45）。
   所以"每行省 300 cycle"这种看起来小的账，在 c4/c5 上就是 +0.1~+0.5 均分。
4. **c6 不受影响**：`armWorth` 在 `n < 8192` 为负 ⇒ c6 走 grid 臂（`RadiusCellExact` 一行都不执行）。
   凡声称"cells 臂改动能帮 c6"的说法**必须重新论证**。
5. **小格（c1/c2/c7/c8）也不受影响**：它们走 `RadiusScanQuery`/`RadiusVecGateScan`，不进 cells 臂；
   它们的 40~44 分已在 §0.1 的四刀地板上。
"""

p = pathlib.Path("FACTS.md")
s = p.read_text(encoding="utf-8")
if "12.9" in s and "每行成本模型" in s:
    print("already present")
else:
    s = s.rstrip("\n") + "\n" + BLOCK
    p.write_text(s, encoding="utf-8", newline="\n")
    print("appended", len(BLOCK), "chars; total", len(s))
