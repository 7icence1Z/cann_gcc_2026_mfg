# v441-mixprobe —— 判题平台上的「cube → int8 → GM」存在性判定包（不是优化包）

> 血统：`ops/radius/v431-pairnb`（当前最好的一发，sid `6b00ef7385ad43bbe0c48e2d`，8/8 Pass，均分 **22.09**）。
> 血统内核 md5 `B2ED181809CB6FFA6BFA5B7D41289903`（1592 → 1627 行那版）。
> 本包 sid：**未发**（发完回填）。
> 本包只改一件事：**AIV_ONLY → MIX**，并在 `else` 分支里挂一个**自证式**的 cube 探针。

---

## 1. 唯一变量（具体到文件与行）

| 文件 | 改动 |
|---|---|
| `op_kernel/radius.cpp` | 入口 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` → `KERNEL_TYPE_MIX_AIC_1_2`；入口体包成 `if ASCEND_IS_AIV { …原有 7 行一字未动… ; radprobe::AivGate() } else { radprobe::AicBody() }`；顶部加 `#include "radius_probe.h"` |
| `op_kernel/radius_probe.h` | **新增**，Q8 rig（`build/devlab/c2ub/q8_k.cpp`）上真机跑通的 Mmad + `Fixpipe<int8_t,float,CFG_ROW_MAJOR>` + `QF322B8_PRE` 的最小复刻 + 两个自证钩子 |
| `op_host/radius.cpp` | `currentWorkspace[0] = 0` → `45056`（探针 scratch；原注释「workspace 严格 0」随之失效） |

**AIV 侧的计算代码一行没动**（切分仍按 `GetBlockNum()`，见 §4 的风险说明）。

## 2. 要回答的那一句话

> 判题平台上，`Mmad` + `Fixpipe<int8_t, float, CFG_ROW_MAJOR>` + `QuantMode_t::QF322B8_PRE` 这条 AIC 通路
> **是不是真的执行**？

为什么非问不可：本容器（cann-9.2.1 / dav_c220）上 **L0C→UB 那条是空函数** —— 编得过、跑得完、静默不做事。
「编过 ≠ 执行」已经踩过一次（`v383`/`v384`：`_suite_vec` 29/29 + 真目标 `rc=0`，台上两发 WA）。
int8 三态 cube 方案的 3.4× 全部押在这条通路上（`build/research/cube3/DESIGN.md`），所以它必须在**平台**上背书，
而不能只在 devlab 容器上背书。用户 2026-11-21 的指令：「涉及 UB 直连这种大改动的还是建议上平台直接验证」。

## 3. 判定编码（为什么读数不会被自己的 bug 污染）

1. **A、B 全填 1.0**（64×16 · 16×64）⇒ `C[i][j] = 16.0` **精确**。
   布局无论怎么错（`nd2nz` / `L0A` / `L0B` / `dstStride` 的单位到今天都没定死），矩阵里也只有 1.0
   ⇒ **探针对布局免疫**，只对「这条通路有没有执行」敏感。
2. Fixpipe 的 int8 码因此必须是 `16`（`0x10`）。AIC 只**数** 16 KB 窗口里 `0x10` 的个数（不预测位置）。
3. AIC 把 `{verdict, magic, cnt16}` 写进 workspace，**magic 最后写**；AIV 第 0 块**有界自旋**去等（4e7 次读 ≈ 84 ms 上限，绝不挂死）。
4. 判负的唯一动作 = 往 `out[0]` 写 `-2`。合法输出里不存在 `-2`（空槽是 `(-1,-1)`，坐标 `∈ [-1, n)`）
   ⇒ **整个用例必 WA**。

| 台面读数 | 含义 |
|---|---|
| **8/8 Pass** | 这条通路在平台上**真的执行**，int8 三态 cube 的前提成立，可以按 `DESIGN.md` 往下做 |
| **Wrong Answer** | 通路不执行 / 不合格 ⇒ `DESIGN.md` 的 3.4× 作废，cube 线整体退回 |

**不存在第三种读法**，也不存在「探针自己算错 ⇒ 假 WA」以外的假信号：算错的唯一来源是 Mmad 或 Fixpipe 不工作，
而那就是问题本身。（若 AIC 因 MIX 未被唤醒而压根不跑 ⇒ 也是 WA，仍然是有信息的：MIX 在这台机器上不通。）

## 4. 已做的验证（以及它们各自的边界）

