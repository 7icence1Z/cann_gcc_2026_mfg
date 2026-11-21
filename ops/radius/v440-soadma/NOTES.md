# v440-soadma —— 用按列 `DataCopyPad` 把 AoS 去交织整个从 UB 里卸掉

> **状态：源码 + 两道本地门已过；真机未编译、未 OUTBIN ⇒ 一律 `[UNVERIFIED]`，不可发炮。**
> 血统包 [`v439-tightscan`](../v439-tightscan/)（内核 md5 `8A666E12A018C94AF7FB0790CA85CE96`，
> 已在真机上 OUTBIN 4/4 逐字节 + 双 dtype 派发验过）⇒ 本包 = **v439 的四处删改原样不动 + 一个新开关**。
> sid：**未发**。

---

## 1. 唯一变量（一个宏，两处补全）

`op_kernel/radius.cpp` 里 `NRC_GM_PLANE` 由 `0` 改成 **`1`**（L920-922 的 `#define`）。
这条分支在 v431–v439 里**存在但跑不起来**，本包把它补全：

| 处 | 行 | v439 | 本包 |
|---|---|---|---|
| 索引表槽 `oIXB` | L973 | `NRC_GM_PLANE ? 0 : NB*4`（B 路**不分配**） | 恒 `NB*4`（两路都建表） |
| `ix` / `ix64` 声明 | L999-1002 | 关在 `#if !NRC_GM_PLANE` 里 | 两路都声明 |
| 造表循环 | L1068-1086 | 关在 `#if !NRC_GM_PLANE` 里 | 移出条件编译，**两路都造** |
| fp16 进臂 | L1301-1307 | 无条件试 `RadiusGridScan<DD,true>` | `#if !NRC_GM_PLANE` ⇒ **fp16 不进本路**，退回 `RadiusVecGateScanHalf` |
| 宏 | L921 | `0` | **`1`** |

**为什么必须补这三处（这是本包最有价值的一条负面知识）**：
`GatherMask(sel, ix.ReinterpretCast<int32_t>(), mask, true, nvu)` 要的是「掩码为 1 处取 **src 的值**」，
所以它**必须**吃一张存着下标的表。v431–v439 的 B 路把 `Gather` 去交织换成按列 DMA 之后，**忘了这张表也是
`Gather` 的搭档**：表既没分配、也没建 ⇒ 谁把那个宏拨到 1，`GatherMask` 就会从**未初始化的 UB** 里取下标
⇒ 必 WA。**这条从没被真机验过（此前无人拨这个开关）。**

**为什么把 fp16 关在门外**：B 路的 `DataCopyPad` 是按 **fp32 元素**写的
（`blockLen=4`、`srcStride=(DD-1)*4`、`dstStride=0`），half 的 2 B 元素没有对应实现——
v439 的 fp16 靠 `rawH`（半精度交错平面，只在 `!NRC_GM_PLANE` 下存在）。
不关的话 `_suite_vec` 会立刻炸：**实测 6 个 f16 用例不一致**（`n4097-d2-f16-k8` 首个差异 @ offset 4、
`dense-f16-d2-n4097` @ 732、`f16-d3-n4097-k32` @ 293、`f16-d2-n2049-k4` @ 4，以及 `ign-d3` 直接运行失败）。
关掉后 **29/29 全绿**，且 fp32 那 23 个用例**真的走**按列 DMA 路（`DataCopyPad` 的 `srcStride` 分支被编译进来）。

## 2. 门禁实况

