# v2442-tplkt-aiv —— 唯一变量：用**有效通道**把三个 tiling key 的核函数类型钉成 `AIV_ONLY`

> **状态：未发。**
> 血统：`ops/radius/v2335-us4-fma`（当前基线，衍生均分 38.83）
> `op_kernel/radius.cpp` **340 492 B** md5 `6C4387B2B496C7750AF718932CE9B9D9`（**逐字节不动**）
> `op_host/radius.cpp`   **22 801 B** md5 `3A9117F4CBEC71B55C9DC38203ABCD38`（**逐字节不动**）
> `op_kernel/radius_tiling.h` **1 562 B** md5 `1036A15004028CF2B3069319C56A7618`（**逐字节不动**）
> `op_kernel/tiling_key_radius.h` 3 430 B → 新增（**唯一变量**）
> 四文件合计 **< 369 000 B**（限 390 000）

---

## 1. 唯一变量（具体到文件与行）

`op_kernel/tiling_key_radius.h` 里三条 `ASCENDC_TPL_ARGS_SEL(...)`，**每条在最后一个参数位置、后跟 `,`**，各加一行：

```
ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
```

覆盖的三条 = 全部 6 个合法 key（`{SMALL_US=1,USE_CSR=0}` / `{0,0}` / `{0,1}`，各 × {FLOAT, FLOAT16}）：
- (a) `SMALL_US=1, USE_CSR=0` —— µs 四格（c1/c2/c7/c8）
- (b) `SMALL_US=0, USE_CSR=0` —— ms 但进不了 CSR（c3/c6）
- (c) `SMALL_US=0, USE_CSR=1` —— ms 且能进 CSR（c4/c5）

`{SMALL_US=1, USE_CSR=1}` 语义上不可能，本包照旧不生成 key ⇒ **覆盖仍然"恰好"是 6 个**（`AGENTS §4(a)` 的硬要求：host 能选到的每个 key 都必须在 SEL 里）。
**`op_host/radius.cpp` 一个字节都不改**（`ASCENDC_TPL_SEL_PARAM` 没有类型参数）。

**写法依据（逐字照抄真机先例，不是我自己推的）**：
`refs/others/code/op_kernel/tiling_key_linalg_pinv.h` L17 / L18 / L19 / L24 —— 一个**实际提交过**的同平台算子，
其 `ASCENDC_TPL_ARGS_SEL(...)` 的最后一个参数就是 `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),`（该文件里 AIV_ONLY 与 MIX_AIV_1_0 / MIX_AIC_1_2 共用了 10 次）。

## 2. 机制（官方原文，为什么这不是空操作）

出处：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html>

1. **「使用 Tiling 模板编程时，需要通过 `ASCENDC_TPL_KERNEL_TYPE_SEL` 设置 Kernel 类型即可，无需再通过该接口进行设置，本接口不生效。」**
   ⇒ 我们正是 Tiling 模板编程（本文件有 `ASCENDC_TPL_ARGS_DECL` / `ASCENDC_TPL_SEL`，host 有 `ASCENDC_TPL_SEL_PARAM`）。
   ⇒ **`KERNEL_TASK_TYPE_DEFAULT` / `KERNEL_TASK_TYPE` 在我们这里是死门** ⇒ 历史上 `v177` / `v442` / `v950-aivonly` / `v960-aivonly` / `v970-tplkt` 的"零读数"
   **不是"kernel 类型与耗时无关"的证据，而是"什么都没测"**。这条通道在本仓**从未在现行基线上跑过**。
2. **「以纯 Vector 算子为例，如果以混合启动的方式执行该算子，调度器会同时启动 Vector 核和 Cube 核。然而，此时 Cube 核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销。」**
   以及 **「算子工程会通过算子使用的指令自动识别算子类型，但该功能无法区分 AIC 和 AIV 的配比，默认按照 AIC:AIV 为 1:2 的配比下发任务……自动识别功能可能失效，因为其依赖于编译优化的结果。所以推荐用户手动设置算子的核函数（Kernel）类型。」**
   ⇒ **我们就是纯 Vector 算子，且从未手动设置过类型** ⇒ 极可能是"自动识别 + 默认 1:2 混合下发"，
   一批**没有指令的 Cube 核在产生纯粹的头开销**。
3. **`blockDim` 在任何 `KERNEL_TYPE` 下都计"启动多少个 Vector 核"**（表 2 `AIV_ONLY`：「numBlocks 为 10 ⇒ 启动 10 个 Vector 核」）
   ⇒ **本包里 `SetBlockDim(block_dim)` 的语义不变**，`block_dim = min(AIV核数, m)` 再被 `wide_axis` 钳到 20 的推导不受影响 ⇒ **不是"改核数"，是"改启动类型"。**