| 门 | 结果 | 能证明什么 |
|---|---|---|
| `build\_suite_vec.py` | 29/29 PASS（内核向量段一字未动） | 语义没坏 |
| devlab 真机 **编译**（`h61` 同款：`msopgen gen` → 覆盖 4 文件 → `build.sh`） | **`BUILD_RC=0`**，2026-11-21 05:29（容器时），产出 `custom_opp_openEuler_aarch64.run` | **MIX 形态、`if ASCEND_IS_AIV`、`Mmad`、int8 `Fixpipe`、`matmul::clearWorkspace` 桩，在真工具链上全部编得过** |
| ~~devlab 真机 OUTBIN 对拍~~ | **没做**（本包设计上就不该在容器上判生死：L0C→UB 就是容器与平台的差异点） | — |

**踩过的两个编译坑（已修，留给下一个人）**：
1. `ASCEND_IS_AIV` **不能取反**（`!ASCEND_IS_AIV` ⇒ `expected expression`）——只能写成 `if ASCEND_IS_AIV { … } else { … }`。
2. MIX 内核的生成代码会在**函数外**注入 `matmul::clearWorkspace(workspace)` ⇒ 必须自己提供
   `namespace matmul { template <typename T> __aicore__ inline void clearWorkspace(T) {} }` 桩，否则 `use of undeclared identifier 'matmul'`。

## 5. 台面结果（两发，都是真机判题平台）

| # | sid | 时刻 | 结果 | 换到的事实 |
|---|---|---|---|---|
| 1 | `6b012e1785ad43bbe034f4ba` | 2026-11-21 13:36 | **Compile Error**（8 格全 Skipped） | **判题平台只收 4 个文件**：`submit` 清单逐字只列 `tiling_h / tiling_key_h / host_cpp / kernel_cpp`。包里的 `op_kernel/radius_probe.h` 根本没上传 ⇒ `#include "radius_probe.h"` 找不到 ⇒ 编译错。**⇒ 变体包不许带第 5 个源文件，任何新代码必须内联进 `radius.cpp`。**（这是本项目第一条「平台交付形态」硬约束，比任何算法结论都更常被踩到。） |
| 2 | `6b012f1485ad43bbe036f3a2` | 2026-11-21 13:40 | **Runtime Error**（case 1 首格崩，8 格全 Skipped） | 内联后（107 384 B、4 文件）**编过了**，但在台面运行期直接崩 ⇒ 探针/cube 这条链在平台上**没跑起来**。**还没分辨是「MIX 形态本身在这台机器上不通」还是「探针自己写错了」**——下一发就是分离这两支的（见 §7）。 |

累计额度：本包花 2 发（第 1 发 Compile Error 之后还白吃了一次 429 cooldown）。
**注意：Compile Error 与 429 cooldown 都计入当日额度。**

## 7. 下一步（分离两支的最小实验）

`v442-mixonly`：与 `v441` **逐字节同构**，只把 `AicBody` / `AivGate` 两个函数体的第一行改成 `if (true) { return; }`
（AIC/AIV 两侧都不再碰探针，AIV 计算路径与 `v441` 完全相同，仍是 MIX 形态）。

| `v442` 台面读数 | 结论 |
|---|---|
| 8/8 Pass | **MIX 形态没问题**，RE 是探针自己写错 ⇒ 逐个砍探针步骤（先只留 Mmad，再只留 Fixpipe f32，最后才 int8） |
| Runtime Error | **MIX 形态在平台上对这类 op 不通** ⇒ int8 三态 cube 主线（`DESIGN.md` 的 3.4×）**整条作废**，只能回到「AIV_ONLY + 向量」这条已经贴上墙的路 |

顺带：若 `v442` Pass，它的 8 格 µs 还能回答「MIX 会不会把 AIV 网格翻倍」——与 `v431` 的 `[19.140, 15.504, 75.600, 1559.979, 1010.423, 507.733, 29.894, 18.443]` 比，
µs 级四格若成比例变化就是网格变了（**本包 §6 风险 1 的实测答案**）。

## 6. 风险（诚实登记）

1. **MIX 可能把 AIV 网格翻倍**（20 AIC ⇒ 40 AIV），而 `GetBlockNum()` 在 MIX AIV 侧返回什么**没有实测过**。
   两种取值都安全：返回 40 ⇒ 每核少一半查询；返回 20 ⇒ 两个 AIV 块各写一遍同样的值（幂等）。
   **所以本包的时间读数不可与 `v431` 比较**，只看 Pass/WA。
2. `KERNEL_TYPE_MIX_AIC_1_2` 下 AIC 只有 20 块、且探针只在 AIC #0 上跑 ⇒ 其余 19 块空转（不影响判定）。
3. 若平台判 **TLE**（而非 Pass/WA），说明有界自旋的 84 ms 上限太长 ⇒ 下一版把上限砍到 1e7。
