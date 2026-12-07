import io, os, sys

P = 'AGENTS.md'
CAP = 65536
t = io.open(P, encoding='utf-8', newline='').read()
b0 = os.path.getsize(P)
print('before: %d B, %d lines, cap left %d' % (b0, t.count('\n'), CAP - b0))
edits = []

def rep(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        print('FAIL %s count=%d' % (tag, n)); sys.exit(1)
    d = len((new).encode('utf-8')) - len(old.encode('utf-8'))
    t = t.replace(old, new, 1)
    edits.append((tag, d))

# ---------------- A1: §0.7 第 5 条 ----------------
old = """   `v1031-netdel` 净 −677 B 仍 **−4.536** 均分（`FACTS.md` §22）。⇒ 报账先数串行操作，再谈字节。
"""
new = """   `v1031-netdel` 净 −677 B 仍 **−4.536** 均分（`FACTS.md` §22）。⇒ 报账先数串行操作，再谈字节。
   ⚠️ 税**与字节数不成正比**；且 ±5~14% 这一量级与窗口漂移（下条第 6 项：c2 同码可漂 18%）不可区分
   ⇒ **不得单独用它否决一个包** —— 见 `FACTS.md` §27「待判定假设」。
"""
rep(old, new, 'A1')

# ---------------- A2: §0.5 第 3 条 ----------------
old = "3. **流水 / 屏障**：`PipeBarrier<PIPE_ALL>`→flags 0.08；依赖深度 0.00；"
new = ("3. **流水 / 屏障**：`PipeBarrier<PIPE_ALL>`→flags 0.08（关的是「换原语」，不是「减数量」：一道 ≈**1.04 cycle**，"
       "`v836` 加 2 904 道 ⇒ c4 +0.36%；旧账「1 098 道 = c5 的 40~52%」把 177~228 cycle 的**依赖链 op 价**误记成屏障价 ⇒ 作废，"
       "`FACTS.md` §24 律 1）；依赖深度 0.00；")
rep(old, new, 'A2')

# ---------------- A3: §0.5 第 2 条 ----------------
old = "blockDim 四扫（16/20/24/48 块，48 块 ⇒ 21.50 µs）。"
new = ("blockDim 四扫（16/20/24/48 块，48 块 ⇒ 21.50 µs）—— **8–12 从未扫过 ⇒「20 最优」不是连续最优**；"
       "按 `prep=1.381` 重算 c2 `B=10` 只 −0.21 µs、`B=8` **+0.22 更差** ⇒ `v1240-bd10` 不值得单发（`FACTS.md` §22.10）。")
rep(old, new, 'A3')

# ---------------- A4: §0.4 路由 ----------------
old = """### 0.4 现行进臂路由（`RadiusRunRange`，v648/v663 这一版）

fp32 `!seg` → `RadiusGridScan<,false>`（`n≥256`）→ `RadiusVecGateScan`；
fp16 `!seg` → `RadiusGridScan<,true>` → `RadiusVecGateScanHalf`；
`!seg && qblk>0` → `RadiusRunRangeBlocked`；其余（含 `seg`）→ 逐查询标量 `RadiusScanQuery`。
"""
new = """### 0.4 现行进臂路由（`RadiusRunRange`，**v940 这一版**，L1798–1867）

`bx==1 ∧ by==1 ∧ armWorth`（L1815-1818）→ `RadiusQueryCells`；
fp32 `seg ∧ bx>1`（L1825-1827）→ `RadiusRunSegVecF32`（**逐批回 L1792 的 `RadiusGridScan<,false>`**）；
fp32 `!seg ∨ bx==1`（L1828-1844）→ `RadiusGridScan<,false>`（L1840）→ `RadiusVecGateScan`；
fp16 同条件（L1850-1861）→ `RadiusGridScan<,true>`（L1857）→ `RadiusVecGateScanHalf`；
`!seg && qblk>0`（L1864-1867）→ `RadiusRunRangeBlocked`；其余 → 逐查询标量 `RadiusScanQuery`（L1938）。
⇒ **c2/c8 都是 `seg`，但两臂都仍进 `RadiusGridScan`**（c2 经 L1792、c8 经 L1857）；对它们零覆盖的是 cells 臂。
"""
rep(old, new, 'A4')

# ---------------- A5: §0.1 ② gatherb ----------------
old = "  ② `gatherb` ≈ **1.5 µs/核**（≈447 lane × 1~2 cycle × 3.75 查询/核）—— **每次 `GatherMask` 的固有价，删不掉**；\n"
new = "  ② ~~`gatherb` ≈ 1.5 µs/核~~ **`[UNVERIFIED-与后续测量对不上]`**：`v836` 里 8 次 drain 只花 8 cycle，此价无出处；\n"
rep(old, new, 'A5')

# ---------------- A6: §0.2 0.156 ----------------
old = "三格都**贴在向量 roofline 上**（0.156 cycle/元素）⇒ 2× 只能靠**换算法族**。"
new = ("三格都**贴在我们自己的有效价 0.156 cycle/lane** 上（µs 四格 / c4-c5 口径；**不是硬件峰值**——峰值 `1/64` = 0.0156，"
       "紧凑循环实测 0.035，见 `FACTS.md` §17.1/§23）⇒ 2× 只能靠**换算法族**。")
rep(old, new, 'A6')

# ---------------- A7: §4(b) ----------------
old = """   ⇒ **作废旧说法「MIX 下 `blockDim` 计 AI Core 数、要 40 个 AIV 块就写 20」**。判题机 40 个 AIV、我们写 20
   ⇒ **实际只用了一半的核**；从来没有过"40 个 AIV 跑 20 份逻辑"，由它衍生的"一半核空转/`floor` 残余"**一并作废**。
   但 **加核不是免费的**：`blockDim` 四扫实测 **20 最优、48 ⇒ 21.50 µs**（⇒ `t0(B) = 3.466 + 0.0812·B`，
   B=20 的块税 = 1.543 µs）；且 >40 块会有核串行跑第二块，**线性模型不许外推过 40**。
"""
new = """   ⇒ **作废旧说法「MIX 下 `blockDim` 计 AI Core 数、要 40 个 AIV 块就写 20」**。现行规则（host L112-152）：
   `blockDim = min(AIV核数, m)`，再被 `wide_axis` 钳到 20 ⇒ **c3/c4/c5/c6 = 40、c1/c2/c7/c8 = 20**
   （`build/cb01/budget/REPORT.md` §2.4）⇒ 只有 µs 四格用一半的核；旧说法衍生的"一半核空转/`floor` 残余"**一并作废**。
   加核不免费：四扫只扫了 16/20/24/48，**8–12 从未扫过**；`t0(B) = 3.466 + 0.0812·B`（B=20 块税 1.543 µs），
   >40 块串行跑第二块，**不许外推过 40**（账在 §0.5 第 2 条）。
"""
rep(old, new, 'A7')

# ---------------- A8: §9 ⑳ ----------------
old = """   ⇒ 实例：`v1032-cellgroup` 五门全绿，但 `bn=1 ⇒ nOwn=80 ⇒ cap=102`、判题形状单格 56~162 行 ⇒ 第 15 格溢出 ⇒ `ok=0` ⇒ 整块回退，新分支**一次没跑**（`FACTS.md` §21）。
"""
new = """   ⇒ 实例：`v1032-cellgroup` 五门全绿，但 `bn=1 ⇒ nOwn=80 ⇒ cap=102`、判题形状单格 56~162 行 ⇒ 第 15 格溢出 ⇒ `ok=0` ⇒ 整块回退，新分支**一次没跑**（`FACTS.md` §21）。。
   ⚠️ **`bn=40` 通过也不等于机制被验证**：`v1231-idrow` 七门全绿（含 `bn=40` 8/8），但它的新向量写在本机 37 条用例里**只真跑 2 条**（`build/cb01/rowvec/NOTES.md` L20）⇒ 必须报"新代码实际执行了几次"的插桩计数。
"""
rep(old, new, 'A8')

# ---------------- A9: §0.1 表 prep 行 ----------------
old = "| ＋ 造表 / 点 DMA / 解交错（prep） | **+1.597** | `v624-setfloor` = 6.687 |"
new = "| ＋ 造表 / 点 DMA / 解交错（prep） | **+1.597**（`v624` 口径）/ **1.381**（`v940`：`pfl=0` 跳掉 3×`Duplicate`） | `v624-setfloor` = 6.687；`FACTS.md` §22.9 |"
rep(old, new, 'A9')

# ---------------- A10: §0.1 造表段 ----------------
old = """- **每核造表 ≈1.1 µs，但那不是地板**：`Adds<int32_t>` 是活的（§0.5 第 1 条），倍长能把 **224 次标量写压到 32 次 + 3 条向量**；
  但 `v1031` 判题实测这条机制**价值 ≈0**（`FACTS.md` §22.5）⇒ 命已破，**别再为它花额度**。
"""
new = """- **造表 0.798 µs 是结构性的、删不掉**（`ix` 被 `Gather` 与 `GatherMask` 两处读，`FACTS.md` §22.9）；**换形态**（倍长/向量化/换域）收益 ≈0 或未分离（`v982`/`v1031`，§22.5 已改口径）⇒ **别再为"压造表次数"花额度**。
"""
rep(old, new, 'A10')

# ---------------- A11: §0.5 第 1 条末段（Arange 背书段） ----------------
old = """   ⚠️ 但这条原文反过来**给"8 种子 + 倍长 `Adds`"这个形状下了官方背书** ⇒
   **`v971-tabfloat` 把它改成 float 域 `Adds` + 一次 `Cast`，是同结构换安全域，不是野路子**；
   而 float→int32 `Cast` 已被 `v870` 的 8/8 Pass 证明真机可用（[`radius.cpp`](ops/radius/v870-slim-mech/op_kernel/radius.cpp) L1569）。
   出处：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html>
"""
new = """   出处：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html>
"""
rep(old, new, 'A11')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

b1 = os.path.getsize(P)
print('after : %d B, %d lines, cap left %d' % (b1, t.count('\n'), CAP - b1))
for tag, d in edits:
    print('  %-4s %+6d B' % (tag, d))
print('NET %+d B  (limit +%d)  under cap: %s' % (b1 - b0, 1716, b1 < CAP))
