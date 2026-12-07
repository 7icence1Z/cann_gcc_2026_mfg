# -*- coding: utf-8 -*-
# build/tilcost_mk.py —— 生成 build/tilcost_REPORT.md（唯一交付物）
# 纪律：只写 build/tilcost_REPORT.md；不写任何既有包/工具；不发炮。
# 运行：$env:PYTHONUTF8='1'; python -X utf8 -B build/tilcost_mk.py
import math
import sys

F = 1.8e9                      # Hz，仓内统一时钟口径
T_C1 = 7.170                   # µs，v2335 同刻 c1（build/TILING_ABI_1203.md L79）
T_C2, T_C7, T_C8 = 6.683, 7.177, 6.917

def us(c):
    return c / F * 1e6

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

# ---- 2.3 门槛反解：使 c1 从 7.170 降到 6.610 恰好 +0.5 均分 ----
lo, hi = 3.0, 7.0
for _ in range(300):
    tb = (lo + hi) / 2.0
    d = (score(6.610, tb) - score(T_C1, tb)) / 8.0
    if d > 0.5:
        hi = tb
    else:
        lo = tb
TB = (lo + hi) / 2.0
NEED = T_C1 - 6.610                      # 0.560

assert abs((score(6.610, TB) - score(T_C1, TB)) / 8.0 - 0.5) < 1e-9, "反解失败"

# ---- cycle 账 ----
C_PAD_LO = 9.0                 # 9 条编译期常量写 × 1 cyc（正确模型）
C_PAD_HI = 9 * 7.4             # 9 × UB 标量访问价（全仓最宽模型，v2124 自己用的）
C_ENTRY = 12 * 7.4 + 9 + 6 + 2 + 2   # 12 读 + 9 常量写 + 6 构造(tensor/GT) + 2 flag + 2 DMA 发射
C_TIL32 = 9 * 7.4 + 4 * 7.4    # 32 B 压缩形态（最宽模型 + 少 4 次 UB 读）

def cell(t, dt):
    return (score(t - dt, TB) - score(t, TB)) / 8.0

def quad(dt):
    return sum(cell(v, dt) for v in (T_C1, T_C2, T_C7, T_C8))

A_us, A_c1, A_q = us(C_PAD_LO), cell(T_C1, us(C_PAD_LO)), quad(us(C_PAD_LO))
B_us, B_c1, B_q = us(C_PAD_HI), cell(T_C1, us(C_PAD_HI)), quad(us(C_PAD_HI))
C_us, C_c1v, C_q = us(C_ENTRY), cell(T_C1, us(C_ENTRY)), quad(us(C_ENTRY))
D_us, D_c1, D_q = us(C_TIL32), cell(T_C1, us(C_TIL32)), quad(us(C_TIL32))
PCT1 = (score(T_C1 * 0.99, TB) - score(T_C1, TB)) / 8.0

