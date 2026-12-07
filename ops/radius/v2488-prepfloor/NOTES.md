# v2488-prepfloor —— `prep` 探针（仪器包：prep 跑完即 `return`）

> ## 🔴 本包是**仪器包，不是候选包，不许当候选发**。
> 它**故意不写正确输出**：所有查询一条都不跑，`out` 只被写了一个 `out[0]`。
> 判题结果**必然**是 `c1` 有读数（WA/错值）、`c2–c8` 全部 `Skipped` —— 这是**设计目标**，不是缺陷。
> 它的唯一用途：把「今天这个内核的 `prep` 到底多少 µs」量出来（`c1 − t0(20)`）。

## 1. 血统与体积

| 文件 | 父包 `v2474-t4tab` | 本包 `v2488-prepfloor` |
|---|---|---|
| `op_kernel/radius.cpp` | `32694787deb8caa92c9d4a453742e316` / 341 346 B | **`487224998f3b2e098c24b9ec3078e97e` / 345 444 B**（+4 098 B） |
| `op_host/radius.cpp` | `3a9117f4cbec71b55c9dc38203abcd38` / 22 801 B | 逐字节同（**未改**） |
| `op_kernel/radius_tiling.h` | 1 562 B | 逐字节同（**未改**） |
| `op_kernel/tiling_key_radius.h` | 3 430 B | 逐字节同（**未改**） |

四文件合计 **373 237 B < 390 000**、`op_kernel/radius.cpp` **CRLF 0**、控制字符 0、`U+FFFD` 0；
`workspace[0]` 严格 **0**（host 逐字节同 ⇒ `GetWorkspaceSizes(1)[0] = 0` 不变）；
`PRINTF` / `printf` / `getenv` 计数均为 **0**；未引入任何 `unsigned ↔ 浮点` 强转。

## 2. 唯一变量（到行，行号=本包 `op_kernel/radius.cpp`）

在 `RadiusSmallDirect` 内，**prep 的最后一项之后、第 1 条查询的第 1 条向量 op 之前**插入测量块并 `return`。
除下面这几处外，全文与父包逐字节同。

| 行 | 改动 |
|---|---|
| **2442–2449** | 新增 `constexpr int32_t PREP_CUT = 0;`（三档开关，见 §4） |
| **2456–2470** | `x` 点 DMA 外包 `if constexpr (PREP_CUT != 2) { … }` |
| **2475** | `yUb` 加 `(PREP_CUT != 2) &&`（c 档不发 `y` DMA） |
| **2498 / 2529** | 造表段外包 `if constexpr (PREP_CUT != 1) { … }` |
| **2533–2539** | fp16 `Cast(raw, rawH, …)` 外包 `if constexpr (PREP_CUT != 2) { … }` |
| **2545 / 2585** | 解交错段外包 `if constexpr (PREP_CUT == 0) { … }` |
| **2603–2632** | **新增测量块**：`PipeBarrier<PIPE_ALL>` → 读 prep 产物 → `a.o0[0] = (int64_t)prepWord` → `return true;` |

⇒ `return` 之后（L2634 起，查询批次循环 `for (qcur…)` 全部）成为**不可达死码**，这是本包的性质，不是删代码失误。

## 3. `prep` 边界：逐项切在哪几行

**右边界 = L2632 `return true;`**，它紧跟在 L2603 的测量块里第一句 `PipeBarrier<PIPE_ALL>`（L2616）之后。
按题面给的 `prep` 定义逐项落位：

| # | prep 项 | 本包行号 | 切点说明 |
|---|---|---|---|
| 0 | tiling 结构体读取 | 入口 `radius()` L5980–6011（`DataCopyPad`→`GetValue`×12），在 `RadiusSmallDirect` **之前** | 它在被测窗口**内部**（判题从核启动计时），所以 `c1 = t0 + prep + 探针` 仍然成立 |
| 1 | `SetValue` 初始化 | L2500–2503（`ixf`/`ixs` 各 8 项） | 含在造表段内 |
| 2 | `Duplicate` 掩码常量（`DD==2`） | L2508–2512（`pmsk` 偶/奇 lane） | 含在造表段内 |
| 3 | 造索引表（8 轮 `Adds` 倍增） | L2520–2528（`S_V` + `for (sp=8; sp<nvu; sp<<=1)`） | **造表最后一项**在 L2526 |
| 4 | `x` 点数组 `DataCopy` | L2457–2469（`raw`/`rawH`） | 在造表之前发射，与造表重叠 |
| 5 | `y` 点数组 `DataCopyPad` | L2477–2495（`rawY`/`rawYu`） | 紧随 `x` 发射 |
| 6 | fp16 点解码 `Cast` | L2534–2538 | `MTE2_V`（L2531–2532）之后 |
| 7 | 解交错 de-interleave | `DD==2`：L2552–2563（`GatherMask`×2 + 毒尾）；`DD==3`：L2567–2569（`Gather`×3） | **prep 的最后一项**（L2580 `Gather` / L2563 `GatherMask`） |
| 8 | `y` 就绪等待 | L2587–2601（`MTE2_S` / `V_S`） | prep 的最后一道同步 |
| — | **切点** | **L2616 `PipeBarrier<PIPE_ALL>` + L2632 `return true;`** | 之后首个 op 是 L2740 附近批次循环里的 `RadiusLoadPoint`/`Adds` ⇒ 第 1 条查询 |

