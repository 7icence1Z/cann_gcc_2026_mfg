# 「B=1 空核 ≥3.5 µs、别人 2 µs」——入口延迟的第一性原理核验报告

> 触发（用户 2026-11-29）：「可能有办法使得 B=1 块空核低于 3.547 µs，我认为是 2 微秒左右因为别的题有人能做到这个速度」。
> 本报告**只做四件事**：① 把三个包的入口逐行钉死；② 用**全 16 题官方 tbest** 检验「2 µs」是否存在；
> ③ 用算术把 `tbest(c1)=5.130` 与 `t0(20)=5.090` 摆到一张预算表上；④ 给出 2 个能一发定性的实验。
> 结论对「把空核/小核入口从 3.5–5.1 µs 打到 2.x µs」是**否定的**，但对「µs 四格还能不能提」给出了明确的下一步。

---

## 0. 判决（先给结论，后面每条都有出处）

1. **`3.547 µs` 不是"我们的浪费"，它就是判题机的发射地板。**
   新证据（§4）：同赛事**全 16 题 × 8 用例 = 128 条官方 `tbest`**，全局最小 = **3.027 µs**（ballquery c7），
   **没有任何一条 < 3.0 µs**，< 3.5 µs 的只有 14/128。我们的空核只比**全榜最快成绩**高 **0.52 µs**。
2. 那 0.52 µs 里，可归因的部分是探针自身：`v579` 的核体做了 **2 次 tiling 标量 GM 读 + 1 次 GM 标量写**
   （`ops/radius/v579-bd1probe/op_kernel/radius.cpp:41-47`），按本仓自家的 GM 标量读单价 73 cycle/次
   ⇒ ≈146 cycle ≈ **0.08 µs**；余下是窗口差。**入口侧能抠的上限是 0.1 µs 量级，不是 1.5 µs。**
3. `5.090` = `3.547 + 19 × 0.0812` ⇒ **块税 1.54 µs**，这是"入口"里唯一可观的量；但它**已被三发判负**，不可兑现（§5.2）。
4. **入口代码已经没有剩余空间**：现行 `v2010` 入口（§1.3）**不建 TPipe、不拷结构体、不用 `GET_TILING_DATA`、无 TQue、无 SyncAll、workspace=0**，
   只有 1 次 48 B `DataCopyPad` + 1 个 `MTE2_S` 事件 + 12 条 UB 标量读。这**已经贴着官方"限制 TilingData 大小 / 避免 TPipe 在对象内"两条建议的极限**（§2）。
5. **`tbest(c1)=5.130` 与我们的 `t0(20)=5.090` 只差 0.04 µs**（§5.1 预算表）⇒ 榜首的 c1 **不可能**是"B=20 + 真活"，
   只能是 **"更少的块 + 比我们轻 3–8 倍的机身"**。**入口不是议题；机身（每查询 ~1240 cycle）才是全部议题。**
6. **「2 µs」在本平台不存在**（§4）。若它来自别的赛事/别的硬件（上届 eigh 那台、或 A2 小卡），**不可移植**。
   本平台可争取的地板是 **3.0–3.2 µs**，且要付出的代价是"删掉 tiling 读 + 输出写"——真实内核做不到。

---

## 1. 代码证据：入口到底跑了什么（逐行）

### 1.1 `v579-bd1probe`（B=1 空核 = 3.547 µs，第 279 炮，sid `6b02c5a585ad43bbe0a4a330`）

核体总共 48 行（`op_kernel/radius.cpp:30-48`），入口**全部内容**：

