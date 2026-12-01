// TilingKey 模板定义的头文件
// [v1770 · 唯一变量] tiling key 从一维（DT_X）扩成**二维**（DT_X × SMALL_US）：
//   SMALL_US = 1 ⇒ µs 四格（c1/c2/c7/c8，`!wide_axis`）独立二进制：kernel 里
//   `if constexpr (!SMALL_US)` 把 cells 臂整块裁掉；
//   SMALL_US = 0 ⇒ ms 四格（c3/c4/c5/c6，`wide_axis`）保持父包全部路径。
//   轴 1 写法 = 父包原样（DT_X 两值），轴 2 写法与真机先例逐字同构：
//     refs/others/code/op_kernel/tiling_key_linalg_pinv.h
//     （ASCENDC_TPL_BOOL_DECL(name, 0, 1) + ASCENDC_TPL_ARGS_SEL 内 ASCENDC_TPL_BOOL_SEL(name, 0, 1)）。
//   ⚠️ 一个 ARGS_SEL 里两轴各给满值 ⇒ 4 个 key 全被覆盖（AGENTS.md §4(a)：不许只覆盖一半）。
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0, 1),
    ),
);
