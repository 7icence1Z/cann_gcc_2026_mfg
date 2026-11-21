#!/bin/bash
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== [1] old build.tail (last compile failure) ==="
ls -l /workspace/dsh/builds/fixpipe/ 2>/dev/null
echo "--- build.tail ---"
cat /workspace/dsh/builds/fixpipe/build.tail 2>/dev/null
echo "--- error lines in build.log ---"
grep -n "error:" /workspace/dsh/builds/fixpipe/build.log 2>/dev/null | head -40
echo "=== [2] c220: does DataCopy support __cbuf__ -> __ubuf__ ? ==="
grep -n "__cbuf__.*__ubuf__\|__ubuf__.*__cbuf__" $C/kernel_operator_data_copy_impl.h | head -30
echo "=== [3] c220 data_copy: copy_cbuf_to_ub / copy_matrix_cc_to_ub ==="
grep -n "copy_cbuf_to_ub\|copy_matrix_cc_to_ub\|cc_to_ub" $C/kernel_operator_data_copy_impl.h | head
echo "=== [4] c220 cube_others: Img2colv2CbufToUb full ==="
sed -n '265,300p' $C/kernel_operator_cube_others_impl.h
echo "=== [5] tensor_api arch dirs for c220? ==="
ls $SDK/asc/impl/tensor_api/arch/ 2>/dev/null
grep -rn "__NPU_ARCH__" $SDK/asc/impl/tensor_api/arch/cube/l0c_to_ub/copy_impl/*.h 2>/dev/null | head
echo "=== [6] l0c_to_ub check_data_type allowed dtypes ==="
grep -rn "check_l0c_to_ub_data_type" $SDK/asc/impl --include=*.h | head -5
