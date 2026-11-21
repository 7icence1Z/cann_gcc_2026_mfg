#include "shim2dt.h"
// 目的：证明本仓 shim 不能编译 half 域向量算术（fp16 预筛的唯一内核依赖）
#include "shim2dt.h"
// 目的：证明本仓 shim 不能编译 half 域向量算术（fp16 预筛的唯一内核依赖）
void f_ok_float() {
    LocalTensor<float> a, b, c;
    Add(c, a, b, 2048u); Sub(c, a, b, 2048u); Mul(c, a, b, 2048u);
    CompareScalar(LocalTensor<uint8_t>(), a, 1.0f, CMPMODE::LE, 2048u);
}
void f_half() {
    LocalTensor<half> a, b, c;
    Add(c, a, b, 2048u);
}
void f_half_cmp() {
    LocalTensor<half> a;
    CompareScalar(LocalTensor<uint8_t>(), a, (half){0}, CMPMODE::LE, 2048u);
}
.Value -replace "void f_(ok_float|half|half_cmp)", "static void unused_" {
    LocalTensor<float> a, b, c;
    Add(c, a, b, 2048u); Sub(c, a, b, 2048u); Mul(c, a, b, 2048u);
    CompareScalar(LocalTensor<uint8_t>(), a, 1.0f, CMPMODE::LE, 2048u);
}
#include "shim2dt.h"
// 目的：证明本仓 shim 不能编译 half 域向量算术（fp16 预筛的唯一内核依赖）
void f_ok_float() {
    LocalTensor<float> a, b, c;
    Add(c, a, b, 2048u); Sub(c, a, b, 2048u); Mul(c, a, b, 2048u);
    CompareScalar(LocalTensor<uint8_t>(), a, 1.0f, CMPMODE::LE, 2048u);
}
void f_half() {
    LocalTensor<half> a, b, c;
    Add(c, a, b, 2048u);
}
void f_half_cmp() {
    LocalTensor<half> a;
    CompareScalar(LocalTensor<uint8_t>(), a, (half){0}, CMPMODE::LE, 2048u);
}
.Value -replace "void f_(ok_float|half|half_cmp)", "static void unused_" {
    LocalTensor<half> a, b, c;
    Add(c, a, b, 2048u);
}
#include "shim2dt.h"
// 目的：证明本仓 shim 不能编译 half 域向量算术（fp16 预筛的唯一内核依赖）
void f_ok_float() {
    LocalTensor<float> a, b, c;
    Add(c, a, b, 2048u); Sub(c, a, b, 2048u); Mul(c, a, b, 2048u);
    CompareScalar(LocalTensor<uint8_t>(), a, 1.0f, CMPMODE::LE, 2048u);
}
void f_half() {
    LocalTensor<half> a, b, c;
    Add(c, a, b, 2048u);
}
void f_half_cmp() {
    LocalTensor<half> a;
    CompareScalar(LocalTensor<uint8_t>(), a, (half){0}, CMPMODE::LE, 2048u);
}
.Value -replace "void f_(ok_float|half|half_cmp)", "static void unused_" {
    LocalTensor<half> a;
    CompareScalar(LocalTensor<uint8_t>(), a, (half){0}, CMPMODE::LE, 2048u);
}

