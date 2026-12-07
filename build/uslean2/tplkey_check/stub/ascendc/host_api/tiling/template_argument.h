// 本地"有牙齿"的 tiling key 语法桩（build/uslean2/tplkey_check/，不是算子包的一部分）
//
// 为什么需要：`build/hostwin/stub/**` 的那一份把 `ASCENDC_TPL_ARGS_SEL(...)` 定义成
//   `static_assert(true, "")` —— 替换体里**不含 `__VA_ARGS__`** ⇒ 预处理器把括号内的实参
//   整个丢掉（只有在 `#`/`##` 或替换体引用时才展开）⇒ **`ASCENDC_TPL_KERNEL_TYPE_SEL(...)`
//   写错、拼错、逗号位置错，本地门禁一个都查不出来**（AGENTS §4(d) 盲点第 3 条）。
//
// 这一份把每个实参都**真的用掉**：`ARGS_SEL(...)` 展开成逗号表达式、由 `SEL(...)` 汇总进一个 enum，
//   ⇒ 任何未声明的标识符（拼错的宏/枚举名）都会变成编译错误。
// 它能查什么：token 拼写、逗号位置、实参个数是否与桩签名相符。
// 它**不能**查什么：真实 CANN 头里那个宏的**真实签名/语义**，以及判题机是否接受该位置。
//   ⇒ 本检查通过 ≠ 判题机能编译（真机先例才是依据）。
#pragma once

#define C_DT_FLOAT   0
#define C_DT_FLOAT16 1

#define ASCENDC_TPL_AIV_ONLY       1
#define ASCENDC_TPL_MIX_AIV_1_0    2
#define ASCENDC_TPL_MIX_AIC_1_2    3

// 每个 selector 求值成一个整数
#define ASCENDC_TPL_DATATYPE_SEL(name, ...) (0, __VA_ARGS__)
#define ASCENDC_TPL_BOOL_SEL(name, ...)     (0, __VA_ARGS__)
#define ASCENDC_TPL_KERNEL_TYPE_SEL(t)      (t)

// 三条 SEL 汇总到同一个 enum；实参全部被展开求值
#define ASCENDC_TPL_SEL(...)                enum { _tpl_sel_all_ = (__VA_ARGS__ 0) };
#define ASCENDC_TPL_ARGS_SEL(...)           (0, __VA_ARGS__ 0)

#define ASCENDC_TPL_ARGS_DECL(op, ...)       struct _tpl_decl_ ## op { int _x[1]; };
#define ASCENDC_TPL_DATATYPE_DECL(name, ...) (void)0
#define ASCENDC_TPL_BOOL_DECL(name, ...)     (void)0
#define ASCENDC_TPL_SEL_PARAM(ctx, ...)      ((void)(ctx), (void)0)
