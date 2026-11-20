#!/bin/bash
# r6_1002 — upload chunk 2 (op_host/CMakeLists.txt)
set +e
P=/workspace/dsh/c6/proj
mkdir -p $P/op_host $P/op_kernel
cat > $P/op_host/CMakeLists.txt <<'EEOF_r6_1002'
file(GLOB host_src ./*.cpp)

# host侧源码
npu_op_code_gen(
    JOBS ${CANNJUDGE_COMPILE_JOBS}
    SRC ${host_src}
    PACKAGE ${package_name}
    OUT_DIR ${ASCEND_AUTOGEN_PATH}
)

# tiling动态库
npu_op_library(cust_optiling TILING ${host_src})

# aclnn单算子调用的动态库
file(GLOB autogen_aclnn_src ${ASCEND_AUTOGEN_PATH}/aclnn_*.cpp)
set_source_files_properties(${autogen_aclnn_src} PROPERTIES GENERATED TRUE)
npu_op_library(cust_opapi ACLNN
    ${autogen_aclnn_src}
)

npu_op_package_add(${package_name}
    LIBRARY
        cust_optiling
        cust_opapi
)
EEOF_r6_1002
wc -c $P/op_host/CMakeLists.txt
