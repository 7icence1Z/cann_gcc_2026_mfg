# v970-tplkt —— 唯一变量：用**有效通道**把核函数类型钉成 `AIV_ONLY`

> 血统：`ops/radius/v870-slim-mech`（kernel md5 `04D9720CD00CDCC59E1D0FC2E75D74BB`，131 316 B；
> host md5 `0EF3BB2B99F536484B11AAAA63611DA5`，12 394 B；`radius_tiling.h` md5 `1036A15004028CF2B3069319C56A7618`）。
> 本包 `op_kernel/radius.cpp` / `op_host/radius.cpp` / `op_kernel/radius_tiling.h` **逐字节不动**（生成器已断言 md5），
> 只改 `op_kernel/tiling_key_radius.h`：**322 B → 381 B（+59 B）**，新 md5 `BC0A84D9EBC20706AC8F5D0DC5C83BF4`；
> 上传面上"内核源码"仍是 **131 316 B**（未增，编译悬崖不动）。
> 生成器：`python -X utf8 -B build/launchfloor/mk_v970.py`（全树 `\r` 计数 = 0，纯 LF）。

## §1 唯一变量（具体到文件与行）

| 文件 | 行 | 改动 |
|---|---|---|
| `op_kernel/tiling_key_radius.h` | **L13（新增）** | 在唯一的 `ASCENDC_TPL_ARGS_SEL(...)` 组合里追加 `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),` |

改后尾 6 行：

```cpp
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ),
);
```

