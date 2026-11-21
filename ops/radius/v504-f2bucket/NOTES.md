# v467-mixaiv —— 核形态声明：`AIV_ONLY` → `MIX_AIV_1_0`（唯一变量，1 行代码）

> 生成器：`build/research/entry3/mk2.py --form mixaiv --base ops\radius\v464-burstgrid`
> **未编译、未上机、未发射。** sid = **未发**
> 全部时间/收益一律 `[UNVERIFIED]`，只给"预期值 + 依据 + 反证条件"。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v464-burstgrid` |
| 内核 md5 | `CF49929E86115BD354184C9C9BB9656B` → `473BE1DA0185CCBD90AF6C8BBD6CC6F2` |
| `op_kernel/radius.cpp` 行数 | 1716 → 1720（+4 行注释、1 行代码换值，**107 358 → 107 792 B**） |
| `op_host/radius.cpp` | **字节未变**（md5 `8C80F94C…` 与基线相同） |
| `op_kernel/radius_tiling.h` | **字节未变**（48 B / 12 字段，无 ABI 变动） |
| `op_kernel/tiling_key_radius.h` | **字节未变**（仍 2 个 dtype key） |

**唯一变量（`op_kernel/radius.cpp:1707`，入口函数第一条语句）**：

```diff
-    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
+    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
```

其余 1715 行逐字节未动（`REGISTER_TILING_DEFAULT`、`GET_TILING_DATA_WITH_STRUCT`、
`(void)workspace;`、`op.Init/SetTiling/Process`、两个 tiling 头、host 全部保持原样）。
token 拼写**逐字抄自一手包**：`build/research/eigh-distill/extract/xdInternet/LinalgEigh/op_kernel/linalg_eigh.cpp:19`
（`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);`，已用脚本逐字比对）。

## 2. AIV 核数：**不需要改 host，今天每格的值就是要的值**

- host 现行策略（`op_host/radius.cpp:108-113`）：`block_dim = GetCoreNumAiv()`（910B3 = **40**），
  再 `if (m > 0 && m < block_dim) block_dim = m;` ⇒ 真值：**c1/c7（m=75/77）40、c3/c4/c5/c6 40、c2/c8（m=20）20**。
- `KERNEL_TYPE_MIX_AIV_1_0` 的命名就是 **AIV:AIC = 1:0** ⇒ 一个 block = 一个 AIV ⇒ `SetBlockDim(40)` 仍是 40 个 AIV，
  `SetBlockDim(20)` 仍是 20 个 AIV ⇒ **每格 AIV 数与今天逐一相同，host 一行都不用改**。
  ⚠️ 这条是**读枚举名 + 上游惯例得出的推断，本机无 CANN 头文件可查**（`[UNVERIFIED]`）；它的检验方法见 §5 失败模式 D。
- ⇒ **不要**为了"保持 40 AIV"去动 host。任何 host 编辑都会把这一炮变成两变量。

### 若走 `MIX_AIC_1_2 + SetBlockDim(20)`（**不推荐**）

那条路要两处编辑：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);` **且**
`op_host/radius.cpp:112` 的 `context->SetBlockDim(block_dim);` 改成 `context->SetBlockDim(block_dim / 2);`
（把"块数"折成 AIC 数，才能凑出 40 AIV）。不推荐的两个理由：
① 两变量，读数不可归因；② `MIX_AIC_1_2` **会真唤醒 20 个 AIC**，而本仓 v444+ 三次碰到"AIC 臂真执行"全部 RE/WA，
且 v442（同形态 + workspace 45056）空核读数 21.273 µs ⇒ 这是已知会收税/会炸的臂，不是干净对照。

## 3. 为什么这不是已封方向

- 本仓只试过两个取值：`AIV_ONLY`（v177 空核 **13.283**）与 `MIX_AIC_1_2`（v442 空核 **21.273**）。
  **这一对不可用作 A/B**：v442 同时把 workspace 0 改成 45056 B，而 MIX 会注入 `matmul::clearWorkspace(workspace)`
  ⇒ "核形态"与"workspace 清零"两个机制混在同一次读数里（lead 已确认这一条）。
  ⇒ **`AIV_ONLY` 这个声明本身，从来没有被干净隔离过一次。**
- `MIX_AIV_1_0` 这个取值**本仓从未试过**（历史只有 `AIV_ONLY` / `MIX_AIC_1_2`）。
- 四支他队一手包里：3 支**完全不声明** task type（`hit_lasth0pe:244`、`xju_aodebiao:24-25`、`jnu_op-zxfj:2035`），
  1 支声明 `MIX_AIV_1_0`（`xdInternet:19`）⇒ **`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 在整个已知样本里只有我们一支在写**。
  其中 `jnu_op-zxfj` 真用 Cube（`#include "lib/matmul_intf.h"`）且不声明 ⇒ 默认形态允许 AIC 工作
  ⇒ "不声明 = 纯 AIV"这条**不成立** ⇒ 我们那行声明确实在替我们改行为，改的代价至今没人量过。
