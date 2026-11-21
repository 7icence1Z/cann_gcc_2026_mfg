#!/bin/bash
set +e
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== [1] c220 fixpipe_impl.h L140-260 (param check + GM dispatch) ==="
sed -n '140,260p' $C/kernel_operator_fixpipe_impl.h
echo
echo "=== [2] the dtype-pair check function ==="
grep -n "CheckFixpipeL0C2GM\|L0C2GM.*Param\|CheckFixpipeParams\|SupportType" $C/kernel_operator_fixpipe_impl.h | head -20
echo
echo "=== [3] set_quant_pre / SetQuantPreImpl signature + any FPC layout comment ==="
grep -rn "set_quant_pre" $SDK/asc/impl/c_api $SDK/asc/include 2> /tmp/x.log | head -10
echo
echo "=== [4] public Fixpipe overloads for int8 GM dst ==="
grep -n "Fixpipe(" $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h | head -20
sed -n '/void Fixpipe(const GlobalTensor<int8_t>/,/^}/p' $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h | head -30
echo
echo "=== [5] how matmul's own quant processor sets the scalar (ground truth usage) ==="
sed -n '90,115p' $SDK/asc/impl/adv_api/detail/matmul/stage/copy_cube_out/quant/quant_processor_fixpipe.h
echo "--- deqScalar assembly there ---"
grep -n -B3 -A6 "deqScalar\|SetQuantPre\|SetFixpipePreQuant" $SDK/asc/impl/adv_api/detail/matmul/stage/copy_cube_out/quant/quant_processor_fixpipe.h | head -50