`radius.cpp:2146` 的 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` **一字未动、也不删**
（它是另一个独立变量；本包只测"有效通道"这一件事，删它会把两个变量搅在一起）。

## §2 为什么这是新变量，不是已闭的"task type 三连"

`FACTS.md` §0.5/§B.3 把 "task type" 记为已闭（`v177` AIV_ONLY、`v442` MIX_AIC_1_2、`v950`，`|Δ|` 全在噪声内）。
**那三发测的是同一个无效通道。** 我们处在 **Tiling 模板编程**里（`tiling_key_radius.h` 有
`ASCENDC_TPL_ARGS_DECL` / `ASCENDC_TPL_SEL`，`op_host/radius.cpp:43` 有 `ASCENDC_TPL_SEL_PARAM`），
而官方《设置Kernel类型》页（CANN 910beta3，2026-11-25 13:1x 重抓；本仓 `docs/research/us_engineering.md:159-165`
11-16 就摘录过并标"【待核实·高优先】"）写明：

> 使用 Tiling 模板编程时，需要通过 `ASCENDC_TPL_KERNEL_TYPE_SEL` 设置核函数类型，**本接口不生效**。

⇒ v177 与 v442 读数**逐格相同**、v950 预期相同，正是"两句都被忽略"的必然结果，**不是"类型与耗时无关"的证据**。
同平台真实提交物 `refs/others/code/op_kernel/tiling_key_linalg_pinv.h:16-25`（另一道题 pinv）逐组合写
`ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)` ⇒ 宏在本工具链上**可编译**；官方《模板参数定义》页有原型，
并注明 `ASCENDC_TPL_SHARED_KERNEL_TYPE_SEL` / `ASCENDC_TPL_KERNEL_TYPE_SEL` **优先级高于 `KERNEL_TASK_TYPE_DEFAULT`**。

## §3 预期（`[UNVERIFIED]`，本包未发，无 sid）

两个互斥假设，本发的价值就是把它们分开：

- **H1（推断已够）**：官方《Restrictions》页：单个编译单元里只有一个非纯标量核函数时，核函数类型**自动推断**。
  本内核只有 Vector 指令（无 `Mmad`），推断结果应是 AIV_ONLY ⇒ **Δ ≈ 0**。
- **H2（当前实际是 MIX）**：`AGENTS.md` §0.1（2026-11-25 修正版）用三点拟合出**分形状地板**
  `3.466 + 0.0812·B` µs ⇒ B=20 时**块项 = 1.543 µs**（占 c2 总耗时 7.24 的 21%）。
  这一项如果是 `MIX_AIV_1_0` 的**硬同步**＋AIC 侧空转的启停带来的（官方同页功能说明原话：
  「控制算子只启动该类型的核，**避免启动不需要工作的核，缩短核启动开销**」），换 AIV_ONLY 后每格
  **−0.3 ~ −1.5 µs**（`[UNVERIFIED]`；下界取"只有硬同步消失"、上界取"块项减半"）。
- **附带的合规性论据（不是性能论据）**：官方同页约束说明——「纯 cube 或纯 vec 算子强制设定 kernel type 为 MIX 类型时，
  `workspace` 的大小不能设置为 0」。我们正是"纯 vec + `MIX_AIV_1_0` + `workspace[0]=0`"（host L154-156）。
  换成 AIV_ONLY 后 `workspace=0` 才是文档允许的形态，**不会再踩 workspace 的 malloc 惩罚路径**。

## §4 预登记判据（**发炮前写死**）

- **PASS / 采纳**：按 2026-11-25 实测的单格重复性（c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs），判据取
  **c1 或 c7 或 c8 任一格 ≤ −0.20 µs，或 c2 ≤ −0.40 µs**，且 8/8 Pass、`precision` 全 1、
  c3/c4/c5/c6 变化 **≤ 2%**（后四格走同一份 kernel，只当窗口对照）。
- **部分**：只有 1 格落在 (−0.20, 0] 且 ≥ 0.10 µs（即"有方向的迹象但没到判据"）⇒ **同 md5 复投一发**再判
  （布局签方差 ±5%，`FACTS.md` §12.18）。
- **FAIL / 永久关闭**：四格 `|Δ| < 0.10 µs` ⇒ 自动推断本来就是 AIV_ONLY。
  **此时"核函数类型"这条线永久关闭**，并据此判定 `v950-aivonly` / `v960-aivonly` 改的是无效通道（no-op），
  不要再为它们花额度。

## §5 风险

1. **CE 风险（主要）**：宏名/参数拼写。缓解＝逐字抄 `refs/others` 真实提交物 + 官方原型；
   若 9.0.0 的头文件里没有这个宏，本发只能当"编译期探测"（会整发 CE，8 格 0 分，但**不写坏任何东西**）。
2. **workspace=0 + AIV_ONLY**：文档只禁止"纯 vec 强制 MIX + workspace=0"，AIV_ONLY 不在该约束里（见 §3）。
3. **布局位移**：header 变 59 B 会改变编译产物布局，方向随机（`FACTS.md` §12.18 实测 ±5%）
   ⇒ 必须与**同夜重交的对照组**逐格比，不得比几天前的台账。
4. **不解决 c2/c8 的体**：c2 是 `bx>1 ⇒ seg`，在 `radius.cpp:1781` 的门里被排除，走**标量链**，与启动类型无关；
   那条由 `v940-c2vec` 负责。c8 虽然 `bx==1` 进了向量臂，但它的 2.59 µs 体是 `RadiusVecGateScanHalf` 自己的事。
5. **即使 H2 成立也不解决"只用了 20/40 个核"**：`blockDim` 是另一个变量（`v961-bd8` 在打），本包不碰。

## §6 反证条件

- 四格全在噪声内 ⇒ §4 判 FAIL。
- c1/c7 变快而 c2/c8 不变 ⇒ 说明 AIC 侧/硬同步只与**进入向量臂**的格有关（可据此刻画两臂的启动差）。
- 出现 RE / 精度非 1 ⇒ 该宏改变了执行模型（按定义不该发生：它只是启动元数据）⇒ 立即回滚，不许再试。

## §7 台账

sid：**未发**。门禁见 `build/launchfloor/REPORT.md` §5。
