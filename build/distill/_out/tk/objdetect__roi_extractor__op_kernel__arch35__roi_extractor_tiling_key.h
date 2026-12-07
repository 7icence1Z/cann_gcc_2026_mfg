/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#ifndef _ROI_EXTRACTOR_TILING_KEY_H_
#define _ROI_EXTRACTOR_TILING_KEY_H_

#include "ascendc/host_api/tiling/template_argument.h"

// TilingKey 编码：
//   算子运算 dtype 不得进 ASCENDC_TPL_DATATYPE_DECL（
//   TilingKey 不耦合算子语义数据类型）——改编码为整型 DTYPE_MODE
//   （UINT_DECL），由 Host 侧按实际输入 dtype 显式决策。
//   key = DTYPE_MODE：0=fp32，1=fp16（模板机制直接以 UINT 值作 key）。
//   rois 末维与动态/静态 shape 均由 TilingData 运行期承载（不进 key）。
#define TPL_DTYPE_FP32 0
#define TPL_DTYPE_FP16 1

// dtype 整型模式 → C++ 类型映射（RexDtypeTraits）：定义于 kernel 专属头 roi_extractor_simt.h
// （half 为 AscendC kernel 侧类型，host 编译单元不可见）

// ROI_COLS 不再进 TPL（v3.1 修复）：FORMAT_DECL 是 format 型模板参数，folded_with_desc
// 模式下 runtime 按输入 format 值匹配 TPL_FORMAT_SEL——rois format=ND 不在值域 {5,4}，
// 模板选择失败导致 runtime fold 流程不进入（tilingData 不填 → AI Core 271）。
// ROI_COLS 改由 TilingData 运行期字段承载（kernel 内 if 分支）。
ASCENDC_TPL_ARGS_DECL(RoiExtractor,
                      ASCENDC_TPL_UINT_DECL(DTYPE_MODE, 8, ASCENDC_TPL_UI_LIST, TPL_DTYPE_FP32, TPL_DTYPE_FP16));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_UINT_SEL(DTYPE_MODE, ASCENDC_TPL_UI_LIST, TPL_DTYPE_FP32)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_UINT_SEL(DTYPE_MODE, ASCENDC_TPL_UI_LIST, TPL_DTYPE_FP16)));

#endif // _ROI_EXTRACTOR_TILING_KEY_H_
