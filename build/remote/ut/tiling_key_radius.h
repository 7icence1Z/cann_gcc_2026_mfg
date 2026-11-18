// CPU 调试桩 —— 仅供本地 UT。
// 真实 tiling_key_radius.h 依赖 host 侧 "ascendc/host_api/tiling/template_argument.h"，
// 那是给 ccec/host tiling 生成用的；CPU UT 里不需要 register tiling key，所以置空。
// 该文件只在 build/remote/ut/ 下存在，不进提交包。
#pragma once
#define C_DT_FLOAT 0
#define C_DT_FLOAT16 1
#define C_DT_BF16 2
#define ASCENDC_TPL_ARGS_DECL(name, ...)
#define ASCENDC_TPL_ARGS_SEL(...)
#define ASCENDC_TPL_DATATYPE_DECL(name, ...)
#define ASCENDC_TPL_DATATYPE_SEL(name, ...)
#define ASCENDC_TPL_SEL(...)
