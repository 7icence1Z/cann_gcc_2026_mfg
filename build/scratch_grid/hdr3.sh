#!/bin/bash
A=/usr/local/Ascend
echo "===== GatherMaskParams struct (whole tree) ====="
grep -rn "struct GatherMaskParams" $A --include=*.h 2>/dev/null | head -5
echo "--- fields: repeatTimes / src1RepeatStride decls ---"
grep -rn "uint.*repeatTimes;" $A --include=*.h 2>/dev/null | grep -i mask | head -5
grep -rn "struct GatherMaskParams" -A25 /usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/basic_api/*.h 2>/dev/null | head -40
echo "===== where is GatherMaskParams declared ====="
grep -rn "GatherMaskParams" $A/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_operator_vec_gather_mask_intf.h | head
grep -rn "include" $A/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_operator_vec_gather_mask_intf.h | head -12
echo "===== CreateVecIndex / ArithProgression everywhere ====="
grep -rn "CreateVecIndex" $A/cann-9.2.1/aarch64-linux/asc/include $A/cann-9.2.1/aarch64-linux/asc/impl --include=*.h 2>/dev/null | head -6
grep -rn "ArithProgression" $A/cann-9.2.1/aarch64-linux/asc/include $A/cann-9.2.1/aarch64-linux/asc/impl --include=*.h 2>/dev/null | head -6
echo "===== DONE ====="