| 行 | 内容 | 性质 |
|---|---|---|
| `:33` | `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);` | **死门**：TPL 下不生效（AGENTS §4(a) 官方原文）；此处只证明"写了" |
| `:34` | `REGISTER_TILING_DEFAULT(RadiusTilingData);` | 编译期声明，运行时零成本（NOTES `:20-22` 已实证） |
| `:35-39` | 5 个 `(void)` 强转 | 0 |
| `:41-43` | `t = (__gm__ const uint32_t*)tiling; m = t[1]; k = t[3];` | **2 次 GM 标量读**（≈73 cycle/次） |
| `:44-47` | `if (m>0 && k>0) o0[0] = -1;` | **1 次 GM 标量写**（只为让核体不被 DCE，见 `:6-12` 注释） |

**没有**：`GET_TILING_DATA*`、`TPipe`、`TBuf`、`TQue`、`InitBuffer`、`KernelRadius::Init/Process`、`SyncAll`、workspace 访问、循环。
⇒ **"最简合法核"就是这个样子**，3.547 µs 是它的全程。

Host 侧（`op_host/radius.cpp`）：

| 行 | 内容 |
|---|---|
| `:120` | `int32_t block_dim = 1;` |
| `:122` | `context->SetBlockDim(block_dim);` |
| `:125-126` | `currentWorkspace = context->GetWorkspaceSizes(1); currentWorkspace[0] = 0;` ⇒ **workspace 严格 0** |
| `:44` | `ASCENDC_TPL_SEL_PARAM(context, DT_X);` ⇒ 我们是 **Tiling 模板编程**（一维 `DT_X`） |

`op_kernel/tiling_key_radius.h` 全文 14 行：`ASCENDC_TPL_DATATYPE_DECL(DT_X, …)` + `ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_DATATYPE_SEL(DT_X, …))`，
**没有** `ASCENDC_TPL_KERNEL_TYPE_SEL`（v983 才加，见 §3）。
`op_kernel/radius_tiling.h:9-28`：12 个 4 B 字段 ⇒ **`sizeof(RadiusTilingData) == 48`**（v1923 用 `static_assert` 钉死，见 `v2010/op_kernel/radius.cpp:4402`）。

### 1.2 `v623-entryfloor`（B=20 入口地板 = 5.090 µs，sid `6b03e80a85ad43bbe001b2cb`）

- 血统 `v616-bdmix`，**满血 kernel**（141 436 B），唯一变量 = `RadiusGridScan` 入口（`canScan` 之后、UB 布局之前）加一行
  `if (n > 0 && n < 512) { return true; }`（NOTES §1）。⇒ 它**已经**付了：`KernelRadius` 构造 + `SetTiling`(48 B 结构体拷贝) + `canScan` + **tiling 读取**，才 return。
- Host：`:149-152` `cap = wide_axis ? block_dim : 20` ⇒ **µs 四格 blockDim = 20**；`:155-156` workspace = 0。
- **只拿到 c1 一格**（`5.090`），2–8 全 `Skipped` ⇒ 这个数**只能代表 c1 单格**，不能当四格地板（AGENTS §0.1 第 1 条）。

### 1.3 `v2010-all8-unblock`（现行最好，c1 = 7.317 / c2 = 6.440）——入口全路径

`op_kernel/radius.cpp:4383-4586`，从硬件拉起核到第一条业务指令，**依次只有这 8 步**：

| # | 行 | 动作 | 成本判断 |
|---|---|---|---|
| 1 | `:4391` | `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` | **死门**（TPL 下不生效） |
| 2 | `:4393` | `REGISTER_TILING_DEFAULT(RadiusTilingData)` | 零 |
| 3 | `:4395` | 注释（**不建 TPipe、不拷结构体**） | — |
| 4 | `:4433-4444` | `LocalTensor tilUb(…,64B)` + `DataCopyPad(tilUb, tilGm, {1, 48B, …})` | **1 次 48 B MTE2** |
| 5 | `:4449-4450` | `SetFlag/WaitFlag<HardEvent::MTE2_S>(0)` | 1 个事件 |
| 6 | `:4451-4466` | 12 条 `tilUb.GetValue(i)` | 12 × 7.4 cycle ≈ 89 cycle |
| 7 | `:4469-4512` | `if constexpr (SMALL_US)` 快路闸：`GetBlockNum/GetBlockIdx` + `q0/q1 = fm*bid/bn` + 对齐外扩；命中即 `return`（**0 次 KernelRadius 构造 / 0 次 SetTiling / 0 次接缝计算**，`:4561`） | host 侧零、核内 ~30 条标量 |
| 8 | `:4569-4585` | 回落：装配 struct + `KernelRadius<DT_X,SMALL_US> op; op.Init(); op.SetTiling(); op.Process();` | 只有快路未命中才付 |

