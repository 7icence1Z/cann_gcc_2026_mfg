#!/bin/bash
# r6_1004 — upload chunk 4 (op_kernel/CMakeLists.txt)
set +e
P=/workspace/dsh/c6/proj
mkdir -p $P/op_host $P/op_kernel
cat > $P/op_kernel/CMakeLists.txt <<'EEOF_r6_1004'
# kernel源码
npu_op_kernel_sources(ascendc_kernels
    KERNEL_DIR ./
)

# kernel动态库
npu_op_kernel_library(ascendc_kernels
    SRC_BASE ${CMAKE_CURRENT_SOURCE_DIR}
    TILING_LIBRARY cust_optiling
)

# 添加到package中
npu_op_package_add(${package_name}
    LIBRARY ascendc_kernels
)
EEOF_r6_1004
wc -c $P/op_kernel/CMakeLists.txt
