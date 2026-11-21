#!/bin/bash
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== [1] who defines FixpipeL0C2UBImpl ==="
grep -rn "FixpipeL0C2UBImpl" $SDK/asc 2>/dev/null
echo "=== [2] kernel_struct_fixpipe.h 40-120 (FixpipeConfig) ==="
sed -n '38,120p' $SDK/asc/include/basic_api/kernel_struct_fixpipe.h | cat -n
echo "=== [3] fixpipe_intf_impl.h 95-140 ==="
sed -n '95,140p' $SDK/asc/impl/basic_api/kernel_operator_fixpipe_intf_impl.h
echo "=== [4] c220 fixpipe_impl.h 320-477 ==="
sed -n '320,477p' $C/kernel_operator_fixpipe_impl.h
echo "=== [5] c220 fixpipe_v2_impl.h 320-400 ==="
sed -n '320,400p' $C/kernel_operator_fixpipe_v2_impl.h
