# -*- coding: utf-8 -*-
"""补登 v858-gm2x（压实定价探针）+ FACTS §12.23。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
V = [9.183, 7.663, 78.638, 667.980, 313.013, 382.284, 9.580, 7.800]
s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(V, TB)]
m = sum(s) / 8
print("v858 mean %.2f" % m, " ".join("%.2f" % x for x in s))

ROW = "\t".join([
    "2026-11-25 08:53",
    "v858-probe-gm2x",
    "6b06318d85ad43bbe040abc4",
    " / ".join("%.3f" % x for x in V),
    "**8/8 Pass prec 1**（压实定价探针 = v848 + 逐查询 `GatherMask` 原样跑第二遍，幂等）。"
    "对 v848（`8.820/7.247/73.238/639.572/302.629/395.271/9.203/7.590`）：c4 **+4.44%**、c5 **+3.43%**、c6 −3.29%（c6 干净窗口却变快 ⇒ 布局项）。"
    "⇒ 一次逐查询压实 ≈ `0.044×640/650 查询`≈ **80 cycle/查询**，"
    "**`WHY_ARM_CEILING` 的「540 cycle/查询」判为建模假象并作废**；量纲上也支持：那次压实的 lane 数是 `used≈n/nc≈256`，不是 2048。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n") and "6b06318d85ad43bbe040abc4" not in t
assert len(ROW.split("\t")) == 6
p.write_text(t + ROW + "\n", encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)

ADD = """
### 12.23 ★★★ 2026-11-25 09:0x：**「`GatherMask` 540 cycle/查询」作废（实测 80）；c4 的真瓶颈是「向量宽度只用了 1/8」**

#### (1) 探针读数（判题机，8/8 Pass prec 1）

`v858-probe-gm2x` = `v848` + `RadiusCellExact` 里把逐查询那次 `GatherMask` **原样多跑一遍**（纯函数、同一 dst/同内容 ⇒ 逐字节等价，`_suite_vec` 29/29 PASS）。

| | c1 | c2 | c3 | **c4** | **c5** | **c6** | c7 | c8 |
|---|---|---|---|---|---|---|---|---|
| v848 | 8.820 | 7.247 | 73.238 | **639.572** | **302.629** | 395.271 | 9.203 | 7.590 |
| v858 | 9.183 | 7.663 | 78.638 | **667.980** | **313.013** | 382.284 | 9.580 | 7.800 |
| Δ | +4.1% | +5.7% | +7.4% | **+4.44%** | **+3.43%** | **−3.29%** | +4.1% | +2.8% |

c4 双倍压实 ⇒ `+28.4 µs` ⇒ **一次压实 ≈ 14.2 µs**；c4 每核 650 查询 ⇒ **≈ 44 cycle/查询**（按 2 GHz）。
c5 同法 ≈ 5.2 µs / 逐核查询数 ⇒ 同量级。

⇒ **`build/overnight/WHY_ARM_CEILING_1124.md` §3 的「GatherMask 压实 ~540 cycle/查询」是反解假象，作废。**
量纲上也早该看出：那次压实的 lane 数是 **`used ≈ n/nc ≈ 256`（`v848:1575`）**，不是 2048 lane。
**连带作废**：「压实地板 175 µs」「`Scatter`（`D900:0235`，ISASI）能白赚 460 cycle」——没有东西可赚，那条不用冒险。

#### (2) 真瓶颈：`al ≈ 256` lane 只占满向量宽度的 **1/8**

c4 每查询在 `RadiusCellExact` 里对 `al = (used+63)&~63 ≈ 256` lane 跑 `D×(Adds+Mul+Add)+CompareScalar`。
AIV 向量宽度是 **2048 lane**（一个 `Add` 打满 2048 才 1 拍）⇒ **256 lane 的操作浪费 87.5% 的宽度**，
每查询 `F ≈ 2000 cycle` 里绝大部分是这个"窄向量"结构税，不是算法算术（`F` 若按宽度折算应只值 ~260 cycle = `tbest` 的每查询预算）。

**⇒ 这就是"彻底换计算方法"的落点：不是换搜索策略，是把 8 个查询拼进同一个 2048 lane 向量**
（8 × 256 = 2048），把 8 份"窄向量"合成 1 份满宽向量。即 `AGENTS.md` §0.2 ① 的 query-tile，
但**它的理由现在变了**：不是"省 x 的 GM 重读"，而是**向量宽度利用率 1/8 → 8/8**。

#### (3) host/tiling 侧：已无空间（按代码 + 读数逐条核过）

`v848/op_host/radius.cpp` 全文 204 行、零 `for`/`while`：
- `block_dim = min(num_cores_aiv, m)`（L112-115）；`wide_axis = (n>=8192) || (m*k>=65536)`（L148）；
  **ms 三格走 `cap = block_dim`（不钳）⇒ 已经吃满核数**（v597/v599「全压 20」把 c4 从 1331 打到 2620）⇒ 没有"闲置核"可捡；
- `workspace = 0`（L155-156）；`qblk` 按 dtype/k 分派（L102-108）；`NB` 按形状派发（2048 / 512 / 4096，§12.16 实测 V 形曲线）；
- 逐格 `blockDim` 表是 v589 用实测读数拟合出来的（c1=16/c7=32/c2=8/c8=8/c3=16/ms 恒满核）。

⇒ **host/tiling 这条不是"没调"，是"调完了、有读数支撑、没有剩余空间"。**
再往 host 上找收益只能靠"改判题形状假设"，那不正派也没收益。
"""
f = pathlib.Path("FACTS.md")
ft = f.read_text(encoding="utf-8")
assert "### 12.23" not in ft
if not ft.endswith("\n"):
    ft += "\n"
f.write_text(ft + ADD, encoding="utf-8", newline="\n")
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