**全文 `TPipe` 出现 2 次，全在注释里（`:4395`、`:4445`）；`TQue` 0 次；`InitBuffer` 0 次。**
⇒ 「我们为了 Tiling 模板编程/TPipe 付了入口胶水」这个猜想，**在现行包上已经不成立**——这是 v1923/v1933 两发换来的。

---

## 2. `GET_TILING_DATA` / 48 B / `v1923` 的实测

- **结构体 = 48 B**（12 × 4 B，`radius_tiling.h:9-28`；`static_assert` 见 §1.3 `:4402`）。
- **官方原文**（`https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html`，
  master `98df57ee4206`，2026-11-28 构建）逐字：
  > 「TilingData 结构是 Tiling 切分信息的载体……算子会以入参的方式将 Tiling 切分信息从 Host 侧传递到 Device 侧，此时 Tiling 信息存放在 GM 上。
  > **调用 GET_TILING_DATA 宏后，会将 Tiling 信息从 GM 拷贝到 AI 处理器的栈空间上，期间会有拷贝开销**，由于 GM 访问效率较低，
  > 同时考虑到栈空间限制，需要限制 TilingData 结构大小。**拷贝耗时为 us 级别**，在小 shape 的场景下，进行此类优化收益会更加明显。」
  ⇒ 官方把这件事定性为**µs 级、对小 shape 尤其重要**，我们两件事都做了：**48 B**（12 字段，无一冗余）+ **8 字节整除**（48 % 8 == 0）。
- **`v1923-dma-tiling` 已经吃掉这一笔**：用 `DataCopyPad(48 B) + 一个 MTE2_S 事件` 替 `GET_TILING_DATA_WITH_STRUCT`（形态逐字抄 GDUT `safety_belt_violation_geometry.cpp:199-223`），
  判题实测（`build/shotlog.tsv` 2026-11-28 19:11，sid `6b0ab6e085ad43bbe0181548`）：`7.953 / 6.583 / 73.199 / 548.185 / 223.345 / 384.135 / 8.493 / 7.187`，8/8 Pass，
  **us 四格同步 −0.42~−0.55 µs**。**这是入口侧历史上唯一一笔兑现过的钱。**
- **还剩什么？** 48 B 已经是"一次 DMA 的最小块"（`blockLen` 必须 ≥ 一次搬运粒度）。剩下的唯一动作是**不读全文**：
  把"本核无查询就 return"提前到 step 4 之前——但那需要 `m`，而 `m` 只在 tiling 里。**除非**把 `m` 也编进 tiling key（键爆炸，`v385-onekey` 已判 0 收益）。⇒ **结论：48 B 已到底。**

---

## 3. `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` 到底写对没有（**写对了，且确实零收益**）

`ops/radius/v983-kt/op_kernel/tiling_key_radius.h:10-15`（全文 15 行）：

```cpp
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ),
);
```

- **写法正确**：与同平台真实提交物 `refs/others/code/op_kernel/tiling_key_linalg_pinv.h` 的 10 处用法**逐字同构**（最后一个参数 + 后跟逗号）；
  唯一轴 `DT_X` 给满两值 ⇒ 两个 key 全覆盖，满足官方"不许只覆盖一半"（AGENTS §4(a)）。
