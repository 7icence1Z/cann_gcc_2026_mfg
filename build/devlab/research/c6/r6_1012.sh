#!/bin/bash
# r6_1012 — upload chunk 12 (op_kernel/tiling_key_radius.h)
set +e
P=/workspace/dsh/c6/proj
mkdir -p $P/op_host $P/op_kernel
cat > $P/op_kernel/tiling_key_radius.h <<'EEOF_r6_1012'
// TilingKey模板定义的头文件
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
EEOF_r6_1012
wc -c $P/op_kernel/tiling_key_radius.h