T = r'''# tiling 入口读取：值不值 +0.5 均分？—— 算术否决报告

> 任务：把「压 tiling 入口读取」这条路的真实价值算清，值就建包，不值就明确否掉。
> **结论：不值。按算术即死。不建包**（`ops/radius/v2362-til32/` 未创建）。
> 本报告**零实测、零发炮**：所有单价来自仓内已标定的两个数（GM 标量读 73 cycle / UB 标量访问 7.4 cycle）＋源码计数，
> 全部真机收益一律 `[UNVERIFIED]`，并已在表中逐条标注来源。
> `v2124-us4-fastentry` 的 sid = **未发**，本报告建议**永久不发、直接归档**（§5）。

---

## 0. 一句话结论与五笔账

| 口径 | Δcycle/核 | Δµs/核 | c1 均分 | c1+c2+c7+c8 合计 |
|---|---|---|---|---|
| **pad 路径 · 正确模型**（9 条编译期常量写 ≈1 cyc/条） | 9.0 | **@@A_US@@** | @@A_C1@@ | **@@A_Q@@** |
| **pad 路径 · 全仓最宽模型**（9 × 7.4 cyc，v2124 自己用的口径） | 66.6 | **@@B_US@@** | @@B_C1@@ | **@@B_Q@@** |
| **整段入口全删**（12 次 UB 读 88.8 ＋ 常量写 9 ＋ 构造 6 ＋ flag 2 ＋ DMA 发射 2） | 107.8 | **@@C_US@@** | @@C_C1@@ | **@@C_Q@@** |
| **32 B 压缩形态**（= pad 路径 ＋ 少 4 次 UB 读，最宽模型） | 96.2 | **@@D_US@@** | @@D_C1@@ | **@@D_Q@@** |
| **门槛**（c1 单格 +0.5 均分） | — | **@@NEED@@** | +0.5000 | — |

三条独立的死因，**任意一条都足够否决**：

1. **验收不了**：最宽口径 @@B_US@@ µs **< c1 的 ±0.05 µs 逐格重复性**（`AGENTS.md` §0.6）⇒ 就算真机真的兑现，单发读数的符号也等于抛硬币。
2. **量级差一个数量级**：c1 单格要 +0.5 均分需 @@NEED@@ µs，pad 路径最宽口径只有它的 **@@RATIO_B@@%**，正确模型只有 **@@RATIO_A@@%**。
3. **整条线封顶**：连「把整段 tiling 读（含 12 次字段读）全删光」的上界都只有 **@@C_Q@@ 均分**（门槛的 @@RATIO_C@@%）⇒ **不是「v2124 这个形态不行」，而是这条线族内不存在能过 +0.5 的形态。**

---

## §1 tiling 读取那一段：逐字代码 + 逐条 cycle 归因

### 1.1 出处（定位方式，不用通读 340 KB）

`ops/radius/v2335-us4-fma/op_kernel/radius.cpp`：`grep 'sizeof(RadiusTilingData)|cpTil'` 命中 **8 处、全部落在 L5896–L5934**。
tiling **每核只读一次**（不是每查询）：读在这里，解码后交给 `KernelRadius::SetTiling`（L5716，按引用接收栈上结构体）。
13 条 `static_assert`（`sizeof == 48u` + 12 条 `__builtin_offsetof`）在 **L5896–L5908**。

### 1.2 逐字代码（L5922–L5953，一个字符未改、未加注释）

```cpp
    {
        LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);
        GlobalTensor<uint32_t> tilGm;
        tilGm.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t *>(tiling), 16u);
        DataCopyExtParams cpTil;
        cpTil.blockCount = (uint16_t)1u;
        cpTil.blockLen   = (uint32_t)sizeof(RadiusTilingData);   // 字节数（GDUT L208 口径），不是元素数
        cpTil.srcStride  = 0u;
        cpTil.dstStride  = 0u;
        cpTil.rsv        = 0u;
        DataCopyPadExtParams<uint32_t> padTil;
        padTil.isPad = false; padTil.leftPadding = 0u; padTil.rightPadding = 0u; padTil.paddingValue = 0u;
        DataCopyPad(tilUb, tilGm, cpTil, padTil);
        SetFlag<HardEvent::MTE2_S>(0);
        WaitFlag<HardEvent::MTE2_S>(0);
        tvN    = tilUb.GetValue(0u);
        tvM    = tilUb.GetValue(1u);
        tvD    = tilUb.GetValue(2u);
        tvK    = tilUb.GetValue(3u);
        tvBx   = tilUb.GetValue(4u);
        tvBy   = tilUb.GetValue(5u);
        tvFp16 = tilUb.GetValue(6u);
        tvIgn  = tilUb.GetValue(7u);
        union { uint32_t u; float f; } cvR2;
        cvR2.u = tilUb.GetValue(8u);
        tvR2   = cvR2.f;
        union { uint32_t u; float f; } cvR;
        cvR.u  = tilUb.GetValue(9u);
        tvR    = cvR.f;
        tvSpin = tilUb.GetValue(10u);
        tvQblk = tilUb.GetValue(11u);
    }
```

### 1.3 逐条 cycle 归因表

| # | 行 | 语句 | 条数 | 性质 | 单价 | 小计 | 来源 |
|---|---|---|---|---|---|---|---|
| 1 | L5923 | `LocalTensor<uint32_t> tilUb(VECCALC, 0u, 16u)` | 1 | 编译期常量构造（只写 tensor 结构体的 pos/addr/len） | ~4 | 4 | `[推断]` 全常量可折叠，无实测 |
| 2 | L5924–L5925 | `GlobalTensor` + `SetGlobalBuffer(tiling, 16u)` | 2 | 把 kernel 入参指针写进 tensor 结构体（已在标量寄存器里） | ~1 | 2 | `[推断]` |
| 3 | L5926–L5931 | `DataCopyExtParams cpTil;` + 5 个字段赋值 | **5** | **编译期常量 → 立即数/标量寄存器写**（`1u` / `sizeof()=48` / `0u` ×3） | ~1 | **5** | `[源码计数]` 5 条；单价 `[推断]` |
| 4 | L5932–L5933 | `DataCopyPadExtParams padTil` + 4 个字段赋值 | **4** | **同上，且 4 个值全为 0/false ⇒ 可整体折叠** | ~0–1 | **4** | `[源码计数]` 4 条；单价 `[推断]` |
| 5 | L5934 | `DataCopyPad(tilUb, tilGm, cpTil, padTil)` | 1 | 1 条 MTE2 搬运指令（48 B）。**pad 分支编进 MTE2 描述符，不占标量指令** | 发射 ~2 | 2 | `[源码计数]` 1 条；性质/单价 `[推断]` |
| 6 | L5935–L5936 | `SetFlag/WaitFlag<MTE2_S>(0)` | 2 | 标量-向量事件；`Wait` 阻塞到 DMA 完成 | 指令 ~1/条 | 2 | `[源码计数]`；DMA 固定延迟见 1.5 |
| 7 | L5937–L5952 | `tilUb.GetValue(0u..11u)` | **12** | **UB 标量读**（本段唯一的真标量读） | **7.4** | **88.8** | `[实测锚点]` `FACTS.md` §56.3（L4482–L4484，真机唯一出处 = `radius.cpp` L1560 的 v867 注释）；条数 `[源码计数]` |
| 8 | L5945–L5950 | `union {uint32_t;float;}` 位转 ×2 | 2 | 纯寄存器位重解释 | 0 | 0 | `[推断]` 无指令 |
| — | — | **合计（不含 DMA 固定延迟）** | — | — | — | **≈107.8** | — |

### 1.4 关键区分：哪些是「寄存器写」，哪些才是「标量读」

这是 v2124 那笔账唯一的出错点，必须钉死：

- **`cpTil`/`padTil` 的 9 条字段赋值既不是 UB 读、也不是 GM 读，而是编译期常量落到标量寄存器/立即数。**
  证据是源码：9 个右值分别是 `(uint16_t)1u`、`(uint32_t)sizeof(RadiusTilingData)`（= 48，编译期常量）、`0u`、`0u`、`0u`、`false`、`0u`、`0u`、`0u` —— **没有一个依赖运行期值**（本段不读任何变量，`tiling` 只用于 `SetGlobalBuffer`）。
  ⇒ 最优情形被常量折叠成 0 条指令；最坏情形 9 条立即数写。**按 7.4 cycle/条计已经是这条路的价目上限**（7.4 是 *UB 标量访问* 价，不是普通标量算术价 —— `v2113` NOTES L91–93 专门记过这个误用）。
- **本段真正的标量成本 82% 在那 12 条 `GetValue`**（88.8 / 107.8）。而这 12 条读 **`DataCopy(64 B)` 一条也省不掉**（12 个字段仍要逐字段读），`DataCopy(32 B)` 只能靠"压字段"省掉其中 4 条。
- **pad 分支不是标量分支**：它和 `DataCopy` 的区别在 MTE2 指令的描述符与搬运形态，不在标量指令流里 ⇒ 把 `DataCopyPad(48)` 换成 `DataCopy(64)` 对**标量**指令数的贡献是 0，只对 MTE2 指令形态有影响。

### 1.5 两处独立交叉账（不是本报告的新算法）

| 出处 | 原话/读数 | 与本表对比 |
|---|---|---|
| `ops/radius/v1923-dma-tiling/NOTES.md` L49（**本形态的引入者**） | 「UB 标量读 ≈ **7.4 cycle/次**（`radius.cpp:1560` v867 注释；**12 次 ≈ 89 cycle ≈ 0.06 µs**）」 | 本表 107.8 cycle / @@C_US@@ µs ⇒ 同量级、偏保守 18%（本表另计了 9 条常量写与 flag） |
| `ops/radius/v2124-us4-fastentry/NOTES.md` L82–L85（**唯一变量的作者自己**） | 「省下的是 **9 条标量初始化 + pad 分支** … 量级 **≈ 70 cycle ≈ 0.04 µs / 核**」 | 本表「最宽模型」66.6 cycle / @@B_US@@ µs ⇒ **逐位吻合** |

> ⚠️ 保留项：`WaitFlag<MTE2_S>` 里 DMA 的**固定传输延迟**未标定（仓内无这个数）。
> 它**不计入任何 Δ**，因为 **48 B / 64 B / 32 B 三种形态都各要一次 DMA ＋ 一次事件**，它是"所有形态的共同本钱"，不是可删项。
> 它的后果只有一个：整段入口的真实价可能略高于 @@C_US@@ µs。**这不改变结论** —— 可删的部分（9 条常量写 + pad 分支）与它无关。

---

## §2 Δµs 算式与结论

### 2.1 换算基数（先钉死三个常数，后文全部由它们推出）

- 时钟 **1.8 GHz** ⇒ `1 cycle = 0.0005556 µs`，`1 µs = 1800 cycle`。
- **per-core cycle 才对应 wall-clock µs**：tiling 读**每核各做一次、20 核并行** ⇒ 每核付出的 cycle 数**直接就是** wall-clock 增量，**不除 20、不乘块数**。
- c1 现值 `t = @@T_C1@@ µs`（`build/TILING_ABI_1203.md` L79 同刻读数），`tbest_c1` 反解 = **@@TB@@ µs**（校验见 2.3）。

### 2.2 算式

```
Δcycle(pad 路径) = 5(DataCopyExtParams) + 4(DataCopyPadExtParams) = 9 条编译期常量写
                   × 1 cyc/条（立即数或寄存器写）                =   9.0 cycle
                 + 0（pad 分支不占标量指令）                      =   0.0 cycle
                 ──────────────────────────────────────────────────────────
                 Δµs = 9.0 / 1800                             =   @@A_US@@ µs     ← 正确模型

最宽口径（v2124 自己用的 7.4 cyc/条）:  9 × 7.4 = 66.6 cycle ⇒ @@B_US@@ µs
整段入口（对照上界）:  12×7.4(读) + 9(常量写) + 6(构造) + 2(flag) + 2(DMA 发射) = 107.8 cycle ⇒ @@C_US@@ µs
```

### 2.3 门槛反解（复核 lead 的 −0.56 µs）

`score = 100/(1+ln(t/tbest)/ln1.5)`，8 格等权 ⇒ **单格 +0.5 均分 = 该格 score +4.0**。

- 以 `t = @@T_C1@@`、`tbest = @@TB@@` 迭代：`score(7.170) = @@S0@@`、`score(6.610) = @@S1@@` ⇒ **+0.5000 均分**，需 **−@@NEED@@ µs = −7.81%**。
  ⇒ **lead 的「c1 需 −0.56 µs」复核通过。**
- 同一个 `tbest = @@TB@@` 同时复现 `AGENTS.md` §0.2 表里 c1 的两个数：**每 1% 提速 = +@@PCT1@@ 均分**（表里 0.056）与 **−7.8% 换 +0.5**。
  ⇒ 三个独立锚点自洽，`tbest` 没有用错套。
- 需要 `@@NEED@@ µs` = **@@NEED_CYC@@ cycle**，相当于把入口那 12 次读的单价从 7.4 抬到 **≥84 cycle/次** 才够 —— 而那是 GM 标量读（73）的量级；现在的形态已经是 DMA ＋ UB 读（`v1923`），退不回 GM 读（退了要 +5.63 µs）。

### 2.4 结论（二选一，不模糊）

> ## **按算术即死。**

四条理由按硬度排：

1. **就算兑现也验收不了**：最宽口径 @@B_US@@ µs **< 0.05 µs**（c1 逐格重复性）⇒ 真机读数无法区分"省了"与"窗口漂移"。`AGENTS.md` §0.7 第 5 条与 `FACTS.md` §27 本来就规定：该量级不得单独用来放行或否决一个包。
2. **量级不够**：@@B_US@@ / @@NEED@@ = **@@RATIO_B@@%**；正确模型 @@A_US@@ / @@NEED@@ = **@@RATIO_A@@%**。⇒ 差 **15.1 倍 / 112 倍**。
3. **整条线封顶**：整段入口全删 = @@C_US@@ µs ⇒ 四格合计 **@@C_Q@@ 均分**，是门槛的 **@@RATIO_C@@%**。
   ⇒ **封的是"tiling 结构体形态 / 入口搬运原语"这一族**（`DataCopyPad(48)` → `DataCopy(64)` → `DataCopy(32)` → 位域压缩 → 向量化 12 次读），不是单否 v2124。
4. **分母侧的物理理由**：`t0(20) = 5.090 µs` 里，我们能看见的 tiling 读只占 **≈1.2%**（0.06 / 5.09），其余是框架序言；而 `tbest_c1 = @@TB@@` 比我们自己的地板 `t0(20)+prep = 6.471 µs` 还低 **2.31 µs** ⇒ **µs 四格与 tbest 的差距，根本不在"我们自己写的那几行入口"里**（`AGENTS.md` §0.1 第 3 条同结论）。

---

## §3 v2124 的 64 B 形态为什么必须否

### 3.1 它做了什么

- `ops/radius/v2124-us4-fastentry/op_kernel/radius_tiling.h` **L35–L43**：`RadiusTilingData` 尾部追加 `uint32_t rsv0; rsv1; rsv2; rsv3;` ⇒ **16 字段 = 64 B**，`static_assert(sizeof(RadiusTilingData) == 64u, "v2124: RadiusTilingData 必须是 16 x 4 B");`
- kernel 侧：删掉 `DataCopyExtParams`/`DataCopyPadExtParams` 共 9 条初始化，把 `DataCopyPad(tilUb, tilGm, cpTil, padTil)` 换成 `DataCopy(tilUb, tilGm, 16u)`（16 字 = 64 B）。
- host 侧：把 4 个 `rsv` 显式写 0（它的 NOTES L34 声称「不存在"读了未初始化 GM"」）。

**md5 复核（我实际算的，不是抄背景）**：

| 包 | `op_kernel/radius_tiling.h` md5 | 字段 / 字节 |
|---|---|---|
| `v2124-us4-fastentry` | `9dfd30f49557eaaba1e90bf61655f56f` | **16 / 64 B**（头部自带 `static_assert == 64u`） |
| `v2125-us4-c8unlock-div32` | `1036a15004028cf2b3069319c56a7618` | 12 / 48 B |
| `v2335-us4-fma`（今天在跑） | `1036a15004028cf2b3069319c56a7618` | 12 / 48 B |

⇒ **64 B 形态一次都没往下传**，今天不在任何包里（与交接背景一致，此处是我独立复核的结果）。

### 3.2 理由一（决定性）：收益 0，且低于噪声带

见 §2：最宽口径四格合计 **@@B_Q@@ 均分**，不到门槛的 **@@RATIO_B2@@%**，且 **@@B_US@@ µs < 0.05 µs**。

**它自己的预登记判据已经判它死** —— `v2124` NOTES **L84–L87** 原文：

> 「量级 **≈ 70 cycle ≈ 0.04 µs / 核**；8 个格每次都要付 … ⇒ **≈ −0.03 … −0.08 µs / 格**」
> 「折均分：… ⇒ 全表 **≈ +0.1 均分**」
> 「**⚠️ 诚实结论：这低于"+0.5 才发"的门槛，它不是一个新的提速机制，而是一次冗余删除**」

⇒ **这发从来没有通过它自己的预登记判据**，今天用同日 `tbest` 复算也只到 @@B_Q@@，结论不变。

### 3.3 理由二：它把整个入口押在一条**从未被验证**的 ABI 性质上

- **实测事实**：`build/TILING_ABI_1203.md` **L10** 原文 ——「**`RadiusTilingData` 追加在末尾的第 13 个字段（`probeMode`，offset 48）永远不会被搬到 kernel；kernel 里读到的恒为 0。**」
  （证据链：`v2343`/`v2343b` 两发同码只差 host 一个字符，sid `6b116d2d85ad43bbe0e1ee4a` / `6b11730d85ad43bbe0f982e7`，8/8 Pass **且输出与父包逐位相同**；探针分支一旦执行必 WA。）
- **机制**（该文件自定为推断）：**L52**「52 不是 32 的倍数，48 是 ⇒ **最可能是平台/GE 侧把 tiling 长度按 32 B 对齐后向下截断。**」
- **它自己承认缺的东西**：**L54**「⚠️ **这是推断，不是实测**：我没有平台侧源码。」
- **最关键的一行**：**L108–L109** 原文 ——「tiling 截断的确切规则（32 B 对齐？还是"只搬前 12 个注册字段"？）—— 两者都预测 offset 48 读 0，**判别方法：造一个 `sizeof == 64` 的结构体，看 offset 48–63 是否可读。但那要改产线结构体，代价高，暂不立项。**」

⇒ **v2124 恰好就是那个被文档点名「代价高、暂不立项」的实验。** 它把 48→64 改了产线结构体，然后**默认**"offset 48–63 一定可读、且一定在界内"。
一个上限 @@B_Q@@ 均分的瘦身，要求一条**从未验证过的平台搬运语义**成立 —— **风险收益比不成立**。

### 3.4 关于「越界」：必须分级，别让错误的理由进台账

两种平台机制假设对「越界」的判定**相反**：

| 平台机制假设 | offset 48–63 的内容 | 64 B `DataCopy` 是否越界 |
|---|---|---|
| **H1**：长度按 32 B **向下截断**（`TILING_ABI` L52 倾向这一条） | 64 本身是 32 的倍数 ⇒ 登记仍是 64 B ⇒ 可读，且 host 显式写过 0 | **不越界** |
| **H2**：只搬"前 12 个注册字段"、长度按 48 B 计 | 未写 ⇒ 内容未定义 | **越界 16 B**（能否触发故障未知） |

⇒ **现有证据无法判定是 H1 还是 H2**（`TILING_ABI` 自己只在 L54 说"最可能"）。
⇒ **不能把 v2124 记成「越界必炸」。** 在 H1 下它大概率功能安全 —— v2124 NOTES **L58–L60** 的反驳（「48 B 的旧形态其实已经读了 64 B：官方宏对 48 B 结构体的取整结果就是 64 B」）是**站得住的**；`TILING_ABI` 观察到的"offset 48 读到 0"也与"64 B 零填充窗口"自洽。

**但它仍然必须否**，因为：① 收益 0（§3.2，决定性）；② 要发它，就必须先花一发判题去测"64 B 结构体的 offset 48–63 可不可读"，而这一发的信息价值 ≈ 0（只为一条上限 @@B_Q@@ 均分的瘦身服务，且测出来无论哪个答案都不改结论）。

> 📌 **给台账的一句话**：v2124 的 64 B 形态应记作「**ABI 安全性未判定**（H1 下不越界、H2 下越界），**不得作为任何 "tiling 可以加字段/可以读 64 B" 结论的依据**」——而不是「越界已被证明」。
> 记错的代价是：今后会拿一条假证据去错杀/错放别的 ABI 方案。

---

## §4 这条线为什么关闭 / 什么新证据能让它重开

### 4.1 关闭理由（三条，全部可由 §2 的算式复现）

1. **分母不对**：入口读是**每核一次**，c1 机身是 `985 cycle/查询 × 3.947 查询/核 ≈ 3 890 cycle/核`（`TILING_ABI_1203.md` L89）⇒ 整段入口 107.8 cycle 只占机身 **2.8%**，而且它在 `t0` 里、根本不在机身里。
2. **收益空间已被自己的价目封死**：12 次 UB 标量读是入口唯一的大项（88.8/107.8 = **82%**），而它**已经是仓内最便宜的标量读形态** —— `v1923` 正是用它替掉了 12 次 GM 标量读；那笔钱已经赚过了（`v469` 实测 12 条 GM 读 = **+5.63 µs @c1**，见 v1923 NOTES L49–L51）。**入口这条路上已经没有第二个 5 µs 级的钱。**（今天的形态在 `v2335` L5896 的 `static_assert` 注释里就写着 `v1923:` 血统。）
3. **验收不可能**：最大可兑现 @@B_US@@ µs < c1 的 ±0.05 µs 重复性 ⇒ 这条路连"发了能不能读出来"都过不了，不只是"值不值"。

### 4.2 关闭范围（精确，不要扩大化）

- **关闭**：「改 tiling 结构体形态 / 改入口搬运原语」这一族 —— `DataCopyPad(48)` → `DataCopy(64)` → `DataCopy(32)` → 12 字段位域压缩 → 向量化那 12 次读。依据：§2.4 第 3 条，**整段删除的上界 @@C_Q@@ < +0.5**，故族内任何形态都不可能过门槛。
- **不关闭**（别混进来，它们与本报告无关）：
  ① 每**查询**一次的 V→S 往返（985 cycle/查询 的嫌疑，`v2346-vsprice` 正在测）；
  ② 机身内部的算法替换（cells 臂 / query-tile 等）；
  ③ `t0(20)` 里的**框架序言** —— 那部分不是我们代码，"宏换手写 DMA"这一招已由 `v1923` 做过。

### 4.3 什么新证据能让它重开

**必须满足下列任一条（按可实现性排）**：

1. **入口那 12 次读的实测价被证明 ≥ 24 cycle/次**（现在按 7.4 计；24 × 12 = 288 cycle = 0.16 µs）。
   依据：若 `v2346-vsprice` 一类仪器读出"一次真 V→S 往返 ≥ 100 cycle"，则"UB 标量读在入口处不被流水掩盖"这一条就成立，12 次读的价要重标。
   ⚠️ **但即便这条成立，pad 路径（9 条常量写）仍不受影响** ⇒ 重开的是"整段入口"，**不是 v2124**。
2. **一条新的、每核 ≥ 0.5 µs 的入口开销被测量出来**（例如 tiling 读其实是 GM 标量读、或框架序言在 µs 格远大于 5.09 µs）。
   证法：同一包里把入口段替换成 `constexpr` 常量（等价于"tiling 恒为这些值"），与真包同窗 A/B；若 4 个 µs 格同降 ≥0.3 µs ⇒ 重开。
   ⚠️ 这一发**改语义**（写死常量），只能当仪器，不许当提交包。
3. **门槛算术本身变了**：`tbest_c1` 继续下降，直到 `+0.5 均分` 只需 ≤0.1 µs。按 §2.3 的公式这要求 `t/tbest ≈ 1.02`（现在是 **@@RATIO_T@@**）⇒ 短期不可能，只作为形式条件登记。
4. ~~`TILING_ABI_1203.md` §8 的两个未决问题被钉死~~ —— **这不构成重开理由**。它只能让 §3.4 的"未判定"注记作废（变成"确定安全"或"确定越界"），**不改变收益为 0**。

---

## §5 `v2124` 这发应当怎么处置

### 建议：**(c) 归档 ＋ (a) 不再发。明确反对 (b) 改造后发。**

| 选项 | 判定 | 理由 |
|---|---|---|
| (a) 不再发 | ✅ **采纳** | 收益 @@B_Q@@ 均分 < +0.5；且 @@B_US@@ µs < c1 的 ±0.05 重复性 ⇒ 发了也读不出、也验收不了 |
| (b) 改造后发 | ❌ **反对** | 两个改造方向都已算死：压 32 B = @@D_Q@@ 均分（@@D_US@@ µs）、保持 64 B 只换原语 = @@B_Q@@ 均分；**都 < +0.5，且都 ≤ 噪声带** |
| (c) 归档 | ✅ **采纳** | 保留为"反向标本"：证明"删 9 条参数初始化"这条路的天花板在哪 |

### 五条理由

1. **它自己的预登记判据已经判它死**（NOTES L84–L87 原文见 §3.2：≈0.04 µs/核 ⇒ 全表 ≈ +0.1 均分 ⇒「低于 +0.5 才发的门槛」）。今天复算上界 @@B_Q@@，结论不变。
2. **它的"二次价值"是空的**。NOTES L88–L89 说价值之二是"为后续入口再瘦腾出形态基础"。但：
   ① 入口的大头是那 12 次 `GetValue`（82%），**64 B 形态一条也没省**；
   ② NOTES L101–L102 **自己就把"向量化这 12 次读"列为第二个变量并否掉**；
   ③ 父包已经有 `v1923` 的 DMA 形态 ⇒ 没有可继承的形态红利。
3. **为什么不改造后发**：见上表 (b)。32 B 压缩形态（12 字段进 8 字）要动 **host 12 处写 ＋ kernel 17 处 `td.` ＋ 29 处 `args_.` ＋ 10 处 `td_` ＋ 13 条 `static_assert`**（我 grep 的实际计数），换 **@@D_US@@ µs**（四格 @@D_Q@@ 均分）—— 这是本报告**唯一没做**的工程（因为第一步就否了），也是**明确不建议做**的工程。
4. **不发也不损失任何信息**。它想回答的问题（"框架宏 vs 手写 DMA 谁便宜"）已经由 `v1923` 的形态回答过了；
   `v2124` 只是在同一形态上再删 9 条常量写，**信息增量为零**（`v1923` 的预登记判据 2 就是"四格全 `|Δ|<0.15 µs` ⇒ 连 DMA 形态一起永久关闭"）。
5. **归档时写什么**（供台账使用）：
   > 「`v2124-us4-fastentry`｜sid **未发**｜唯一变量 = tiling 结构体 48→64 B ＋ `DataCopyPad`→`DataCopy(64)`｜
   > **因算术否决（上界 @@B_Q@@ 均分 < +0.5 门槛，且 @@B_US@@ µs < c1 ±0.05 重复性）永久搁置：不直接发，也不改造后再发**｜
   > 64 B ABI 安全性 **未判定**（H1 不越界 / H2 越界），不得作为 ABI 结论引用｜md5 `9dfd30f49557eaaba1e90bf61655f56f`（tiling.h）。」

6. **若将来真要做 §4.3 第 2 条那个仪器（常量入口 A/B）**：**用新包号另立**，不要把 `v2124` 改造后发 —— 那会把"仪器"和"提交"混进一发，违反"一发一个变量"。

---

## §6 自检与证据索引

**边界自检**

- 未发炮、未调用 `tools/cannjudge.py` / `build/fire_pkg.py` / `build/devlab9502.py`；未 `git add/commit/merge/rebase/push`。
- 只写了两处：本报告 `build/tilcost_REPORT.md` ＋ 生成脚本 `build/tilcost_mk.py`。**未创建** `ops/radius/v2362-til32/`（第 1 步即否，按纪律不建包）。
- 未改动任何既有包 / `tools/` / `docs/` / `refs/` / `data/` / `.secret/` / 既有 `build/*.py` / `AGENTS.md`。
- 编码：`python -X utf8 -B` 生成，`newline='\n'` 显式写出 ⇒ `\r\n == 0`、无 BOM、无 `\ufffd`、无控制字符（脚本末尾逐项断言，不通过即非零退出）。
- **零实测**：本报告不含任何我自己的判题读数；`[实测锚点]` 全部指向仓内已有真机出处（见下）。

**引用行号索引**

| 用途 | 位置 |
|---|---|
| 入口逐字代码 | `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` **L5922–L5953** |
| 13 条 ABI 断言 | 同上 **L5896–L5908** |
| `SetTiling` 接线 | 同上 **L5716–L5734**（`td_ = td;` L5717，`args_.` 逐字段 8 条 L5718–L5732） |
| 12 字段定义 | `ops/radius/v2335-us4-fma/op_kernel/radius_tiling.h` L9–L28 |
| 单价律 | `AGENTS.md` L193（GM 标量读 73 / UB 标量访问 7.4 / 掩码字 15.5） |
| 7.4 的唯一真机出处 | `FACTS.md` §56.3（L4482–L4484）＝ `radius.cpp` L1560 的 v867 注释「64 × 7.4 ≈ 474 cycle/查询」 |
| 本形态的引入与自账 | `ops/radius/v1923-dma-tiling/NOTES.md` L9–L11、**L49**、L63–L66 |
| v2124 自账与预登记 | `ops/radius/v2124-us4-fastentry/NOTES.md` **L80–L97**；64 B ABI 在 `op_kernel/radius_tiling.h` **L29–L43** |
| 平台截断反证 | `build/TILING_ABI_1203.md` **L10 / L46–L55 / L103–L109** |

**§2 全部数字的可复现命令**

```
$env:PYTHONUTF8='1'; python -X utf8 -B build/tilcost_mk.py
```
（脚本内重算全部数值并断言：tbest 反解残差 < 1e-9、四档 Δµs、四格均分合计；模板里的占位符必须全部被替换，否则非零退出。）
'''