- **体积**：`322 B → 381 B`（+59 B），kernel md5 与 `v982` **逐字节相同**（`0D4312D48AC29782C3A1D51BC3DD1B5A`）。
- **读数**（`build/shotlog.tsv`，2026-11-25 14:56，sid `6b06862f85ad43bbe00853d3`，8/8 Pass）：
  `v982` c1 `8.730` → `v983` c1 `8.720`（**−0.010**）；c7 `+0.067`、c8 `+0.087`；c2 −0.140；ms 侧全在窗口内。
  预登记判据「三格同向 ≥0.25 µs」**不成立** ⇒ **通道判死**。
- 判决保持 AGENTS §0.5 第 2 条：**"空 Cube 核头开销"≈0**，最可能是纯 Vector 算子本来就被自动识别成 AIV-only，
  或该头开销 < 0.05 µs。**不是"没写对"，也不是"被条件挡住"。**
  ⚠️ 顺带把 `KERNEL_TASK_TYPE_DEFAULT`（`v579:33`、`v2010:4391`）钉死：**TPL 下不生效**（官方原文，AGENTS §4(a)），
  `v177/v442/v950/v960` 的零读数**不是**"类型无关"的证据。

**同平台真实提交物给我们的正面对照**（`refs/others/code/op_kernel/linalg_pinv.cpp:178-191`）：

```cpp
template <typename DT_A, bool COMPACT, …> __global__ __aicore__ void linalg_pinv(GM_ADDR A, GM_ADDR A_pinv, GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    REGISTER_TILING_DEFAULT(LinalgPinvCubeTilingData);
    if constexpr (COMPACT) {
        // Keep the DSL inactive job guard ahead of the CANN tiling copy.
        auto packet = reinterpret_cast<__gm__ const uint32_t *>(tiling);
        if (GetBlockIdx() >= packet[offsetof(LinalgPinvTilingData, batch)/4]) return;
    }
    GET_TILING_DATA_WITH_STRUCT(LinalgPinvTilingData, data, tiling);
    …
```

⇒ 他们**用** TPL、**用** `GET_TILING_DATA_WITH_STRUCT`、**用** TPipe（`PvStageNative` 里 `TPipe pipe;`），**照样是高分**。
⇒ **"用模板编程/用宏"本身不是差距来源**；唯一值得抄的细节是那一行注释——**把早退放在 CANN tiling copy 之前**（我们 step 7 的闸可以再往前挪 4 B，见 §6 H2）。

---

## 4. 「2 µs」核验：全 16 题官方 `tbest`（**本报告最关键的新证据**）

数据源：`data/hist/official_tbest.json`（`fetchedAt = 1795098518244` ⇒ **2026-11-19 22:28**），16 题 × 8 用例，共 128 条官方 `tbest`。

| 题目 | 8 用例最小值 (µs) |
|---|---|
| **ballquery**（同族：点云 + ptr + int64 输出） | **3.027** |
| fouriertransform2d | 3.250 |
| complexexp__v2 | 3.263 |
| complexabs | 3.270 |
| complexdiv | 3.307 |
| cylinderquery | 3.393 |
| segmentmincsr | 3.470 |
| gridcluster | 3.473 |
| gathercoo | 3.577 |
| furthestpointsample | 3.697 |
| randomwalk | 3.843 |
| complexexp | 3.943 |
| fusedpropstep | 4.340 |
| spmmsum | 5.057 |
| **radius（我们）** | **5.177** |
| spspmm | 6.103 |

**统计**：全局最小 **3.027 µs**；`< 3.0 µs` 的用例 **0 条**；`< 3.5 µs` 的 **14 / 128**。

**三条推论**：

1. **本平台的"发射地板" ≈ 3.0–3.3 µs。** 我们的 B=1 空核 `3.547` 只比**全赛 128 条最快成绩**高 0.52 µs ——
   这 0.52 与 §0 第 2 条的探针载荷（2 读 + 1 写 ≈ 0.08 µs）和窗口差同量级。
