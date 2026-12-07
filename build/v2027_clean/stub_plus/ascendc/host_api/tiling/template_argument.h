// 本地语法桩：把 tiling key 的模板宏展开成空语句，只为通过 -fsyntax-only。
#pragma once

#define ASCENDC_TPL_ARGS_DECL(op, ...) static_assert(true, "")
#define ASCENDC_TPL_DATATYPE_DECL(axis, ...) static_assert(true, "")
#define ASCENDC_TPL_SEL(...) static_assert(true, "")
#define ASCENDC_TPL_ARGS_SEL(...) static_assert(true, "")
#define ASCENDC_TPL_DATATYPE_SEL(axis, ...) static_assert(true, "")
#define ASCENDC_TPL_SEL_PARAM(ctx, ...) ((void)(ctx), (void)0)

#define C_DT_FLOAT 0
#define C_DT_FLOAT16 1
