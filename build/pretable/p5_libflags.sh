#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "===== 谁定义 OP_TILING_LIB / OP_PROTO_LIB ====="
grep -rn "OP_TILING_LIB\|OP_PROTO_LIB" $AH/tikcpp/ascendc_kernel_cmake/fwk_modules/*.cmake 2>/dev/null | head -20
grep -rn "OP_TILING_LIB" $AH/compiler 2>/dev/null | head -10
echo "--- npu_op_library 定义 ---"
grep -rn "function(npu_op_library" -A25 $AH/tikcpp/ascendc_kernel_cmake/fwk_modules/func.cmake 2>/dev/null | head -40
echo "===== 变体目录 ====="
ls -d /workspace/dsh/variants/* 2>/dev/null | head -8
echo done
