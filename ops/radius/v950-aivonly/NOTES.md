# v950-aivonly —— 把任务类型从 `MIX_AIV_1_0` 换成纯 AIV（唯一变量）

- 血统：`ops/radius/v870-slim-mech` 整目录复制。基线 md5（逐字核过）：
  kernel `04D9720CD00CDCC59E1D0FC2E75D74BB`（131 316 B）、host `0EF3BB2B99F536484B11AAAA63611DA5`（12 394 B）、
  `radius_tiling.h` `1036A15004028CF2B3069319C56A7618`（1 562 B）、`tiling_key_radius.h` `617ECDA0A215F355F7493123EB2FEFC3`（322 B）。
- 唯一变量：`op_kernel/radius.cpp` **第 2146 行**
  `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` → `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`。
  字面量 22 → 19 字符，**净 −3 B**（不是加代码）。本包 kernel = 131 313 B / md5 `911701B33D760A5861365D4DBF8FA2A9`；
  **TRIO = 133 197 B ≤ 134 104（slack 907）**，CRLF 0。
- 为什么不是已闭方向：`AGENTS` §0.5.2「启动/入口」闭的是 `p00entry`（执行符号 −96.7%）、单枚举编译（`.o` −48.5%）、
  blockDim 四扫（16/20/24/48）。**任务类型从不在那张表里，本仓 600 发从未试过**。

## 为什么它可能拿掉 1.4~1.5 µs 的 spawn 台阶（外部依据，非本仓读数）

CANN 官方 API 文档《设置Kernel类型》对该接口的**功能说明原文**：

> 「用于用户自定义设置kernel类型，控制算子执行时只启动该类型的核，**避免启动不需要工作的核，缩短核启动开销**。」
> —— <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html>

同一页对两个枚举的原文对比：

| 枚举 | 原文 | 启动的核（numBlocks=10） |
|---|---|---|
| `KERNEL_TYPE_AIV_ONLY` | 「仅启动AI Core上的Vector核」 | 10 个 Vector 核 |
| `KERNEL_TYPE_MIX_AIV_1_0` | 「AIC、AIV混合场景下，**使用了多核控制相关指令时**，设置核函数的类型为MIX AIV:AIC 1:0（**带有硬同步**）」 | **也**是 10 个 Vector 核 |

⇒ 两点关键：
1. **两者启动的 Vector 核数完全相同**（numBlocks=10 → 10 个 Vector 核）⇒ 换类型**不会**改变 `GetBlockNum()`/工作切分/机身成本。
   （顺便修正 `AGENTS` §4.4「MIX 下 blockDim 计 AI Core 数、要 40 个 AIV 块就写 20」：该说法与官方文档对 `MIX_AIV_1_0` 的描述**不符**。
   本仓三条自洽拟合 c1 3.75/核、c8 1/核与 `m/20` 一致，也支持"生效核数就是 blockDim"。）
2. 我们**一个多核控制指令都没有**：全仓 grep `SyncAll|CrossCore` 在 kernel 里只有注释与 `GetBlockNum()` 两处命中，
   `host` 里 `currentWorkspace[0] = 0`、文件头 L33 自述「workspace = 0，无 SyncAll，无跨核通信」。
   ⇒ 我们为一个**不需要硬同步**的纯 AIV 算子声明了"带硬同步"的 MIX 类型，正是官方文档所说"启动了不需要工作的核"的那一类。

## 同一页还有一条与我们直接相关

> 「纯cube或者纯vec算子强制设定kernel type为MIX类型时，workspace的大小不能设置为0，需要设置一个大于0的值（比如16、32等）。」
> （同一 URL，约束说明段）

我们当前正是"纯 vec + 强制 MIX + workspace=0"⇒ **当前形态踩在这条约束的反面**（要么框架容忍，要么这块账落在别处）。
换 `AIV_ONLY` 后 `workspace=0` 才是**文档规定正确**的形态，且不需要任何额外 workspace（不触发 920~1020 µs 的 malloc 惩罚）。

## 预期与预登记判据（`[UNVERIFIED]`）

- 预期值：`[UNVERIFIED]` 空内核/整算子 **−1.0 ~ −1.5 µs**（若 spawn 台阶来自硬同步铺设），或 **0**（若台阶来自调度器唤醒多核）。
  依据：官方文档对该接口的功能说明就是"缩短核启动开销"；我们零跨核通信、零 SyncAll。
- **反证条件**：若 c1 ≥ 8.9（与 v870 同窗口持平或更慢）且 c2 ≥ 7.3，则 spawn 台阶与任务类型无关，此线**永久关闭**。
- 预登记判据（一发定生死）：
  - **PASS**：`c1 < 8.4`（≥ −0.6 µs）**或** `c2 < 6.9`（≥ −0.5 µs），且 **8/8 Pass、precision 全 1**。
  - **VOID**：任何格 `WA`/`RE`，或 `precision` 不全为 1（若出现则说明 AIV_ONLY 与题目语义不兼容，先查 `r=0` 分支）。
  - **FAIL**：`c1 ≥ 8.9` 且 `c2 ≥ 7.3` ⇒ 台阶与任务类型无关，此后不许再提这条。
- 风险：低。零字节级等价改动（仅任务类型），无布局/无内存/无 UB 变化；生效核数按文档相同。

## 门禁

见 `build/boot-c3/LAUNCH.md` §5（`_golden_cmp` / `_suite_cells` / `_suite_vec` / `_prefire_check` 四项读数）。
sid：**未发**（本包只做研究，不发判题平台）。