**为什么这等于「prep 跑完」而不是「prep 被优化掉」**：见 `build/prepmeter/REPORT.md` §2（两条独立保险：`PIPE_ALL` 排干 + 产物写 GM）。

## 4. `constexpr` 三档怎么切（三档只能发一种）

```cpp
constexpr int32_t PREP_CUT = 0;   // L2449
```

| 档 | 值 | 跑什么 | 跳过什么 | `out[0]` 读的产物 |
|---|---|---|---|---|
| **a（默认）** | `0` | prep 全跑完：造表 + 点 DMA + 解交错 | — | 解交错输出 `c0[0]`（L2621） |
| **b** | `1` | 只做点 DMA（`x`/`y` 两个数组 + `Cast`） | 造表（L2498–2529）、解交错（L2545–2585） | 点 DMA 落地值 `raw[0]`/`rawH[0]`（L2624/2626） |
| **c** | `2` | 只做造表（含 `SetValue`/`Duplicate`/倍增） | 点 DMA（L2456–2495）、fp16 `Cast`、解交错 | 造表产物 `ixf[0]`（L2629） |

**默认发 a**（信息量最大：`a − t0(20)` 就是今天的 `prep` 总额）。
**切档只改 L2449 一个数字**，其余由 `if constexpr` 编译期整段裁掉，三档互斥、不会同时存在两档代码。
推荐用法：先发 a；若 a 的结果显示 `prep` 里有大项，再发 b / c 把「点 DMA」与「造表+解交错」拆开（每次只发一档）。

## 5. 预登记判读表（这是**判读表**，不是收益表）

`prep = c1 − t0(20)`，其中 `t0(20) = 5.090 µs`（`v623-entryfloor`，判题机 c1 单格，2–8 全 Skipped），
且本包的探针自开销（1 道 `PIPE_ALL` ≈1.04 cycle + 1 次 UB 标量读 7.4 cycle + 1 次 8 B GM 标量存）**< 0.02 µs**，可忽略。

| `c1` 观测 | 结论 | 动作 |
|---|---|---|
| **5.0–5.5** | 今天的 `prep` ≈ **0.3 µs** ⇒ 冲刺线不存在（1.381 是老内核口径） | **立即停手**，改打别的格 |
| **5.5–6.0** | `prep` ≈ **0.5–1.0 µs** ⇒ 可榨 0.5–0.9 µs | 值 +2~+4 均分，继续但别押全部 |
| **6.0–6.7** | `prep` ≈ **1.0–1.7 µs** ⇒ 老口径成立 | 值 +10 均分，全力压 `prep` |
| **≥ 6.7** | 有额外串行项没被识别 ⇒ 本模型漏项 | **先查再动**（先排除：c1 是否真的进了 `RadiusSmallDirect`、blockDim 是否 20、是否还有别的入口项） |

## 6. 门禁结果（本机口径）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义/编译门 | `python -B build\v2202_suite\run_suite.py v2488-prepfloor` | **34/34 PASS**、`RESULT: PASS`、编译 9.85 s。⚠️ **这是盲区**：该门的冻结驱动调 `RadiusRunRange<DD,FP16>`，第 3 模板参 `SMALL_US` **默认 false** ⇒ **薄路径一次没进**，所以它只证明「编译过 + 没崩 + 别的路径没动」，不证明探针被跑到 |
| 判题拓扑门（bn=40） | `python -B build\uslean2\harness_uslean32.py v2488-prepfloor --bns=40` | **不崩**（`RESULT: FAIL`、`14/102 PASS` 是**预期**）。关键读数：**89/102 行 `Σnq==m`**（`薄路:call=40 ok=40`，即 40/40 核都真的跑完 prep 并 `return true`）；失败样式 = `q0[s0] got(<prep 产物>, 424242) gold(...)` ⇒ `out[0]` 写了 prep 产物、其余槽是 harness 哨兵 ⇒ **探针位置正确且 prep 真执行**。崩溃关键词（`崩/CRASH/Runtime/error/timeout`）计数全 **0**；`14 PASS` 全是薄路径**没兑现**的形状（`n>2048` / `seg` / 闸门拒），它们走厚路径所以照常 PASS。原始输出存档 `build/prepmeter/_uslean_run.txt` |

判题预期：**c1 有读数（WA）、c2–c8 全部 `Skipped`**。这与 `v623-entryfloor` 量 `t0` 的口径完全一致。

## 7. 风险与已排除项

- **c1 是否进 `RadiusSmallDirect`**：host `SMALL_US = wide_axis ? 0 : 1`，µs 四格恒 1；入口快路（`radius()` L6013 `if constexpr (SMALL_US)`）先试 `RadiusSmallDirect`，失败再经 `Process → RadiusRunRange<SMALL_US=1>` 再试一次 ⇒ **两条路都落到同一个函数**，探针必被命中。bn=40 实测 `ok=40/40` 已验证。
- **32 B 写粒度**：`a.o0[0]` 是 **int64 标量 GM 存**（8 B，8 B 对齐），不走向量/`DataCopy` 的 32 B 落盘路径 ⇒ 不需要凑满 32 B。
- **`unsigned ↔ 浮点` 强转**：本包新增代码**零浮点强转**，b 档读 fp16 用 `(int32_t)(uint16_t)`（无符号→有符号整数，合规）。
- **不许用 `PRINTF`/`getenv`**：均未使用（计数 0）。
