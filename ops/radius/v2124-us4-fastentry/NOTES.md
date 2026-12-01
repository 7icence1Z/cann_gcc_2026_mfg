# v2124-us4-fastentry

- **血统**：父包 **`v2123-us4-c2segrot`**（c2 进薄路径，sid = 未发）；机制链再往上是
  `v2122-t32-clean-c3c4c5`（T32，**`[判]` 8/8 Pass、sid `6b0e2ede85ad43bbe0ba9d7b`、衍生均分 38.62**，
  读数 `7.187 / 6.880 / 62.529 / 415.840 / 194.671 / 190.468 / 7.314 / 7.407`）
  → `v2121-t31-combo`（T31，sid `6b0e178385ad43bbe07edcf9`，c6 RE）→ `v2116-t29-combo`
  → `v2102-c3-csr-unlock`（T26，39.060 均分）。
  - 父包 `v2123-us4-c2segrot` md5（4 文件）：
    - `op_host/radius.cpp`: `f08b6f98721f5468a811712b1ba1b2da`（22 731 B）
    - `op_kernel/radius.cpp`: `055d197de744b7f217300f8295f38088`（312 968 B）
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`（1 562 B）
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`（3 430 B）
  - 完整血统链 md5 锚点（供 `_prefire_check.py` A5/A8 对账，`v2116-t29-combo`）：
    - `op_host/radius.cpp`: `0fecb0d80f030b3da24c74daea503df4`
    - `op_kernel/radius.cpp`: `f215457a977a5f2d7104b04cf551a31f`
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`
  - 本包 md5（提交口径）：
    - `op_host/radius.cpp`: `0e398fc7cafdbadc947fed9947c8c69e`（23 185 B，+454 B）
    - `op_kernel/radius.cpp`: `b932bc6c0805f599b3d93bd2a85f020d`（313 232 B，+264 B）
    - `op_kernel/radius_tiling.h`: `9dfd30f49557eaaba1e90bf61655f56f`（2 701 B，+1 139 B）
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`（3 430 B，未动）
    - 合计 **342 548 B**（< 390 000 B），**CRLF = 0**（4 文件全部 LF-only）。

## 唯一变量（入口 tiling 读取形态：48 B `DataCopyPad` ⇒ 64 B 普通 `DataCopy`）

父包入口用 `DataCopyPad` 搬 48 B 的 tiling，因为 **48 不是 32 的整数倍**（普通 `DataCopy` 的搬运
粒度是 32 B）。代价是每次都要先建 `DataCopyExtParams`（5 个字段）+ `DataCopyPadExtParams`
（4 个字段）＝ **9 条标量初始化**，再走 pad 分支。本包把结构体凑到 **64 B = 2 × 32 B**，
于是普通 `DataCopy` 合法，9 条初始化 + pad 分支全省。

改动只有 4 处：

| # | 文件 · 行 | 内容 |
|---|---|---|
| T1 | `op_kernel/radius_tiling.h` L26-45 | `qblk` 之后追加 `uint32_t rsv0/rsv1/rsv2/rsv3;`（只追加、不重排）+ 文件末 `static_assert(sizeof(RadiusTilingData) == 64u, ...)` |
| K1 | `op_kernel/radius.cpp` **L5540** | `static_assert(sizeof(RadiusTilingData) == 48u, ...)` ⇒ `== 64u` |
| K2 | `op_kernel/radius.cpp` **L5566-5580** | 删 `cpTil`/`padTil` 9 条初始化 + `DataCopyPad(tilUb, tilGm, cpTil, padTil);`，换成 `DataCopy(tilUb, tilGm, 16u);` |
| H1 | `op_host/radius.cpp` **L179-186** | `tiling->rsv0..rsv3 = 0u;`（4 条 host store ⇒ 被搬走的 64 B 全部是确定值） |

**前 12 个槽位的偏移逐字节不变**（kernel L5541-5552 的 12 条 `__builtin_offsetof` 断言原样保留）：
`n@0 m@4 d@8 k@12 bx@16 by@20 isFp16@24 ignoreSame@28 r2@32 r@36 spin@40 qblk@44`，
新槽 `rsv0@48 rsv1@52 rsv2@56 rsv3@60`。⇒ 设备侧读到的每个字段仍来自同一个字节偏移。

**UB 布局零位移**：`tilUb` 仍是 `LocalTensor<uint32_t>(TPosition::VECCALC, 0u, 16u)`（64 B，起点 0），
**一个字节都没挪** ⇒ 不会把"加字段"的税转嫁给没碰的 shape（AGENTS §5 第 5 条）。