rep = {
    '@@A_US@@': '%.4f' % A_us, '@@A_C1@@': '%+.4f' % A_c1, '@@A_Q@@': '%+.4f' % A_q,
    '@@B_US@@': '%.4f' % B_us, '@@B_C1@@': '%+.4f' % B_c1, '@@B_Q@@': '%+.4f' % B_q,
    '@@C_US@@': '%.4f' % C_us, '@@C_C1@@': '%+.4f' % C_c1v, '@@C_Q@@': '%+.4f' % C_q,
    '@@D_US@@': '%.4f' % D_us, '@@D_C1@@': '%+.4f' % D_c1, '@@D_Q@@': '%+.4f' % D_q,
    '@@NEED@@': '%.3f' % NEED,
    '@@NEED_CYC@@': '%.0f' % (NEED * 1800),
    '@@RATIO_A@@': '%.1f' % (us(C_PAD_LO) / NEED * 100),
    '@@RATIO_B@@': '%.1f' % (B_us / NEED * 100),
    '@@RATIO_B2@@': '%.1f' % (B_q / 0.5 * 100),
    '@@RATIO_C@@': '%.1f' % (C_q / 0.5 * 100),
    '@@T_C1@@': '%.3f' % T_C1,
    '@@TB@@': '%.4f' % TB,
    '@@S0@@': '%.3f' % score(T_C1, TB),
    '@@S1@@': '%.3f' % score(6.610, TB),
    '@@PCT1@@': '%.4f' % PCT1,
    '@@RATIO_T@@': '%.3f' % (T_C1 / TB),
}
for k, v in rep.items():
    T = T.replace(k, v)