2. **`2 µs` 在这个平台的任何一道题、任何一个用例上都不存在。** 若"别人能做到 2 µs"指的是别的赛事/别的档位（上届 eigh 那台、A2 小卡、
   或 kernel 直调工程而非算子工程），那它**不可移植**：本项目走的是 `aclrtLaunch` + 算子工程 ABI，地板由平台定，不由内核定。
3. **caveat（必须写明）**：快照是 11-19，radius 自己那一列 `5.177` 到 11-25 已下移到 `4.527`（−12.6%）⇒ **其它题也可能下移**。
   但即便同幅下移，`3.027 × 0.87 ≈ 2.63`，**仍到不了 2.0**。要验证只需**重抓一次 `official_tbest.json`**（0 额度，见 §6 H0）。

---

## 5. 算术：`tbest(c1)=5.130` 到底允许我们做什么

### 5.1 预算表（用本仓自证的三点 `t0(B)`）

锚点（全部判题机读数）：`t0(1) = 3.547`（v579）、`t0(20) = 5.090`（v623，**c1 单格**）、`t0(40) = 12.357`（sid `6b08453f85ad43bbe088bde3`）。
⇒ 1→20 斜率 **0.0812 µs/块**，20→40 斜率 **0.363 µs/块**（凸曲线）。
`prep = 1.381`（v940 口径：造表 + 点 DMA + 解交错，`pfl=0`）。

**"机身（prep + body）"在给定 B 下的可用预算 = `tbest(c1) − t0(B)` = `5.130 − t0(B)`：**

| B | `t0(B)` | 可用预算 = prep + body | 判定（prep 本身 = 1.381） |
|---|---|---|---|
| 20（现行） | 5.090 | **0.040 µs** | **不可能**（光 prep 就超 34×） |
| 16 | 4.765 | 0.365 | 不可能 |
| 12 | 4.440 | 0.690 | 不可能 |
| 8 | 4.115 | 1.015 | **已低于 prep 单独一项** |
| 4 | 3.791 | 1.339 | 已低于 prep |
| 2 | 3.628 | 1.502 | body 只剩 0.12 µs / 37.5 查询/核 ⇒ ≈3 cycle/查询，不可能 |
| 1 | 3.547 | 1.583 | 同上，不可能 |

**⇒ 在"现行机身（prep=1.381 + 每查询 ~1240 cycle）"下，`tbest(c1)=5.130` 对任何 B 都不可达。**
这不是"再优化 10%"能解决的，是**数学上不允许**。所以它只有三种解释，且都指向同一件事：

1. **榜首的 prep 不是我们的 prep**（换算法族，不需要造表/解交错）；
2. **榜首用了低 B + 极轻机身**：例如 `B=8`（t0=4.115）+ 机身 1.0 µs ⇒ 75/8 = 9.4 查询/核 ⇒ **0.107 µs/查询 = 193 cycle/查询**；
3. **榜单那一发的窗口比我们好**（`c2` 同码跨窗口可漂 +18%，AGENTS §0.7 第 6 条）。

**三条里没有一条是"入口"。** 这就是本报告对用户假设的直接回答：**入口不是那 1.5 µs 的所在。**

### 5.2 为什么"减块"这条入口杠杆已经关死（三发判题读数）

| 包 | 改动 | 读数 | 结论 |
|---|---|---|---|
| `v616-bdmix` | µs 格 B=48 / 20 / 16 | c1 `21.50 / 9.967 / 11.197` | B=20 是谷底 |
| `v1943-us4-bd8`（sid `6b0adf2485ad43bbe08e1ae7`） | B 20→8 | c1 `7.267→12.547`（**+5.28**）、c7 `+4.88`、c8 `+3.30` | **B=8 判负** |
| `v1998-us4-bd12-batch`（sid `6b0bad5085ad43bbe0aaaa03`） | B 20→12（叠 Tb=4 批量） | c1 `7.317→9.583`、c7 `10.020`（**+2.3**） | **B=12 判负** |

