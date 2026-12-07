// TilingKey 模板定义的头文件
// [v1770] tiling key 从一维（DT_X）扩成二维（DT_X × SMALL_US）：
//   SMALL_US = 1 ⇒ µs 四格（c1/c2/c7/c8，`!wide_axis`）独立二进制：kernel 里
//   `if constexpr (!SMALL_US)` 把 cells 臂整块裁掉；
//   SMALL_US = 0 ⇒ ms 四格（c3/c4/c5/c6，`wide_axis`）保持父包全部路径。
//   轴 1 写法 = 父包原样（DT_X 两值），轴 2 写法与真机先例逐字同构：
//     refs/others/code/op_kernel/tiling_key_linalg_pinv.h
//     （ASCENDC_TPL_BOOL_DECL(name, 0, 1) + ASCENDC_TPL_ARGS_SEL 内 ASCENDC_TPL_BOOL_SEL(name, 0, 1)）。
//
// [v2030 · 新增轴 3] USE_CSR（0/1）—— 编译期隔离 `RadiusGlobalCSR` 与
//   `RadiusTile4Scan` / `RadiusUbDirect`，治的是 **CCE 单 CU 内联预算 / 栈帧污染**，不是运行时门：
//   * `USE_CSR = 1`：host 已按 kernel 的静态入场门判定"本格能进 40 核全局 CSR"⇒ 该 TU 里
//     只编译 CSR 臂（+ 原有的 `RadiusQueryCells` / `RadiusGridScan` 回退），
//     `RadiusTile4Scan` / `RadiusUbDirect` 被 `if constexpr` 整块裁掉；
//   * `USE_CSR = 0`：反面 —— 只编译 `RadiusTile4Scan` / `RadiusUbDirect`，CSR 臂不进这个实例。
//   理由（v2029 真机读数）：`v2029-clean-record` 的 c3 代码与 `v2023-csr-turbo` 逐字相同却
//   `69.7 → 77.6 µs`（+7.9 µs），而两者唯一的差别是 ms 那一个 CU 里累加了 µs 臂 + CSR 两套大函数体
//   （`SMALL_US=0` 的 TU 合计 ≈ 5000 行）⇒ 超过 CCE 内联预算后热函数退化成非叶子栈帧。
//   拆成两个 key 后，每个 TU 只带自己真正跑的那一族。
//
// ⚠️ 覆盖必须**恰好**是 host 能选到的那些 key（AGENTS.md §4(a)：host 能选到的每个 key 都必须在 SEL 里）：
//   (a) SMALL_US=1, USE_CSR=0, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— µs 四格
//   (b) SMALL_US=0, USE_CSR=0, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 但进不了 CSR（c3/c6 这一族）
//   (c) SMALL_US=0, USE_CSR=1, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 且能进 CSR（c4/c5 这一族）
//   (d) SMALL_US=0, USE_CSR=1, ARM_CLASS=1 × {FLOAT, FLOAT16}   —— [v2415] 稀疏小点池档（见下）
//   `SMALL_US=1 ∧ USE_CSR=1` 是**语义上不可能**的组合（µs 一格都不进 CSR）⇒ 不给它生成 key，
//   host 侧也永远不会选到它（见 op_host/radius.cpp 的 `USE_CSR` 推导）。
//   故意写成四条独立 ARGS_SEL 而不是"各轴给满值"的笛卡尔积：后者会凭空造出上百个无用 key。
//
// [v2415 · 轴 4] ARM_CLASS（0/1）—— 把「格内选臂谓词」从运行时升到编译期。
//   * 治的是 `RadiusGlobalCSR` 里那条**运行时启发式**选臂：
//       `spOK = (qn >= 2) && (real >= 64) && (al64 <= nmax)`      （本文件 L4980，父包逐字）
//     它的三个合取项里，`qn`（本核在该格的查询数）与 `real`（3x3 邻域真实点数）都是**数据分布量**，
//     与 shape 无关，host 在 tiling 阶段算不出来 —— 这是 c6 那格 62% 查询退化成逐命中标量插入排序的根因。
//   * `ARM_CLASS = 1` = host 在 tiling 阶段**已经证明**的形状类（全部是 shape 量，无格号、无签名、无魔数）：
//       `n < 8192`（整个点池装得进 UB 的稀疏档）∧ `k % 8 != 0` ∧ `D = 2` ∧ fp32 ∧ `m >= 1024`
//       ∧ 已经通过 `USE_CSR` 的全部静态入场门（`n >= 4096`、`bn == 40`、单批 ……）
//     在这个类里"每格只有 1 条查询、邻域只有几十个点"是**形状的结构性质**，不是某一次采样的巧合
//     ⇒ 那两个数据分布量作为选臂判据**根本不适用**，编译期就该把它们去掉。
//   * `ARM_CLASS = 1` 的实例里 `spOK` 只剩**容量闸** `al64 <= nmax`（UB 池容量，必须留、且必须运行时算，
//     因为 `used` 取决于点落进哪些格）⇒ 这正是"能进 key 的进 key、必须运行时的留运行时"。
//   * `ARM_CLASS = 0` 保留父包逐字行为（连一个比较都不改）⇒ 其余 7 格与本维度编译期无关。
//   为什么不给 3~4 个取值：每多一个取值就多 `ARGS_SEL`（×2 dtype）份实例；本包源码已 368 KB、
//   距 390 KB 红线只剩 ~22 KB，且 CCE 单 CU 体积/编译时间随实例数近似线性膨胀
//   （AGENTS §0.5 第 2 条：`+182 680 B` 死码 = 0.005 µs/KB；`v2029` 的 +7.9 µs 就是 CU 内联预算被挤爆）。
//   ⇒ 本轴先只落 1 个新增取值（6 → 8 个实例），把"机制"钉死在可测量的臂变化上。
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
    ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1),
    ASCENDC_TPL_BOOL_DECL(ARM_CLASS, 0, 1),
);

ASCENDC_TPL_SEL(
    // (a) µs 四格：SMALL_US=1 ⇒ USE_CSR 只能是 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_BOOL_SEL(ARM_CLASS, 0),
    ),
    // (b) ms 且进不了 CSR（c3/c6）：Tile4Scan / UbDirect 留在这一支
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_BOOL_SEL(ARM_CLASS, 0),
    ),
    // (c) ms 且能进 CSR（c4/c5）：CSR 留在这一支，选臂仍是父包的运行时启发式
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_BOOL_SEL(ARM_CLASS, 0),
    ),
    // (d) [v2415] ms ∧ CSR ∧ 稀疏小点池档：选臂的连接词已被 host 在 tiling 阶段证死 ⇒ 只留容量闸
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_BOOL_SEL(ARM_CLASS, 1),
    ),
);
