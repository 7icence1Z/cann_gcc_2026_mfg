# -*- coding: utf-8 -*-
"""FACTS §12.19：cells 臂建候选的压实账 —— "压实一次 + Gather 派生" 只能捞 −5~9%，不够线。"""
import pathlib

ADD = """
### 12.19 2026-11-25 07:1x：**c4/c5 的建候选压实账算清了 —— 最好的一条只值 −5~9%，不够线**

#### (1) 源码事实（`ops/radius/v848-clamp-gridpair/op_kernel/radius.cpp`，逐行核对）

cells 臂每核每 slab 的压实（`GatherMask`）道数不是 3，是 **`DD + 1`**：

| 行 | 调用 | 作用 |
|---|---|---|
| L1675 | `for (d < DD) GatherMask(dest, u.plane(d), mask, true, len, {1,1,0,0}, count)` | 按**同一个盒测掩码**压实 x、y（D=3 再加 z）|
| L1677 | `GatherMask(u.packed(3)[used], u.work, …)` | 压实**字节偏移表**（命中点的 id 由此反解）|
| L1548 / L1575 | `GatherMask(u.hits, u.stride / u.packed(3), …)` | `RadiusCellExact` 里**每查询一次**（复核后压出命中 id 序列）|
| L1505 | `for (d < DD) Gather(u.plane(d), u.raw, u.stride, 4u*d, bulk)` | 解交错（这个是 `Gather` 不是 `GatherMask`）|

#### (2) 唯一没被试过的组合：**只压实偏移表，再用 `Gather` 派生坐标**

现在：`DD` 次 2048-lane 压实（坐标）＋ 1 次（偏移）＝ 3 道（D=2）/ 4 道（D=3）。
改法：只保留偏移表那一道（本来就是必需的，id 从它反解），然后
`Gather(u.plane(d), …, compactedOffsets, h)` —— **代价从 2048 lane 降到 h lane**。

| | 今天 | 改法 |
|---|---|---|
| 每 slab 压实 lane | `3 × 2048 = 6144`（D=2） | `1 × 2048 = 2048` |
| 每 slab `Gather` lane | 0 | `DD × h`（h = 该格候选数） |
| 每 slab cycle（1.5 cyc/lane） | 9216 | `3072 + 2h·1.5` |

- h = 256 ⇒ 3840 cyc ⇒ **−5376 cyc/slab**；h = 1024 ⇒ 6144 ⇒ −3072 cyc/slab。
- 每核 20 slab ⇒ 省 **61k~107k cycle = 34~60 µs**，占 c4 的 **−5% ~ −9%**。
- 折分：c4 0.17 分/% ⇒ **+0.09~0.15**；c5 0.21 分/% ⇒ **+0.11~0.19** ⇒ **合计 +0.20~0.34 均分**。

#### (3) 判决：**不够线，不实现**

- `AGENTS.md` §0.6 的门是 **+0.5 均分**，本方案上限 +0.34，**过不去**；
- 在 §12.18 之后还要再打一次折：任何源码改动都要重抽布局签，方差 ±0.7 均分 ⇒ 这个方案的**信噪比 < 0.5**；
- 实现风险却是真实的：改的是最热的函数、动 `first-K` 的语义边界，要靠 `_suite_vec` 29 + `_suite_cells` 8 兜住。

#### (4) 合并子代理（`cellbuild`）的独立结论

子代理从另一头算 c4 的 659 µs：`GatherMask` 压实 **38%**、解交错 `Gather` **21%**、向量算术 19%、屏障 11%、DMA+标量 8%，
并独立得到同一句话：**「c4 的 build+exact 里没有 ≥15% 的东西，下一刀必须换算法族」**。
它给的两条够格度最高的候选也都被卡死：解交错去重需要 `PairReduceSum`（**AscendC 9.0.0 无此接口**）、
复核批式化（BQ=4~8）的收益**完全由屏障单价 B 决定**（B=20 cyc ⇒ −11%，B=40 ⇒ −19%，B 至今没测）。
两条的期望值都落在 +0.2~0.4 均分区间 ⇒ 同样过不去门。

**⇒ c4/c5 轨在本夜正式收口**：不是没想法，是**每一条剩余想法都 < +0.5 均分，而布局位移方差是 ±0.7**。
"""

f = pathlib.Path("FACTS.md")
t = f.read_text(encoding="utf-8")
assert "### 12.19" not in t
if not t.endswith("\n"):
    t += "\n"
f.write_text(t + ADD, encoding="utf-8", newline="\n")
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
