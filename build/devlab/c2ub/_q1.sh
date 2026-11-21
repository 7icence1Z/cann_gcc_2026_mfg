#!/bin/bash
set +e
SDK=/usr/local/Ascend/cann-9.2.1
INC=$SDK/asc/include/basic_api
echo "=== [1] FixpipeParamsV220 / FixpipeParams definitions ==="
grep -n "struct FixpipeParams" $INC/kernel_struct_fixpipe.h
sed -n '/struct FixpipeParams/,/^};/p' $INC/kernel_struct_fixpipe.h | head -120
echo
echo "=== [2] QuantMode_t enum ==="
grep -rn "enum class QuantMode_t" $SDK/asc/include $SDK/asc/impl | head -3
F=$(grep -rl "enum class QuantMode_t" $SDK/asc/include | head -1)
echo "file=$F"
sed -n '/enum class QuantMode_t/,/};/p' $F | head -60
echo
echo "=== [3] scalar / deqScale / quant setters ==="
grep -rn "SetFixpipePreQuantFlag\|SetFixpipeScalar\|FixpipeScalar\|deqScale\|SetFixpipeAddr" $SDK/asc/include $SDK/asc/impl/basic_api/dav_c220 $SDK/asc/impl/basic_api/kernel_operator_fixpipe_intf_impl.h | head -40
echo
echo "=== [4] copy_matrix_cc_to_gm DECL (c_api / intrinsic) ==="
grep -rn "copy_matrix_cc_to_gm" $SDK/asc/include $SDK/asc/impl/c_api 2> /tmp/x.log | head -10
F2=$(grep -rl "void copy_matrix_cc_to_gm" $SDK/asc/impl/c_api | head -1)
echo "file=$F2"
grep -n -A8 "copy_matrix_cc_to_gm" $F2 | head -40