| 门 | 结果 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v440-soadma` | **PASS 29/29**（fp16 走回退臂、fp32 走新路，两列逐字节） |
| `python -B handoff/gpt/tools/check_scope.py --check` | FAIL，**与本包无关**（HEAD 被切到 `overnight/radius-overnight-1121`、`c117274e0f -> 53a9e0533d`、`.gitignore`/`build/_suite_vec.py` 等既有文件被改、`build/_msg2.txt` 被删、3343 个既有新增）。本包只新增 `ops/radius/v440-soadma/` 一个目录。 |
| devlab `bisheng` 全量编译 | **未做**（devlab 在 13:00 前后返回 HTTP 401，窗口已关） |
| 真机 OUTBIN 对拍 | **未做** |
| 核内 `GetSystemCycle` | **未做** ⇒ 本包不报任何 cyc/点 |

## 3. 预期与判据（全部 `[UNVERIFIED]`）

**榜首路线的预期（转述，用于对账）**：144 KB/单位里 `Gather`×2 占 32 KB（22%）⇒ 纯字节账 1.29×，
再叠双缓冲/去屏障/去 `GatherMask` ⇒ 1.6–2.0×，c4 1 560 → 780–975 µs，均分 **+0.7~+1.2**。

**本包自己的判断（给判据用，不许忽略）**：这个 22% **只在「每条查询各自搬一次块」的循环嵌套下成立**。
真内核是**块外查询内**（`for nbase { DMA+Gather ; for q in 0..QM }`），而 **`QM = GRID_QMAX = 512`**（L957）
⇒ 每块的 16 KB DMA + 32 KB `Gather` 被 **512 条驻留查询平摊**，摊到每 (查询,块) 只剩 **0.09 KB**，
而每 (查询,块) 的总量约 **112 KB**（5 趟 88 + `CompareScalar` 8 + `GatherMask` 8+写）
⇒ **理论收益 0.05%，不是 22%。**
⇒ **判据（本包自己的）**：真机上市后若 c4 降幅 **< 10%，按「块外查询内 ⇒ 块相位开销已被平摊」结案，此方向关闭**；
若 ≥ 10%，说明平摊模型不成立（`QM` 实际远小于 512 或块数极少），应立刻补一次 `QM` 与块数的真机读数。

**另外两个必须承认的未知数**：
① `DataCopyPad` GM→UB 的 **32 B 粒度**：`blockLen=4` 的块在 UB 侧可能被补齐到 32 B（1 个有效 float / 32 B）
⇒ 平面是**跨步**的、向量指令吃不了。本包**自带 8 点自检**（L1030-1051，逐元素比 `c0/c1/c2` 与 `xgp`），
一旦跨步就 `return false` ⇒ **不会算错，但会掉进标量臂（≈10× 慢）**。
**所以「语义安全」和「性能安全」是两件事：自检兜住前者，兜不住后者。**
② 用 `nvu` 个 2048×4 B 跨步事务替代一次连续 16 KB `DataCopy`，MTE2 固定开销大概率更高——即使正确也可能更慢。
⇒ **必须有一次真机 OUTBIN（证明对）+ 一次大 shape 的 `driver2` median A/B（证明没掉进标量臂）才谈发炮。**

## 4. 下一次开机的最小验证链（照抄即可）
1. `h60_upload`（若 418：本地 `tar czf` + `_devlab.py put` + 远端 `gunzip -f`）→ `h61_build_real.sh` ⇒ 求 `BUILD_RC=0`；
2. `h64_install.sh /workspace/dsh/variants/v440-soadma`；
3. 复用 `/workspace/dsh/scripts/outbin439.sh` 的 `/workspace/dsh/tl_data` 四个 shape（`fp32 D2 n=4097` / `fp16 D2 n=4097` /
   `fp32 D3 n=2049` / `fp32 D2 n=2048`），**把对拍对象从 `v431-pairnb` 换成 `v439-tightscan`** ⇒ 求 4/4 IDENTICAL；
4. **性能臂（本包独有、必须做）**：`driver2 m=2000 K=64 n=4097 D=2 r=<r.txt> reps=5` 上跑 `v439` 与 `v440`
   的 median；若 v440 **慢 ≥ 3×** ⇒ 8 点自检没过、掉进标量臂 ⇒ **立即把 L921 改回 `0`，本包作废**。

## 5. 为什么这不是已封方向
不是写端攒批（`v381`–`v384`）、不是 fp16 扫描、不是 `NB` 一刀切（`v381-nb512`）、不是块 AABB 预筛、
不是 FMA 融合、不是 int32 造表（`v365` RE）、不是"重建形状"外推。它只做一件事：
**把 AoS→SoA 从 UB 内部的 32 KB `Gather` 搬到 MTE2 的 stride 描述符上**。
