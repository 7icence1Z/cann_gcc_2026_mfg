// hypmatrix：tiling_key_radius.h 用到的 ASCENDC_TPL_* 宏的空壳。
// 真机上这些宏生成 TilingKey 模板声明；本地模拟器不涉及 TilingKey 分发，全部吞掉。
#pragma once
#define ASCENDC_TPL_ARGS_DECL(op, ...)
#define ASCENDC_TPL_DATATYPE_DECL(dt, ...)
#define ASCENDC_TPL_SEL(...)
#define ASCENDC_TPL_ARGS_SEL(...)
#define ASCENDC_TPL_DATATYPE_SEL(...)
#define C_DT_FLOAT 0
#define C_DT_FLOAT16 1
