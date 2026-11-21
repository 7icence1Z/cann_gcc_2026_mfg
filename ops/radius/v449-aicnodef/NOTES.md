# v448-aicexport4 —— 修掉注释里的换行地雷 + 第一次过本地探针语法门

> 血统：`ops/radius/v447-aicexport3`（**Compile Error**）、`v446/v445`（**Compile Error**）。
> 本包 sid：**未发**（发完回填）。

## 1. v447 的 Compile Error：**注释里的一个 `` `n `` 被 PowerShell 解释成换行**

我用 PowerShell 的展开式 here-string 把一段带行内代码的注释写进内核，其中

```cpp
//   ② `namespace matmul { clearWorkspace }` 桩 ……
```

里的 `` `n `` 是 **PowerShell 的换行转义**，于是磁盘上的落盘结果变成两行：

```cpp
//   ② 
amespace matmul { clearWorkspace } 桩 ……
```

`amespace matmul { … }` 不在注释里、也不是合法语句 ⇒ CE。**三发 CE 里有两次是这类自伤**（v445/v446 是区间取多了，
v447 是转义符）。⇒ **纪律：C++ 文本一律用 `write`/`edit` 工具落盘，禁止用 PowerShell 展开式 here-string 承载代码。**

## 2. 本次新增的本地仪器（这才是真正的产出）

`build/research/aicshim/`：
- `shim_aic.h`：AscendC **cube 侧语法桩**（`LocalTensor`/`GlobalTensor`/`Nd2NzParams`/`LoadData2DParams`/
  `LoadData2dTransposeParams`/`MmadParams`/`FixpipeParamsV220`/`Mmad`/`Fixpipe`/`SetFlag<HardEvent::…>`/`PipeBarrier<PIPE…>`），
  **只有声明没有语义** —— 目的只是让 clang/g++ 能报「名字/类型/括号/注释」这类错。
- `check_probe.py`：从包里抽出**探针块**（`namespace radprobe {` 之前最近的 `// ===== [vNNN]` 起，到 `}  // namespace radprobe`），
  与桩一起 `g++ -std=c++17 -fsyntax-only -Wall -Wextra` 编一遍。

**仪器标定（三个已知答案的包）**：

| 包 | 平台台面 | 本地语法门 |
|---|---|---|
| `v441-mixprobe` | 编过、Runtime Error | **SYNTAX OK** ✅ |
| `v447-aicexport3` | Compile Error | **SYNTAX FAIL**（指出第 6 行炸掉） ✅ |
| `v448-aicexport4`（本包） | — | **SYNTAX OK** ✅ |

⇒ 这是本项目第一件**能在花额度之前发现 CE 的仪器**。今后任何探针包**先过这一关再发**（成本 2 秒、零额度）。
它盖不住真 API 签名不符（桩是我按已知用法写的），但盖得住我这几发犯的全部错误类型。

## 3. 唯一变量（相对 v447）

**只修那一行注释**。探针逻辑与 v447 逐字相同：
AIV 用标量 `SetValue` 把 `wsA`/`wsB` 各 2048 个 float 铺成 `1.0f`（`Process()` 之前）；
AIC 只做 `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` 64×64×16 → `Fixpipe<int8,float,QF322B8_PRE>`（`deqScalar=1.0f`），
**0 处 `__gm__` 标量读/写**；AIV 在 `Process()` 之后用 int32 读 `wsI8` 前 4096 B，命中 `0x10101010` ≥1000 个 word ⇒ Pass，否则写 `out[0] = -2`。

## 4. 判读

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | AIC 的 DMA + Mmad + int8 Fixpipe **在这台机器上真的执行** ⇒ int8 三态 cube 立项（c4 → ~460 µs） |
| **Wrong Answer** | 链没跑完，或 AIV 的 `1.0f` 铺垫输给了 AIC 的读取（跨核无同步）。`v449` 把判据换成「导出窗相对预铺值变化」以剔除后者 |
| **Runtime Error** | 标量访问不是病灶 ⇒ 故障在 `DataCopy(nd2nz)`/`LoadData`/`LoadDataWithTranspose`/`Mmad`/`Fixpipe` 内，MIX 的 cube 侧在这台机器上不可用 ⇒ cube 线止损 |

## 5. 台面结果

**Runtime Error**（sid `6b013c4185ad43bbe050a311`，14:37:51）。

本包是 cube 探针的**最小决定性对照**：AIV 侧**只跑真实计算**（`KernelRadius::Process()`，一句探针都不调），
AIC 侧跑完整的 `AicBody`（`DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad 64×64×16` → `Fixpipe<int8>`）。

| 炮 | AIV 侧 | AIC 侧 | 台面 |
|---|---|---|---|
| v442-mixonly | 真实计算 | **函数第一句 `return;`** | **8/8 Pass** |
| v444-aiconly | 真实计算 | 2 句 `__gm__` 标量 store | Runtime Error |
| v448-aicexport4 | 真实计算 + 4096 次 workspace 标量写 | DMA + cube 全链 | Runtime Error |
| **v449（本包）** | **真实计算（无任何探针）** | **DMA + cube 全链** | **Runtime Error** |

⇒ **本轮最重要的一条**：v448 的两个可疑变量里，**AIV 那 4096 次标量 `SetValue` 已被排除**（v449 一句都没有，照样 RE）。
⇒ 崩溃由 **AIC 臂里"有活"** 引起：v444（两句标量 store）与 v449（DMA + cube 链）**两种完全不同的负载都崩**
  ⇒ 解释收敛为两支：
  1. 这台机器 / 这个 aclnn op 上 **MIX 的 AIC 臂只要真执行就不可用**（AIC 臂要么根本没被调度、要么跑在没配好 L1/L0 的上下文里）；
  2. 我们手工指定的 `TPosition::A1/B1/A2/B2/CO1` 偏移与框架预留冲突（本内核是纯向量核，从没用过 L1/L0，
     因此**没有任何先前证据**说明这些偏移在这个 op 上是合法的）。
⇒ **不再盲发**：在平台上把 `AicBody` 按 4 级梯度二分，最少还要 3 发、且每发只能回答"哪一级崩"，
  拿不到任何错误码。**改在 devlab（真机）上一次跑完** —— 那边有 `aclrtSynchronizeStream` 错误码与 CANN 日志。
⇒ 结论：**cube 线暂停，等真机**；本包留作"v448 的 AIV 变量已排除"的证据。
