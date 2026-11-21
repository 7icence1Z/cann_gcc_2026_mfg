#!/bin/bash
SDK=/usr/local/Ascend/cann-9.2.1
INC=$SDK/asc/include
IMP=$SDK/asc/impl
echo "=== [A] tensor_api arch dirs ==="
ls $IMP/../../asc/impl/tensor_api/arch/cube/ 2>/dev/null
ls $IMP/tensor_api/arch/cube/ 2>/dev/null
echo "=== [B] l0c_to_ub tree ==="
find $IMP/tensor_api/arch/cube/l0c_to_ub -type f 2>/dev/null
echo "=== [C] l0c_to_ub_data_copy.h  (full) ==="
cat -n $IMP/tensor_api/arch/cube/l0c_to_ub/copy_impl/l0c_to_ub_data_copy.h 2>/dev/null
echo "=== [D] copy_matrix_cc_to_* decls everywhere ==="
grep -rn "copy_matrix_cc_to_ub\|copy_matrix_cc_to_cbuf\|copy_matrix_cc_to_gm\|copy_matrix_cc_to" $SDK/asc --include=*.h 2>/dev/null
echo "=== [E] CO2UB / UB-output tokens ==="
grep -rn "CO2UB\|CO2GM\|CO2L1\|COPY_OUT_TO_UB\|enableUBOutput\|OutputToUB\|outToUb" $SDK/asc --include=*.h 2>/dev/null