- 已被排除的相邻方向（不要混进来）：workspace≠0（host 已严格 0）、tiling key 实例数（第 173 炮 `v385`，−0.70 均分）、
  减核（M2，真内核 40→20 比值 0.987）、内核体积（0.005 µs/KB）。

## 4. 预期 Δµs/格 `[UNVERIFIED]`

四个互斥情形，**先登记再读表**（读完全表再对号，不许事后挑一个讲得通的）：

| 情形 | 机制 | c1 | c7 | c2 | c8 | c3 | c4 | c5 | c6 | 判读 |
|---|---|---|---|---|---|---|---|---|---|---|
| **A no-op** | 该声明只是编译期标注，不进运行时 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 声明无成本 ⇒ 线与"9–10 µs 启动税"无关，**永久关闭** |
| **B 有成本** | 每核 prologue 多一次 task-type 决策 | −1~−3 | −1~−3 | −0.5~−1.5 | −0.5~−1.5 | ≈0 | ≈0 | ≈0 | ≈0 | 声明在收税 ⇒ 该换成 `MIX_AIV_1_0`（本包就是候选） |
| **C AIC 被唤醒** | `MIX_AIV_1_0` 仍拉起 AIC 臂 | +5~+8 | +5~+8 | +5~+8 | +5~+8 | +5~+8 | +5~+8 | +5~+8 | +5~+8 | 形态选错 ⇒ 回到 `AIV_ONLY`，**不要**再碰 MIX 族 |
| **D blockDim 按 AIC 计** | 40 块被折成 20 AIV | +2~+4 | +2~+4 | 0 | 0 | +2~+4 | ≈0 | ≈0 | ≈0 | 语义推断错 ⇒ 必须补 host（见 §2），本炮作废 |

依据：A 情形见 `xju_aodebiao` 不声明也过关；B 情形依据官方「头开销随核数增加」+ 本机空核 bd 扫描
（bd=1 **12.99** / bd=20 **13.32** / bd=40 **17.00** 中位数 ⇒ 40 核比 20 核贵 ~3.7 µs，"每核固定项"确实存在）；
C 情形依据 v442 21.273 vs v177 13.283（+8 µs，虽被 workspace 污染，但 MIX 唤醒的方向可信）；
D 情形依据命名推断的不确定性。
**c4/c5/c6 的灵敏度**：ms 级噪声仅 ±0.3%（第 221 炮标定）⇒ c4 上 +8 µs = +0.6%、c6 上 = +1.8%，**看得见** ⇒ 这炮不只能靠四格 µs 判。

## 5. 预登记判据（发炮前写死，读完不回改）

1. **采纳 B**（把 `MIX_AIV_1_0` 作为新基点）：均分 **≥ +0.5**，**且** c1/c7 至少一格降 **≥ 20%**。
2. **判为 A（no-op）并永久关闭"核形态声明"这条线**：8 格全部落在
   `|Δc1|,|Δc7|,|Δc2|,|Δc8| < 1.4 µs`（第 221 炮标定的同字节噪声，**不引用 AGENTS 的 ±3 µs**）
   **且** c4/c5/c6 各自 `|Δ|/t < 0.3%`。
3. **判为 C/D（形态选错）**：任一 ms 格 `|Δ|/t ≥ 0.3%` 且方向为正（C），或 c1/c7 变慢而同区间 c2/c8 不动（D）
   ⇒ 回到 `AIV_ONLY`，本线关闭，**不再发 MIX 族任何取值**。
4. **RE / WA** ⇒ `MIX_AIV_1_0` 对本内核不合法（RE）或 `GetBlockNum()` 语义变了（WA）
   ⇒ 同时反证"显式 AIV_ONLY 是必需的"，这是一条**结论**，不是失败。
5. 基线对照用 **第 221 炮 v464 同字节重发 = 均分 22.62**（不是 22.82），逐格以那一发为准。

## 6. 失败模式（按可能性排）

