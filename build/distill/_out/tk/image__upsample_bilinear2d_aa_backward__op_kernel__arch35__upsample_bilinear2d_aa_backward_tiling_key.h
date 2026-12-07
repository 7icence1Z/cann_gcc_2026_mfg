/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file upsample_bilinear2d_aa_backward_tiling_key.h
 * \brief
 */

#ifndef UPSAMPLE_BILINEAR2D_AA_BACKWARD_TILING_KEY_H
#define UPSAMPLE_BILINEAR2D_AA_BACKWARD_TILING_KEY_H
#include "ascendc/host_api/tiling/template_argument.h"

#define SCH_MODE_0 0 // 纯copy模板
#define SCH_MODE_1 1 // nchw 分线程

#define UPSAMPLE_BILINEAR2D_AA_BACKWARD_TPL_KEY_DECL()                                           \
    ASCENDC_TPL_UINT_DECL(schId, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, SCH_MODE_0, SCH_MODE_1), \
        ASCENDC_TPL_UINT_DECL(isInt32, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, 0, 1),             \
        ASCENDC_TPL_UINT_DECL(isDetermine, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, 0, 1)

#define UPSAMPLE_BILINEAR2D_AA_BACKWARD_COPY_TPL_KEY_SEL()        \
    ASCENDC_TPL_UINT_SEL(schId, ASCENDC_TPL_UI_LIST, SCH_MODE_0), \
        ASCENDC_TPL_UINT_SEL(isInt32, ASCENDC_TPL_UI_LIST, 0),    \
        ASCENDC_TPL_UINT_SEL(isDetermine, ASCENDC_TPL_UI_LIST, 1)

#define UPSAMPLE_BILINEAR2D_AA_BACKWARD_ELSE_TPL_KEY_SEL()        \
    ASCENDC_TPL_UINT_SEL(schId, ASCENDC_TPL_UI_LIST, SCH_MODE_1), \
        ASCENDC_TPL_UINT_SEL(isInt32, ASCENDC_TPL_UI_LIST, 0, 1), \
        ASCENDC_TPL_UINT_SEL(isDetermine, ASCENDC_TPL_UI_LIST, 0, 1)

ASCENDC_TPL_ARGS_DECL(UpsampleBilinear2dAABackward, UPSAMPLE_BILINEAR2D_AA_BACKWARD_TPL_KEY_DECL());
ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(UPSAMPLE_BILINEAR2D_AA_BACKWARD_COPY_TPL_KEY_SEL()),
                ASCENDC_TPL_ARGS_SEL(UPSAMPLE_BILINEAR2D_AA_BACKWARD_ELSE_TPL_KEY_SEL()));

#endif // UPSAMPLE_BILINEAR2D_AA_BACKWARD_TILING_KEY_H
