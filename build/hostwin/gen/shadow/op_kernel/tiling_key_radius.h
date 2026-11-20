// [v170-hostwin] tiling key 模板声明。
// DT_X 是一维模板轴：同一份 kernel 源按输入 dtype 实例化两份（float / float16），
// host 侧用 ASCENDC_TPL_SEL_PARAM(context, DT_X) 选中实际实例。
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ),
);