## 32 B 粒度的合法性论证（本包唯一需要外部依据的地方）

1. **官方路径**：框架的 `GET_TILING_DATA` / `GET_TILING_DATA_WITH_STRUCT` 宏本身就是"从 tiling GM
   指针整块 `DataCopy` 结构体"，并把长度向上取整到 32 B 的整数倍。本仓可逐字核到的两处先例：
   - 判题榜上跑通的竞品 kernel [`build/refhunt/_driving/kernels__op_kernel__radius.cpp:260`](build/refhunt/_driving/kernels__op_kernel__radius.cpp)
     用 `GET_TILING_DATA(tiling_data, tiling);`
   - [`refs/others/code/op_kernel/linalg_pinv.cpp:116,124,191`](refs/others/code/op_kernel/linalg_pinv.cpp)
     用 `GET_TILING_DATA_WITH_STRUCT(...)`（同一平台实际提交过的算子）。
   ⇒ **"从 tiling GM 指针一次 DMA 搬整个结构体"正是官方做的事**，而且它们连 `DataCopyPad` 都不是
   （宏内部按 32 B 取整后用普通 `DataCopy`）。
2. **48 B 的旧形态其实已经读了 64 B**：官方宏对 48 B 结构体的取整结果就是 64 B，也就是说
   "读 64 B"这件事在父包的历史路径里已经发生过无数次 ⇒ 本包**没有引入新的访问跨度**，
   只是把"9 条标量参数 + pad 分支"去掉。
3. **基址**：tiling 由 host 框架分配（`context->GetTilingData<RadiusTilingData>()`），
   host 侧从不自己算这个地址；框架分配物的对齐不低于 32 B（实测约束是 64 B 级）。
   ⚠️ 这是本包**唯一**未经真机验证的前提，见下面"风险 1"。

## 边界自检（`build/v2123_v2124_verify.py`）

四个文件与父包 v2123 共用同一套门禁（本包只换入口读取形态 ⇒ 语义面必须**逐字节同父包**）：

- **证据 1 · us4 多批矩阵 29 例**：29/29 PASS，逐例 `diff=0`；插桩合计
  `PROBE tot enter=247 seg=261 rot=154 q=708` —— 与 v2123 **逐字相同**（入口读取形态不影响任何
  薄路径的门控与结果）。逐例读数见 [v2123 NOTES](ops/radius/v2123-us4-c2segrot/NOTES.md) 的表。
- **证据 2 · 40 线程真同步 CSR 25 例**：进 12 例 `ok=40/40`、一致回退 13 例，全部 `A==B:True`、
  `unw=0/0`、`viol=0` —— 与 v2123 同结论。
- **证据 3 · 冻结 `_suite_vec.py` 29 用例 × (bn=1, bn=40)** = 58 次逐字节对拍：**PASS 58 / FAIL 0**。
- **证据 4 · 静态门控**：`0f` 专项断言「`sizeof == 64u` 断言存在」「`DataCopy(tilUb, tilGm, 16u);`
  存在」「`DataCopyExtParams cpTil` 已删」「`DataCopyPad(tilUb` 已删」「12 条偏移断言不变」
  「tiling 头里有 64 B 断言」「host 写 `rsv3`」全部通过；c6 门控与 `v2102` 逐字同形（A5 已核父包
  4 文件 md5 未变）；`tvSpin`/`td_.spin` 零残留。

## 预期增益（[MODEL]，**从未上过判题机**）与预登记判据

- 省下的是 **9 条标量初始化 + pad 分支**：`DataCopyExtParams`/`DataCopyPadExtParams` 的字段写
  是普通 UB/寄存器标量操作（`7.4 cycle` 量级，见 AGENTS §0.7 第 5 条的成本律）⇒ 量级
  **≈ 70 cycle ≈ 0.04 µs / 核**；8 个格每次都要付（含 empty-kernel 级别的 µs 格）⇒
  **≈ −0.03 … −0.08 µs / 格**。
- 折均分：c2/c8 这类最陡的格 `Δ −0.05 µs ⇒ +0.4 分`，c3/c4/c5/c6 几乎为 0 ⇒ 全表 **≈ +0.1 均分**。
- **⚠️ 诚实结论：这低于"+0.5 才发"的门槛，它不是一个新的提速机制，而是一次冗余删除**
  （去 9 条参数初始化 + 一条 pad 路径）。它的价值在于：① 让 8 个格都少付一次同类开销；
  ② 为后续"入口再瘦"（例如把 12 次 `GetValue` 换成 4 次 32 B 向量读 + 远端取数）腾出形态基础。
