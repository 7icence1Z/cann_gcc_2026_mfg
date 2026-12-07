/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#ifndef CIOU_TILING_KEY_H_
#define CIOU_TILING_KEY_H_

#include "ascendc/host_api/tiling/template_argument.h"

#define CIOU_TPL_KEY_TRANS_XYXY 0U
#define CIOU_TPL_KEY_TRANS_XYWH 1U

#define CIOU_TPL_KEY_MODE_IOU 0U
#define CIOU_TPL_KEY_MODE_IOF 1U

ASCENDC_TPL_ARGS_DECL(
    CIoU, ASCENDC_TPL_UINT_DECL(trans, 1, ASCENDC_TPL_UI_LIST, CIOU_TPL_KEY_TRANS_XYXY, CIOU_TPL_KEY_TRANS_XYWH),
    ASCENDC_TPL_UINT_DECL(mode, 1, ASCENDC_TPL_UI_LIST, CIOU_TPL_KEY_MODE_IOU, CIOU_TPL_KEY_MODE_IOF));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(
    ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ASCENDC_TPL_UINT_SEL(trans, ASCENDC_TPL_UI_LIST, CIOU_TPL_KEY_TRANS_XYXY, CIOU_TPL_KEY_TRANS_XYWH),
    ASCENDC_TPL_UINT_SEL(mode, ASCENDC_TPL_UI_LIST, CIOU_TPL_KEY_MODE_IOU, CIOU_TPL_KEY_MODE_IOF),
    ASCENDC_TPL_TILING_STRUCT_SEL(CIoUTilingData)));

#endif // CIOU_TILING_KEY_H_