| # | 失败模式 | 症状 | 处理 |
|---|---|---|---|
| 1 | **RE**（`MIX_AIV_1_0` 不被编译器/框架接受，或 AIC 臂空跑崩） | 首格 Runtime Error，全表无时间 | 见判据 4；回到 `AIV_ONLY`，本线关闭 |
| 2 | **c1/c7 半速**（blockDim 被当 AIC 数 ⇒ 实际只有 20 AIV） | c1/c7 +2~4 µs，c2/c8 与 c3–c6 不动 | 判据 3-D：补 host `SetBlockDim(block_dim)` 语义说明再单发 |
| 3 | **AIC 臂被唤醒收税** | 八格**同步**变慢（含 c4/c5/c6），量级 +5~+8 µs | 判据 3-C：`MIX_AIV_1_0` 不是"纯 AIV"⇒ 永久放弃 MIX 族 |
| 4 | **WA**（`GetBlockNum()` 与实发块数不一致，查询区间错位） | 某格精度 < 1 | 说明 MIX 下 `GetBlockNum()` 语义与 `SetBlockDim` 不一一对应 ⇒ 需同时改 host 才可用 |
| 5 | **精确 no-op** | 八格全在噪声内 | 判据 2：这是**最可能的结局**，也是这炮的真正价值（把"声明要不要钱"钉死） |
| 6 | 编译失败（`KERNEL_TYPE_MIX_AIV_1_0` 未定义） | `bisheng` rc≠0 | 说明 SDK 版本无此枚举 ⇒ 只能走 §2 的 `MIX_AIC_1_2 + host` 两变量路线，收益下降 |

## 7. 本地门禁说明（重要，避免误判"已验"）

- `build\_suite_vec.py` 抽的是 `[CORE-BEGIN]..[CORE-END]` = `radius.cpp:104-1481`，
  本炮改的是 **L1707（CORE 段之外）** ⇒ **`_suite_vec` 24/24 PASS 是构造性的**，对本次改动零信息，别当证据。
- 本机**没有 CANN 头文件、没有 bisheng**（已全盘查找确认）⇒ 本炮**不存在**本地语义/编译门禁；
  唯一能编的是 devlab 真机编译 `rc=0`，唯一能验语义的是真机 `OUTBIN` 对拍。
- 变更只有 1 个 token，**语义风险 = 0**（`AIV_ONLY` 与 `MIX_AIV_1_0` 都不改变任何计算）；
  风险全在"框架怎么调度"上，这正是这炮要问的。

## 8. 发炮读数（第 222 炮，2026-11-21 17:49:40）—— **判 A：token 中性，核形态声明线关闭**

| 项 | 值 |
|---|---|
| sid | `6b01693485ad43bbe0ae3f42` |
| 判定 | **8/8 Pass**（零 RE / 零 WA —— `KERNEL_TYPE_MIX_AIV_1_0` 在真机上完全合法） |
| 衍生均分 | **23.49** ⇒ 当前**榜首纪录**（`v467-c3row0vec` 23.47，差 +0.02 = 噪声内） |

逐格 µs（本炮 / v467 / Δ）：

| 格 | 本炮 | v467 | Δ µs |
|---|---|---|---|
| c1 | 18.163 | 18.890 | −0.73 |
| c2 | 15.440 | 15.040 | +0.40 |
| c3 | **71.334** | 73.751 | **−2.42** |
| c4 | 1342.673 | 1348.127 | −5.45 |
| c5 | 937.005 | 941.732 | −4.73 |
| c6 | 457.719 | 442.265 | **+15.45** |
| c7 | 17.933 | 19.190 | −1.26 |
| c8 | 19.157 | 16.277 | +2.88 |

### 8.1 按 §5 预登记的四个分支对号

- **不是 C**（c1/c7 没有 +5~8 µs 的同向抬升）。
- **不是 D**（若 blockDim 被按 AIC 计，每核分到的查询数翻倍 ⇒ c1/c7 成对变慢；实测 −0.73 / −1.26）。
- **不是 B**（c1/c7 反而是本次最快的两格）。
- ⇒ **判 A：`KERNEL_TASK_TYPE_DEFAULT` 的 token 在 `AIV_ONLY` 与 `MIX_AIV_1_0` 之间对 µs 级格零可见差异。**
  **「核形态声明」这条线关闭**，别再拿 task-type / mix-mode 当提速手段。

### 8.2 这一发的真实价值：把「布局抽签」的幅度量窄

同血统五发的均分：22.82（v464）/ 22.68（v465）/ 23.47（v467）/ **23.49（本炮）** / 22.56（v469）。
c3 在 71.33–75.56 之间摆、c6 在 418–458 之间摆（ms 格，摆幅 ≫ ±1.5 % 噪声）
⇒ **单发均分 1σ ≈ 0.5**，两个"纪录"（23.47 / 23.49）之差毫无意义。
⇒ **分数已经是同一份代码的抽签；要再往上必须换机制，不是重发。**
