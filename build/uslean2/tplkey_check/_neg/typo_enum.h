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
// ⚠️ 覆盖必须**恰好**是 6 个合法 key（AGENTS.md §4(a)：host 能选到的每个 key 都必须在 SEL 里）：
//   (a) SMALL_US=1, USE_CSR=0 × {FLOAT, FLOAT16}   —— µs 四格
//   (b) SMALL_US=0, USE_CSR=0 × {FLOAT, FLOAT16}   —— ms 但进不了 CSR（c3/c6 这一族）
//   (c) SMALL_US=0, USE_CSR=1 × {FLOAT, FLOAT16}   —— ms 且能进 CSR（c4/c5 这一族）
//   `SMALL_US=1 ∧ USE_CSR=1` 是**语义上不可能**的组合（µs 一格都不进 CSR）⇒ 不给它生成 key，
//   host 侧也永远不会选到它（见 op_host/radius.cpp 的 `USE_CSR` 推导）。
// 故意写成三条独立 ARGS_SEL 而不是"两轴各给满值"的笛卡尔积：后者会凭空造出那个无用 key。
//
// ===== [v2470-aivonly · 本包唯一变量] 三条 ARGS_SEL 末尾各加一个 Kernel 类型 =====
//   `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONL),`（作为最后一个参数，后跟 `,`）
//   依据（官方原文，`AGENTS.md` §4(a)）：使用 **Tiling 模板编程**时 `KERNEL_TASK_TYPE_DEFAULT`
//   根本不生效，只能通过 `ASCENDC_TPL_KERNEL_TYPE_SEL` 设置；而我们是纯 Vector 算子，
//   类型设置一直是死门 ⇒ 极可能一直在"混合启动"下给没有指令的 Cube 核付核启动/初始化头开销。
//   写法逐字照抄同平台真实提交物：refs/others/code/op_kernel/tiling_key_linalg_pinv.h
//   （`...,ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONL),),` 出现在 L17/18/19/24，共 10 处同族用法）。
//   ⚠️ 6 个合法 key 全都要覆盖（(a)(b)(c) 三条 SEL 各自展开 2 个 dtype）——
//      官方："没有设置全局默认 kernel type 的情况下，只为某几个 tiling key 设置 kernel type 会导致编译报错"。
//   ⚠️ 本地门禁对这一行**零校验力**：`build/hostwin/stub/**` 把 `ASCENDC_TPL_ARGS_SEL(...)` 定义成
//      变参宏 `static_assert(true,"")`，吞掉括号内一切未定义标识符 ⇒ 本地全绿只证明"别处没动"。
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
    ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1),
);

ASCENDC_TPL_SEL(
    // (a) µs 四格：SMALL_US=1 ⇒ USE_CSR 只能是 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONL),
    ),
    // (b) ms 且进不了 CSR（c3/c6）：Tile4Scan / UbDirect 留在这一支
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONL),
    ),
    // (c) ms 且能进 CSR（c4/c5）：CSR 留在这一支
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONL),
    ),
);
