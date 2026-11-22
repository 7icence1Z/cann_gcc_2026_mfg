# v562-barepar —— 「极简骨架 + 并行轴装回来」：保住并行后那 8.4 µs 还剩多少

> sid：**未发**（这是 0 额度的 devlab 预筛包，不进台账，不许当"已验证/已测"引用）。

## 0. 一句话

`v561-bare` 把结构面归零（不建 tiling 结构、不碰 UB、不造表、不 `SyncAll`、无 workspace、标量扫），
在 fx1（`m=1`）上拿到 **15.40 µs**，比老路 `v373-ntab` 的 **23.78** 快 **8.39 µs**（6/6 配对一致）。
但它同时把**并行轴也归零**了（host `block_dim = 1`）⇒ fx2（`m=20, n=1024`）爆到 **293 µs**。

**本包唯一变量 = 把并行轴装回来**，用同一副骨架回答：那 8.4 µs 在"能真正干活"的形状下还剩多少。

**🛑 判决（19:2x 复核后追加，覆盖上面这段的口径）：不发，且 `+8.39 µs` 撤回。**
① 复测 fx1 10 对配对：B med **15.880** / S med **16.120** ⇒ `S − B med = +0.210`（符号 +6/−4）
⇒ 那 8.39 µs 是**会话内异常值**，不是结构税；本段与 §5 里所有「8.4 µs」的引用都按此撤回。
② 真活形状（fx2/fx4/fx5/fx3）本包配对 `S − B = −30.19 / −31.86 / −72.85 / −277.03`（0 正 6 负）
⇒ **极简骨架在真活上慢 3.6~7×**（标量扫 30 ns/(查询·点) vs 老路的向量臂）
⇒ 结论：**结构面不是钱，向量化才是钱**；本包只做计时仪器，不上台。
③ 内核有已知漏写（`i=6 c=0` 的 plane-0 行未写，喂多批夹具时 `verify=FAIL`）⇒ **它的读数只能用在单批 fx1 上**；
m=75 的三条读数作废。本轮所有 m=75 数字改由 `v580-bdknob`（= `v373-ntab` 逐字节）取。

## 1. 血统与文件（md5 全部本地实算）

| 文件 | v561-bare（父） | v562-barepar（本包） |
|---|---|---|
| `op_kernel/radius.cpp` | `BABFB76E0EC71439935EAC65B856BBEB` 9 079 B | **`8ADF7C3A12332DB8820EFBA14D9F8626`** 11 770 B |
| `op_host/radius.cpp` | `AF37DA577F06550B4719D9A191F29217` 9 245 B | **`4E02A6F877AC74754685897079A4AC20`** 9 550 B |
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | **逐字节相同**（冻结） |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | **逐字节相同**（冻结） |

## 2. 唯一变量（具体到行）

1. `op_host/radius.cpp` L108-113：`int32_t block_dim = 1;` → **`int32_t block_dim = num_cores_aiv;`**
   （其后的 `if (m < block_dim) block_dim = m;` 与 `if (block_dim < 1) block_dim = 1;` 原样保留
   ⇒ `m=1` 时仍是 1 个 block，与 v561 **同路径**，这是本包的一致性锚）。
2. `op_kernel/radius.cpp` 入口：`a.q0 = 0; a.q1 = a.m;` → **按 block 切**：
   ```cpp
   const uint32_t bid = static_cast<uint32_t>(GetBlockIdx());
   const uint32_t bn  = static_cast<uint32_t>(GetBlockNum());
   a.q0 = (int64_t)((uint64_t)a.m * bid / bn);        // bn<=1 时退回 [0,m)
   a.q1 = (int64_t)((uint64_t)a.m * (bid + 1u) / bn);
   ```
   正确性：`f(bid)=m·bid/bn` 对 bid 单调不减、`f(0)=0`、`f(bn)=m` ⇒ 第 bid 块 = `[f(bid), f(bid+1))`，
   相邻块首尾相接、并集 = `[0,m)` ⇒ 不重叠不遗漏；每核条数 `floor` 或 `ceil(m/bn)`，**负载差 ≤ 1 条**。
   **只切查询轴，不切扫描轴** ⇒ 一条查询仍由一个核算完 `[0,n)` ⇒ 写端无归属竞争（不需要 `SyncAll`）。
