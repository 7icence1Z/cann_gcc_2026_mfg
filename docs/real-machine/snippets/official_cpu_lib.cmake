# ============================================================================
# 官方样例原文存档（逐字，仅作转义还原）
# 来源 URL:
#   https://raw.giteeusercontent.com/ascend/samples/raw/master/operator/ascendc/
#   0_introduction/3_add_kernellaunch/AddKernelInvocationNeo/cmake/cpu_lib.cmake
# 仓库/分支/路径:
#   gitee.com/ascend/samples  master
#   operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationNeo/cmake/cpu_lib.cmake
# 抓取日期: 2026-11-18    证据等级: 官方开源仓（CANN 社区样例仓）
#
# 这是"CPU 模式怎么接 CMake"的最直接官方答案：
#   - find_package(tikicpulib REQUIRED)
#   - target_link_libraries(... PUBLIC tikicpulib::${SOC_VERSION})
#   - 编译选项只有 -g -O0 -std=c++17
#   - 没有 -D__CPU_DEBUG__ / -fno-exceptions / -D__CCE_KT_TEST__
# ============================================================================
if(NOT DEFINED ENV{CMAKE_PREFIX_PATH})
  set(CMAKE_PREFIX_PATH ${ASCEND_CANN_PACKAGE_PATH}/tools/tikicpulib/lib/cmake)
endif()

find_package(tikicpulib REQUIRED)

add_library(ascendc_kernels_${RUN_MODE} SHARED ${KERNEL_FILES})
target_link_libraries(ascendc_kernels_${RUN_MODE} PUBLIC tikicpulib::${SOC_VERSION})
target_compile_options(ascendc_kernels_${RUN_MODE} PRIVATE
                       -g
                       -O0
                       -std=c++17)

install(TARGETS ascendc_kernels_${RUN_MODE}
    DESTINATION ${CMAKE_INSTALL_LIBDIR})
