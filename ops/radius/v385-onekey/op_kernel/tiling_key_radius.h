// TilingKey模板定义的头文件
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        // [v385-onekey] 只枚举一个 key ⇒ 只编一份实例（DECL 保持双 dtype 不动）。
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT),
    ),
);