3. `#include "kernel_operator.h"` 之后加 `using namespace AscendC;`
   （`GetBlockNum/GetBlockIdx` 在本工具链里位于 `AscendC` 命名空间，v373 L88-92 有实测注释）。

**其余一字未改**：不建 tiling 结构体、不 `GET_TILING_DATA_WITH_STRUCT`、不申请 UB/`LocalTensor`、
不造表、不 `SyncAll`、无 GM workspace、入参 7 个不变、标量升序扫 + 收满 `k` 即停 + 空槽 `(-1,-1)`。

## 3. 波数算式（每格，`num_cores_aiv` = `GetCoreNumAiv()` 实测 **48**；包内早先写的 40 是旧沿用值，已改）

| fixture | `m` | `blockDim = min(48,m)` | 每核查询数 | 波数 |
|---|---|---|---|---|
| fx1 `m=1` | 1 | **1** | 1 | 1（与 v561 同路径） |
| fx2 `m=20` | 20 | **20** | 1 | 1 |
| fx3/fx4/fx5 `m=75` | 75 | **48** | `ceil(75/48)=2`（27 核 2 条 + 21 核 1 条） | 1 |

⇒ 三档都是**单波**（blockDim ≤ 核数 ⇒ 不存在二次调度），所以读数里没有"多波排队"的成分。

## 4. 为什么不是已封方向

| 已封结论 | 本包为何不撞 |
|---|---|
| 第 173 炮 `v385`：编译实例数不是启动开销计价单位 | 本包**不改编译 key**（双 dtype 全留） |
| `p00entry`：执行符号 −96.7% 无收益 | 本包新增 ~2.7 KB 源码、`-O` 后 `.o` 仍是 **9 816 B**（与 v561 同尺寸）⇒ 体积不是自变量 |
| 第 164 炮 `v378`：体积税 = 每核必执行的固定标量活 | 本包**没有**每核预铺/造表；块的活量与 `m/blockDim` 成正比 |
| `slim-fast`：砍每核必执行循环 | 本包把"每核必执行"压到只剩 `[q0,q1)` 内的查询 |

## 5. 预期与判据（lead 2026-11-22 18:1x 定死，**不许事后改**）

主读数 = **同一 fixture 的 `S(v373-ntab) − B'(本包)`**（device event 中位数，6 组交替配对 × 20 reps）：

- **≥ 6 µs（fx1）** ⇒ 立刻报 lead，他发判题；
- **3 ~ 6 µs** ⇒ 报数，等 `scratch-floor` 那一路合流再定；
- **< 3 µs** ⇒ 那 8.4 µs 在保住并行后**自己消失了** ⇒ 线关闭（原因须写清：
  lead 的假设是"极简核省的是**每查询的固定段**，并行一回来每核只剩 1~2 条查询 ⇒ 摊薄"）。

副读数（第二战场）：fx2 `m=20 K=16 n=1024 D=2`（c2/c8 的**单批代理**）上 `S − B'`。

## 6. 已知边界（不假装）

- 仍**不支持多批（`seg`）与探针态**：`bx>1` / `by>1` 的形状本包会算错（`[0,n)` 窗 vs 批窗）。
  c2/c8 真身是 `bx>1` / `by>1` ⇒ **本包的 fx2 读数只是"m=20 的税额上限"，不是 c2/c8 的预测值**；
  真要服务它们，得把批窗逻辑加回来（那是一个新变量，另开包）。
- 扫描是**标量**（无向量臂）⇒ 单核代价 ≈ `n × ~12 ns`；`n × 每核查询数` 大了会输给 v373 的向量臂。
  分界点由 fx3（`n=4096, 每核 2 条`）/ fx4（`n=256`）/ fx5（`n=1024`）三档的读数直接给出。

## 7. 本地与真机证据

- `python -B build\_suite_vec.py v562-barepar` ⇒ **PASS 29/29**（含 `m75-k64-d2-n256` 等 m=75 档）。
- 真机：`BUILD_RC=0`、`install rc=0`，内核 `.o` **9 816 B**（两实例，与 `v561-bare` 同尺寸）。
- sweep：`build/route_v562/run_par.py`（5 fixtures × 4 arms × 6 pairs × 20 reps，交替配对同会话），
  原始日志 `build/route_v562/par.log`，汇总 `build/route_v562/par_table.txt`。

## 8. 读数

（见 `build/route_v562/par_table.txt` 与 `build/route_v562/REPORT.md`。）