- **预登记判据**（8 格逐格比**同窗父包 `v2123`**，不是比 `v2122`——本包与 `v2122` 之间隔了 `v2123`
  那个真机制，混着比会把 `v2123` 的收益记到本包头上）：
  - **无差带**：每格 `|Δ| ≤ 0.05 µs` ⇒ 判"兑现但落在噪声内"，本包按"零风险瘦身"接受，不算收益。
  - **兑现**：`c1 / c2 / c7 / c8` 任两格同时 `Δ ≤ −0.05 µs` 且无格劣化 ⇒ 记 +0.1…+0.3 均分。
  - **回滚**：任一格 `Δ > +0.20 µs`，**或** 任一格 `Runtime Error` / `WA`（prec 打折），
    **或** c3/c4/c5/c6 任一格 `> +2%`。
  - 参考量级（`v2122` 那一发，同 `tbest` 口径）：`7.187 / 6.880 / 62.529 / 415.840 / 194.671 /
    190.468 / 7.314 / 7.407`。

## 否掉的变量（本包刻意**不**改，逐条留证）

1. **否掉"顺便把 12 次 `GetValue` 也向量化"**：那会改动 12 个字段的**取数顺序与依赖链**（`td_` 是
   逐字段赋值的局部结构），属于第二个变量；入口取数的改动必须与"读取形态"分开立项。
2. **否掉改 `tiling_key_radius.h`**：§4(a)(d) 明确 `ASCENDC_TPL_KERNEL_TYPE_SEL` 是唯一有效通道、
   且本地门禁对那个宏**零校验能力**（`_suite_vec` 会吞掉一切）⇒ 不在"瘦身"包里夹带发射侧改动。
3. **否掉把 `RadiusTilingData` 重排**（例如把 `r2/r` 挪到前面凑 48→64）：重排会让 12 条偏移断言
   全部失效、并且要同步改 host 的字段写序 ⇒ 只追加是唯一"ABI 可逐字节核对"的做法。
4. **否掉保留 `DataCopyPad` 但把 `blockLen` 写成 64**（即"用 pad 读 64 B"）：`DataCopyPad` 的
   9 条参数初始化正是要被删掉的东西，读 64 B 并不解决它。
5. **否掉 `0 分探针`**（用户明令）：本包不带任何只为读数的空跑；要发就带完整预登记判据。
6. **否掉改任何冻结件**：`ops/radius/v2122-*`、`ops/radius/v2123-*`、`build/_suite_vec.py`、
   `build/research/2dtile/shim2dt.h` 一个字节没动（A5 已核父包 4 文件 md5 未变）。

## 已知风险 / 未决

1. ⚠️ **唯一未经真机验证的前提**：tiling GM 基址 ≥ 32 B 对齐。若不成立，普通 `DataCopy` 会拒搬
   （最坏是 8 格全 `Runtime Error`）。缓解依据：官方 `GET_TILING_DATA` 走同一条路且已在同平台
   实际提交过（见上节 1、2 条），并且 48 B 结构体的官方取整结果本来就是 64 B。
   `[UNVERIFIED]` 本机 CPU 桩**没有对齐规则**，这条它验不出来（AGENTS §4 第 1 条）。
2. `[UNVERIFIED]` 收益量级（0.04 µs/核）来自成本律推算，不是实测；本机不可能测。
3. 结构体 +16 B 属于"加代码"：按 AGENTS §5 第 5 条，加代码可能惩罚没碰的 shape ⇒ 本包已把
   UB 落点固定在 `(VECCALC, 0, 16u)` 且前 12 槽偏移不变，把这条风险压到最小；但仍需**同窗 A/B**。
4. `[UNVERIFIED]` 若判题机上 host 侧 `tiling->rsv*` 4 条 store 落在 tiling 拷贝路径上，
   它们本身是零设备代价的 host 指令（不产生 kernel 指令）。

## 结论

- 4 文件合计 **342 548 B**、LF-only、`workspace = 0`、无禁用算子/强转（`_prefire_check.py` 全绿）。
- 本地四道证据全绿（us4 29/29、CSR 25 例、29×2 逐字节、静态门控含 64 B ABI 专项）。
- **结论性建议：先发 `v2123`（真正的机制杠杆），本包作为"零风险瘦身"在其被接受后再跟一发**；
  单独发的期望增益 **< +0.5 门槛**，且带一条未验证的对齐前提。
- **sid = 未发**。