⇒ 「省下的块税 0.65~0.97 µs」**永远被"每核多跑 2.2~3.7 条查询 × ~0.8 µs/查询"吃掉**。
**块税只能"换"，不能"省"；换的前提是每查询降到 ~0.17 µs 以下（313 cycle）。** 这正是 `q-vs` 线，不是入口线。

---

## 6. 两个可验证假设 + 最小实验（按性价比排序）

### H0（0 额度，今天就能做）：**重抓官方 `tbest` 快照，确认"2 µs"是否有新来源**

- 做法：用现有 `cannjudge.py`/榜单接口重抓 16 题 × 8 用例（和 `data/hist/official_tbest.json` 同口径），比较 `min`。
- 预登记：若任一题任一用例出现 `< 2.5 µs` ⇒ §4 结论**立刻作废**，追那一道题的做法（它证明了地板能更低）；
  若全局 min 仍 `≥ 2.9 µs` ⇒ **"2 µs"永久关闭**，本节以下两条照跑。
- 价值：把用户假设**一次性**从议题里排除或确认，不花一发额度。

### H1（1 发，最高优先）：**在今天的窗口里重新锚定 `t0(20)`**

- 理由：`5.090` 是 **11-23** 的读数；而 c1 从 `9.967`（v616）一路降到 `7.317`（v2010），**窗口和机身都变过**。
  §5.1 整张预算表都挂在这一个数上，它却是全表最老的数。
- 最小实验：**`v623` 的同构探针原样重发**（B=20，`RadiusGridScan` 入口 `if (n>0 && n<512) return true;`），WA 即可回传时间。
  期望：8/8 中 c1 出读数，其余 Skipped（与 v623 同）。**1 发。**
- 预登记判据：
  - 地板 `≤ 4.3 µs` ⇒ 今日 `t0` 远低于 11-23 ⇒ **c1 的机身 ≥ 3.0 µs**（比我们以为的大 0.8 µs）⇒ 主战场确认为机身，且 `q-vs` 的收益被低估；
  - 地板 `∈ [4.7, 5.5]` ⇒ `t0` 稳定，§5.1 预算表成立 ⇒ **c1 的 1.0× 在现行机身下不可达**，只能打机身；
  - 地板 `≥ 5.6` ⇒ 入口还变差了，先查窗口。
- 为什么必须先做：**没有今天的 `t0`，任何"入口优化"都无法归因**（这正是 v623 当初存在的理由）。

### H2（1 发，唯一没试过的发射旋钮）：**`context->SetScheduleMode(1)`**

- 现状：全仓 **346 炮里 0 次使用**（`ops/radius/*/op_host/radius.cpp` 中 `SetScheduleMode` 命中数 = **0**），
  而上届 eigh 的真实提交里用过（`build/research/entry/PARADOX.md` §6.3 记录，来源 `cann-eigh-w27`）。
- 改动：`op_host/radius.cpp` 在 `context->SetBlockDim(...)`（v2010 `:164`）前后加一行 `context->SetScheduleMode(1);`，**内核 0 字节改动**。
- 风险：语义未知。但我们内核 **`SyncAll` = 0、AIV 不依赖 AIC、无跨核同步** ⇒ 不依赖调度模式，语义风险最低的一类包。
- 预登记（**先写死**）：
  - 通道成立：`Δc1 ≤ −0.25` **且** `Δc7 ≤ −0.25` **且** `Δc8 ≤ −0.25` µs（三格同向，噪声 c1±0.05/c7±0.15/c8±0.05）；
  - 立即回退：任一格 WA/RE；或 ms 四格任一格 `> +3%`（说明它改了派发/流水）；
  - 零结果：八格全在噪声内 ⇒ **发射侧旋钮永久关闭**（与 `v983`/`p00entry`/`blockDim` 四扫一起归档）。
