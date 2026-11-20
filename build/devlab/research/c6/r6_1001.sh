#!/bin/bash
# r6_1001 — upload chunk 1 (CMakeLists.txt)
set +e
P=/workspace/dsh/c6/proj
mkdir -p $P/op_host $P/op_kernel
cat > $P/CMakeLists.txt <<'EEOF_r6_1001'
cmake_minimum_required(VERSION 3.16.0)

project(custom_project)

if(NOT DEFINED CANNJUDGE_COMPILE_JOBS)
    set(CANNJUDGE_COMPILE_JOBS 4)
endif()

set(ASCEND_COMPUTE_UNIT ascend910b)
find_package(ASC REQUIRED)

set(package_name custom)

npu_op_package(${package_name}
    TYPE RUN
    CONFIG
        INSTALL_PATH ${CMAKE_BINARY_DIR}
)

add_subdirectory(op_host)
add_subdirectory(op_kernel)
EEOF_r6_1001
wc -c $P/CMakeLists.txt
