// 本地语法桩：只模仿 op_host/radius.cpp 用到的 PlatformAscendC 接口。
#pragma once

#include <cstdint>

namespace platform_ascendc {

class PlatformAscendC {
public:
    explicit PlatformAscendC(const void *) {}
    int32_t GetCoreNumAiv() const { return 40; }
};

}  // namespace platform_ascendc
