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
//
// [v2516 · 新增轴 4] SPH（0 / 1 / 2）—— 把"x 的 DMA 长度"需要的形状量**冻结成编译期常量**，
//   于是 `radius()` 可以在**读 tiling 之前**就发出 x 的 GM→UB DMA，与 tiling 的 48 B DMA
//   共享**同一次** `HardEvent::MTE2_S` 等待 ⇒ 每块少一次 GM 往返。
//   * `SPH = 0`：不冻结（原样回退）。`SPH=0` 的实例里 `radius()` 走的每个语句与父包逐行相同。
//   * `SPH = 1`：`n = 2048 ∧ D = 3`（c1 的形状档：`m=75,k=32,bx=1,by=1`）。
//   * `SPH = 2`：`n = 2048 ∧ D = 2`（c8 若 `n=2048` 就走这一档）。
//   ⚠️ **只冻结 x DMA 真正依赖的两个量**（`n` 与 `D`）：`m` 只影响 `q0/q1`（在 DMA 之后算），
//     `k` 只影响 `kk8/al/qa`，`bx/by` 只影响 `seg`/入口闸 —— 它们都不改变 x 的 DMA 长度或落点。
//     少冻一个量就少一处"编译期形状与运行时 tiling 不符"的静默面前。
//   ⚠️ `SPH` 用 3 值 UINT 轴，不扩成布尔：`ASCENDC_TPL_UINT_DECL` 的写法逐字抄自**同平台真实提交**
//     `build/research/eigh-distill/extract/jnu_op-zxfj/eigh/op_kernel/tiling_key_linalg_eigh.h` L20
//     （`ASCENDC_TPL_UINT_DECL(USE_CUBE, 4, ASCENDC_TPL_UI_LIST, 0,1,2)`）
//     与该文件 L26/L31 的 `ASCENDC_TPL_UINT_SEL(USE_CUBE, ASCENDC_TPL_UI_LIST, ...)`。
//     该文件是上届同赛道的实际提交包（不是我们自造的桩）。
//
// ⚠️ 覆盖必须**恰好**是 10 个合法 key（AGENTS.md §4(a)：host 能选到的每个 key 都必须在 SEL 里）：
//   (a) SMALL_US=1, USE_CSR=0 × {FLOAT, FLOAT16} × SPH{0,1,2}   —— µs 四格，6 键
//   (b) SMALL_US=0, USE_CSR=0 × {FLOAT, FLOAT16} × SPH=0        —— ms 但进不了 CSR（c3/c6），2 键
//   (c) SMALL_US=0, USE_CSR=1 × {FLOAT, FLOAT16} × SPH=0        —— ms 且能进 CSR（c4/c5），2 键
//   `SMALL_US=1 ∧ USE_CSR=1` 是**语义上不可能**的组合（µs 一格都不进 CSR）⇒ 不给它生成 key；
//   `SPH != 0` 只在 µs 支存在（ms 支 `SMALL_US=0` ⇒ 薄路径整块被 `if constexpr` 裁掉，
//   SPH 对它没有消费者）⇒ ms 两支只给 SPH=0，**不造无用 key**（省编译时间：多一个 ms 键
//   就多编一整份 ~5000 行的 ms CU）。
//   故意写成三条独立 ARGS_SEL 而不是"四轴各给满值"的笛卡尔积：后者会凭空造出 4 个无用 key
//   （µs×CSR 的 2 个 + ms×SPH 的 4 个）。
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
    ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1),
    ASCENDC_TPL_UINT_DECL(SPH, 4, ASCENDC_TPL_UI_LIST, 0, 1, 2),
);

ASCENDC_TPL_SEL(
    // (a) µs 四格：SMALL_US=1 ⇒ USE_CSR 只能是 0；SPH 三档都生成（2 dtype × 3 档 = 6 键）
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_UINT_SEL(SPH, ASCENDC_TPL_UI_LIST, 0, 1, 2),
    ),
    // (b) ms 且进不了 CSR（c3/c6）：Tile4Scan / UbDirect 留在这一支；SPH 恒 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_UINT_SEL(SPH, ASCENDC_TPL_UI_LIST, 0),
    ),
    // (c) ms 且能进 CSR（c4/c5）：CSR 留在这一支；SPH 恒 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_UINT_SEL(SPH, ASCENDC_TPL_UI_LIST, 0),
    ),
);
