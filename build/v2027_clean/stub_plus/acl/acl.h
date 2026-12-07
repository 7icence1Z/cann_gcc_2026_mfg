// 本地语法桩：仅用于 g++ -fsyntax-only 检查 op_host/radius.cpp 的**语法与自身类型使用**。
// 它不是 CANN 头文件，签名与真机可能有差异 ⇒ 通过本检查≠真机编译通过。
#pragma once

#include <cstddef>
#include <cstdint>

typedef void *aclrtStream;
typedef int aclError;

static const aclError ACL_SUCCESS = 0;

enum aclrtMemcpyKind {
    ACL_MEMCPY_HOST_TO_HOST = 0,
    ACL_MEMCPY_HOST_TO_DEVICE = 1,
    ACL_MEMCPY_DEVICE_TO_HOST = 2,
    ACL_MEMCPY_DEVICE_TO_DEVICE = 3
};

aclError aclrtMemcpyAsync(void *dst, size_t dest_max, const void *src, size_t count,
                          aclrtMemcpyKind kind, aclrtStream stream);
aclError aclrtSynchronizeStream(aclrtStream stream);