assert '@@' not in T, '占位符未替换: ' + T[T.index('@@') - 40:T.index('@@') + 40]

# 数值一致性断言（写盘前就炸，不写错数）
assert abs(A_us - 0.0050) < 1e-4 and abs(B_us - 0.0370) < 1e-4
assert abs(C_us - 0.0599) < 1e-4 and abs(D_us - 0.0534) < 1e-4
assert B_q < 0.5 and C_q < 0.5 and D_q < 0.5, '四档都必须 < 0.5 均分'
assert B_us < 0.05, '最宽口径必须 < c1 的 ±0.05 重复性'

out = 'build/tilcost_REPORT.md'
data = T.encode('utf-8')
if data.startswith(b'\xef\xbb\xbf'):
    data = data[3:]
assert b'\r' not in data, 'CRLF/CR 出现'
assert b'\xef\xbf\xbd' not in data, 'U+FFFD 出现'
txt = data.decode('utf-8')
bad = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert not bad, '控制字符 %r' % bad
assert txt.count('```') % 2 == 0, '代码块未闭合'
with open(out, 'wb') as f:
    f.write(data)

print('WROTE %s  %d B  lines=%d  CR=%d  BOM=no  FFFD=0  ctrl=0'
      % (out, len(data), txt.count('\n'), data.count(b'\r')))
print('tbest_c1=%.4f  need=%.3f us (%d cyc)  A=%.4f/%.4f cyc-us  B=%.4f  C=%.4f  D=%.4f'
      % (TB, NEED, NEED * 1800, C_PAD_LO, A_us, B_us, C_us, D_us))
print('quad: A=%+.4f  B=%+.4f  C=%+.4f  D=%+.4f  (gate=+0.5000)' % (A_q, B_q, C_q, D_q))