**为什么这条能同时动八格**：`t0` 是每格都付的常数。判题机三点 `t0(1)=3.547` / `t0(20)=5.090` / `prep=1.381`，
而 `t0(20)=5.090` **高于** c1/c2/c7/c8 各自的 `tbest`（5.130 只差 0.04）⇒ 若头开销里有一块是白起的 Cube 核，
**它落在八格的公共常数上，是乘性收益**。这是目前唯一一个不改任何算法、不碰任何门、只压启动头的动作。

## 3. 为什么不是已封方向

| 已封的线 | 与本包的区别 |
|---|---|
| `v983-kt` / `v982` `AIV_ONLY`（`FACTS §15`，8/8 Pass，c1 −0.01 / c7 +0.07 / c8 +0.09 全在噪声内） | 它们改的是 `KERNEL_TASK_TYPE_DEFAULT` —— **§2 第 1 条的官方原文说明那是死门**。本包改的是 `ASCENDC_TPL_KERNEL_TYPE_SEL`。 |
| `v950-aivonly` / `v960-aivonly` / **`v970-tplkt`** | **⚠️ `v970-tplkt` 挂在 `v870-slim-mech` 旧血统上**（kernel 131 316 B / host 12 394 B，还是 `v1770` 之前的一维 tiling key），
且它的 `tiling_key_radius.h` 只有 381 B。**发它等于退回 v870 那一代**，不是本实验。本包是**现行基线 + 只加这一行**。 |
| `v2380-armtag` / `v2415-armclass`（tiling key 第 4 维） | 那些是**加轴**；本包**不加轴**，只在已有三条 SEL 里补一个**类型参数**。 |

## 4. 局部门禁的证据力（必须先说清，别自欺）

- `_suite_vec.py` 34/34 与 `nqbug_probe.py --full` 只能证明**别处没动**。
- **对 `tiling_key_*.h` 的内容零校验能力**（`AGENTS §4(d)`）：CPU stub 里 `ASCENDC_TPL_ARGS_SEL(...)` 是
  `#define ... static_assert(true,"")` 的**变参宏，会吞掉括号内的一切**，包括未定义标识符。
  ⇒ **本地全绿不证明这行能编译。**
- ⇒ 本实验的**唯一**风险与**唯一**验收标准都在判题机上：编译过不过、以及 `t0` 变不变。

## 5. 预登记判据

判题机基线（`v2335-us4-fma`）：c1 7.170 · c2 6.683 · c3 64.311 · c4 422.002 · c5 196.424 · c6 187.501 · c7 7.177 · c8 6.917，衍生均分 38.83。
逐格重复性（`AGENTS §0.6`）：c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs。

| 判定 | 条件 |
|---|---|
| **兑现**（采纳） | µs 四格**任一格**降 ≥ 0.5 µs（约 7 %），或四格均值降 ≥ 3 % ⇒ 均分 **+0.75** |
| **强兑现** | 四格均值降 ≥ 8 %（`t0` 里的 Cube 头开销被削掉一大截）⇒ 均分 **+2.0**，且 ms 四格也小幅受益 |
| **弱兑现**（仍值得记） | 只有 ms 四格降 1~3 %（大 `blockDim` 下 1:2 配比罚得更重） |
| **反证 ①（机制不存在）** | 八格全在噪声内（c1/c7/c8 各 < 0.1 µs）⇒ **「自动识别在我们的编译产物上已经是 AIV_ONLY」**，这条线永久关闭，`t0` 与 Cube 头无关 |
| **反证 ②（写法错）** | Compile Error ⇒ 用 `build\_read_compile_msg.py <sid> --grep "error:"` 取原文，记录 `ASCENDC_TPL_KERNEL_TYPE_SEL` 在本平台 `ARGS_SEL` 内的合法位置 |
| **弃臂** | 任一格 WA / RE ⇒ 立即放弃，不改、不重试 |

**单发能读出多小的真改进**：c1/c7/c8 单发可见 < 0.5 µs 的真改进（§0.6 已实测），c2 需 ≥ 0.4 µs。
⇒ 本实验的判据落在"可测"区间内，**不会出现"改了但读不出来"**。

## 6. 我最可能错在哪（诚实列出）

1. **自动识别其实已经把我们判成纯 Vector ⇒ 这行是 no-op**（→ 反证 ①）。这是最可能的结局。
2. **`ASCENDC_TPL_KERNEL_TYPE_SEL` 在 `ARGS_SEL` 里的位置/逗号不合本平台语法** ⇒ Compile Error（→ 反证 ②）。
3. **Cube 核的头开销本来就已经被平台在纯 Vector 算子上省掉了**（官方说的是"可能失效/推荐手动设置"，不是"一定白起"）。
4. 即便生效，**省的也只是 `t0` 里的常数**，不是 `prep` 也不是机身 ⇒ 八格都被同一个 0.3~1.5 µs 削一刀，**相对收益在 µs 四格最大、ms 四格最小**。

## 7. 与台账纪律

- 包内只登记**本炮自己的 sid**；本包未发 ⇒ `NOTES.md` 与本节都写「未发」。
- 未经用户明确指令**不 git add / commit / push**。