- 期望值：**低**（§4 已说明地板 ~3.0 是平台给的）；但它是**唯一还没被排除的 host 侧旋钮**，1 发买断。

### 明确**不做**的三件事（已有判题读数）

1. **B 扫描**（16/12/8）—— `v616`/`v1943`/`v1998` 三发判负，§5.2。
2. **入口模板/宏/类型**（TPL 简化、去 `GET_TILING_DATA`、`KERNEL_TASK_TYPE`、`AIV_ONLY`）—— `v385`（`.o` −48.5%，0 收益）、`+182 KB` 死码仅 +0.92 µs、`v983`（AIV_ONLY 0）、`v1923`（tiling DMA 已兑现 0.5 µs，到底）。
3. **"把空核打到 2 µs"** —— §4：全 128 条官方成绩无一 < 3.0 µs。

---

## 7. 一句话交接

> **「3.547 µs」就是判题机的发射地板（全赛 128 条官方 tbest 无一 < 3.0 µs，同族 ballquery 最低 3.027），
> 「5.090」= 地板 + 19 块 × 0.0812（块税 1.54 µs）；两块都已到底，入口侧无可再抠。
> `tbest(c1)=5.130` 与我们的 `t0(20)=5.090` 只差 0.04 µs ⇒ 榜首靠的是「更少的块 + 轻 3–8 倍的每查询机身」，
> 那是 `q-vs` 线的活，不是入口的活。**
> 今天唯一值得花的两发：**① 重锚 `t0(20)`（1 发，决定预算表要不要重写）；② `SetScheduleMode(1)`（1 发，买断最后一个未测旋钮）。**

---

## 附录 A：本报告引用的全部证据文件

| 证据 | 路径 |
|---|---|
| v579 空核（B=1） | `ops/radius/v579-bd1probe/op_kernel/radius.cpp:30-48`、`op_host/radius.cpp:120-126`、`NOTES.md` |
| v623 入口地板（B=20） | `ops/radius/v623-entryfloor/NOTES.md`、`op_host/radius.cpp:149-156`、`op_kernel/radius.cpp:2247` |
| 现行入口全路径 | `ops/radius/v2010-all8-unblock/op_kernel/radius.cpp:4383-4586`、`op_host/radius.cpp:64-168` |
| AIV_ONLY 写法 | `ops/radius/v983-kt/op_kernel/tiling_key_radius.h:10-15`、`build/shotlog.tsv`（2026-11-25 14:56 行） |
| 真机先例 | `refs/others/code/op_kernel/tiling_key_linalg_pinv.h`（10 处）、`refs/others/code/op_kernel/linalg_pinv.cpp:178-191` |
| 全赛 tbest | `data/hist/official_tbest.json`（16 题 × 8 用例，fetchedAt 2026-11-19 22:28） |
| `t0(B)` 三点 / 块税 | `AGENTS.md` §0.5 第 2 条、§4(b)；sid `6b08453f85ad43bbe088bde3` |
| B 扫描三发负结果 | `build/shotlog.tsv`：`v617-bd16`(2026-11-23 13:12)、`v1943-us4-bd8`(11-28 22:03)、`v1998-us4-bd12-batch`(11-29 12:42) |
| 官方文档（逐字） | `…/overhead_optimization/core_count_kernel_type.html`、`…/limit_tiling_data_size.html`、`…/avoid_tpipe_init_in_object.html`（master `98df57ee4206`，2026-11-28 构建） |

## 附录 B：复算命令

```powershell
# 全赛 tbest 最小值（§4 的表）
python -B -c "import json;d=json.load(open('data/hist/official_tbest.json',encoding='utf-8'));\
[print('%-20s %.3f'%(p['problem'],min(p['tbest']))) for p in d['problems']]"

# 预算表（§5.1）
python -B -c "for B in [1,2,4,8,12,16,20]: t0=3.547+0.0812*(B-1); print(B, round(t0,3), round(5.130-t0,3))"
```
